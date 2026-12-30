from io import BytesIO
import json
import mimetypes
import os
import re
import smtplib
import ssl
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

import pandas as pd

EMAIL_REGEX = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
ALLOWED_CONTACT_EXTENSIONS = {".csv", ".xlsx", ".xls", ".txt", ".json"}
EMAIL_COLUMN_NAMES = {
    "email",
    "emailid",
    "emailaddress",
    "mail",
    "recipient",
    "recipients",
}


def _normalize_header(name):
    return re.sub(r"[\s_\-]+", "", str(name).strip().lower())


def _dedupe_emails(emails):
    seen = set()
    unique = []
    for addr in emails:
        clean = addr.strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            unique.append(clean)
    return unique


def _extract_from_dataframe(df):
    found = []
    invalid = []

    matching_cols = [
        col for col in df.columns if _normalize_header(col) in EMAIL_COLUMN_NAMES
    ]

    if matching_cols:
        for col in matching_cols:
            for value in df[col].dropna().tolist():
                text = str(value).strip()
                if not text:
                    continue
                matches = EMAIL_REGEX.findall(text)
                if matches:
                    found.extend(matches)
                else:
                    invalid.append(text)
    else:
        for value in df.astype(str).values.ravel():
            found.extend(EMAIL_REGEX.findall(value))

    return found, invalid


def _collect_json_strings(data, out):
    if isinstance(data, str):
        out.append(data)
    elif isinstance(data, dict):
        for value in data.values():
            _collect_json_strings(value, out)
    elif isinstance(data, list):
        for item in data:
            _collect_json_strings(item, out)


def extract_emails_from_bytes(raw_bytes, filename):
    """Extract valid and invalid email entries from CSV, Excel, TXT, or JSON bytes."""
    ext = os.path.splitext(filename)[1].lower()
    if ext not in ALLOWED_CONTACT_EXTENSIONS:
        supported = ", ".join(sorted(ALLOWED_CONTACT_EXTENSIONS))
        raise ValueError(f"Unsupported file type '{ext}'. Allowed: {supported}")

    found = []
    invalid = []

    if ext == ".csv":
        df = None
        last_error = None
        for encoding in ("utf-8-sig", "latin-1"):
            try:
                df = pd.read_csv(BytesIO(raw_bytes), encoding=encoding)
                break
            except UnicodeDecodeError as exc:
                last_error = exc
        if df is None:
            raise ValueError(f"Could not decode CSV file: {last_error}")
        found, invalid = _extract_from_dataframe(df)

    elif ext in {".xlsx", ".xls"}:
        try:
            sheets = pd.read_excel(BytesIO(raw_bytes), sheet_name=None)
        except ImportError as exc:
            engine = "openpyxl" if ext == ".xlsx" else "xlrd"
            raise ValueError(
                f"Missing Excel reader package '{engine}'. Install it with pip."
            ) from exc
        for sheet_df in sheets.values():
            if not sheet_df.empty:
                sheet_found, sheet_invalid = _extract_from_dataframe(sheet_df)
                found.extend(sheet_found)
                invalid.extend(sheet_invalid)

    elif ext == ".txt":
        text = None
        for encoding in ("utf-8-sig", "latin-1"):
            try:
                text = raw_bytes.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        if text is None:
            raise ValueError("Could not decode text file.")
        found = EMAIL_REGEX.findall(text)

    elif ext == ".json":
        try:
            data = json.loads(raw_bytes.decode("utf-8-sig"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ValueError(f"Invalid JSON file: {exc}") from exc
        strings = []
        _collect_json_strings(data, strings)
        for text in strings:
            found.extend(EMAIL_REGEX.findall(text))

    return {
        "emails": _dedupe_emails(found),
        "invalid": _dedupe_emails(invalid),
    }


def _html_to_plain(html_content):
    text = re.sub(r"<style.*?>.*?</style>", "", html_content, flags=re.I | re.S)
    text = re.sub(r"<script.*?>.*?</script>", "", text, flags=re.I | re.S)
    text = re.sub(r"<br\s*/?>", "\n", text, flags=re.I)
    text = re.sub(r"</p\s*>", "\n\n", text, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)
    return text.strip() or "Please view this email in an HTML-compatible client."


def build_message(
    sender_email,
    recipient_email,
    subject,
    body,
    body_type="plain",
    attachments=None,
):
    msg = MIMEMultipart("mixed")
    msg["From"] = sender_email
    msg["To"] = recipient_email
    msg["Subject"] = subject

    if body_type == "html":
        alt_part = MIMEMultipart("alternative")
        alt_part.attach(MIMEText(_html_to_plain(body), "plain", "utf-8"))
        alt_part.attach(MIMEText(body, "html", "utf-8"))
        msg.attach(alt_part)
    else:
        msg.attach(MIMEText(body, "plain", "utf-8"))

    for filename, content in attachments or []:
        safe_name = os.path.basename(filename)
        if not safe_name:
            continue

        mime_type, _ = mimetypes.guess_type(safe_name)
        if mime_type:
            maintype, subtype = mime_type.split("/", 1)
        else:
            maintype, subtype = "application", "octet-stream"

        part = MIMEBase(maintype, subtype)
        part.set_payload(content)
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=safe_name)
        msg.attach(part)

    return msg


def _open_smtp_connection(smtp_host, smtp_port):
    context = ssl.create_default_context()
    if int(smtp_port) == 465:
        server = smtplib.SMTP_SSL(smtp_host, int(smtp_port), timeout=20, context=context)
        server.ehlo()
    else:
        server = smtplib.SMTP(smtp_host, int(smtp_port), timeout=20)
        server.ehlo()
        server.starttls(context=context)
        server.ehlo()
    return server


def send_bulk_emails(
    sender_email,
    sender_password,
    recipients,
    subject,
    body,
    body_type="plain",
    attachments=None,
    smtp_host="smtp.gmail.com",
    smtp_port=587,
):
    """Send an email to each recipient using a single SMTP session."""
    sent = []
    failed = []

    if not recipients:
        return {"sent": sent, "failed": failed, "error": "No valid recipients found."}

    try:
        server = _open_smtp_connection(smtp_host, smtp_port)
    except Exception as exc:
        return {
            "sent": sent,
            "failed": failed,
            "error": f"Could not connect to SMTP server ({smtp_host}:{smtp_port}): {exc}",
        }

    with server:
        try:
            server.login(sender_email, sender_password)
        except smtplib.SMTPAuthenticationError:
            return {
                "sent": sent,
                "failed": failed,
                "error": (
                    "Authentication failed. Check your sender email and App Password "
                    "(for Gmail, use a 16-character App Password)."
                ),
            }
        except smtplib.SMTPServerDisconnected:
            return {
                "sent": sent,
                "failed": failed,
                "error": (
                    "SMTP server closed the connection during login. "
                    "Make sure you are using a 16-character App Password (not your normal password) "
                    "and that SMTP access / App Passwords are enabled for this account."
                ),
            }
        except Exception as exc:
            return {"sent": sent, "failed": failed, "error": f"Login failed: {exc}"}

        for recipient in recipients:
            try:
                msg = build_message(
                    sender_email=sender_email,
                    recipient_email=recipient,
                    subject=subject,
                    body=body,
                    body_type=body_type,
                    attachments=attachments,
                )
                server.send_message(msg)
                sent.append(recipient)
            except Exception as exc:
                failed.append({"email": recipient, "error": str(exc)})

    return {"sent": sent, "failed": failed, "error": None}
