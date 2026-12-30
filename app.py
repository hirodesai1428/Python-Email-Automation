from flask import Flask, jsonify, render_template, request
from werkzeug.utils import secure_filename

import config
from email_sender import (
    ALLOWED_CONTACT_EXTENSIONS,
    extract_emails_from_bytes,
    send_bulk_emails,
)

app = Flask(__name__)
app.config["SECRET_KEY"] = config.SECRET_KEY
app.config["MAX_CONTENT_LENGTH"] = config.MAX_CONTENT_LENGTH


def _render_index(error=None, form_data=None, result=None, status=200):
    return (
        render_template(
            "index.html",
            allowed_exts=", ".join(sorted(ALLOWED_CONTACT_EXTENSIONS)),
            is_configured=config.is_email_configured(),
            error=error,
            form_data=form_data or {},
            result=result,
        ),
        status,
    )


@app.errorhandler(413)
def file_too_large(_err):
    return _render_index(
        error="Uploaded files are too large. Maximum total size is 16 MB.",
        status=413,
    )


@app.route("/", methods=["GET"])
def index():
    return _render_index()


@app.route("/preview", methods=["POST"])
def preview_contacts():
    contact_file = request.files.get("contacts_file")
    if not contact_file or not contact_file.filename:
        return jsonify({"error": "Please select a contact file first."}), 400

    filename = secure_filename(contact_file.filename)
    if not filename:
        return jsonify({"error": "Invalid file name."}), 400

    raw_bytes = contact_file.read()
    if not raw_bytes:
        return jsonify({"error": "The uploaded file is empty."}), 400

    try:
        extracted = extract_emails_from_bytes(raw_bytes, filename)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        return jsonify({"error": f"Could not read file: {exc}"}), 400

    return jsonify(
        {
            "filename": contact_file.filename,
            "emails": extracted["emails"],
            "invalid": extracted["invalid"],
        }
    )


@app.route("/send", methods=["POST"])
def send_emails():
    subject = request.form.get("subject", "").strip()
    body = request.form.get("body", "")
    body_type = request.form.get("body_type", "plain").strip().lower()
    if body_type not in {"plain", "html"}:
        body_type = "plain"

    form_data = {
        "subject": subject,
        "body": body,
        "body_type": body_type,
    }

    config_error = config.get_config_error()
    if config_error:
        return _render_index(error=config_error, form_data=form_data)

    if not subject:
        return _render_index(error="Please enter an email subject.", form_data=form_data)
    if not body.strip():
        return _render_index(error="Please enter an email body.", form_data=form_data)

    contact_file = request.files.get("contacts_file")
    if not contact_file or not contact_file.filename:
        return _render_index(
            error="Please upload a CSV, Excel, TXT, or JSON file with emails.",
            form_data=form_data,
        )

    contact_filename = secure_filename(contact_file.filename)
    raw_bytes = contact_file.read()
    if not raw_bytes:
        return _render_index(error="The uploaded contact file is empty.", form_data=form_data)

    try:
        extracted = extract_emails_from_bytes(raw_bytes, contact_filename)
    except ValueError as exc:
        return _render_index(error=str(exc), form_data=form_data)
    except Exception as exc:
        return _render_index(error=f"Could not read contact file: {exc}", form_data=form_data)

    recipients = extracted["emails"]
    invalid_entries = extracted["invalid"]

    if not recipients:
        return _render_index(
            error="No valid email addresses were found in the uploaded file.",
            form_data=form_data,
        )

    attachments = []
    for file_item in request.files.getlist("attachments"):
        if file_item and file_item.filename:
            safe_name = secure_filename(file_item.filename)
            content = file_item.read()
            if safe_name and content is not None:
                attachments.append((safe_name, content))

    send_result = send_bulk_emails(
        sender_email=config.SENDER_EMAIL,
        sender_password=config.SENDER_PASSWORD,
        recipients=recipients,
        subject=subject,
        body=body,
        body_type=body_type,
        attachments=attachments,
        smtp_host=config.SMTP_HOST,
        smtp_port=config.SMTP_PORT,
    )

    if send_result["error"]:
        return _render_index(error=send_result["error"], form_data=form_data)

    result = {
        "sent": send_result["sent"],
        "failed": send_result["failed"],
        "invalid": invalid_entries,
        "total_found": len(recipients),
        "attachments_count": len(attachments),
        "source_file": contact_file.filename,
    }

    return _render_index(form_data={"body_type": body_type}, result=result)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=config.PORT, debug=config.FLASK_DEBUG)
