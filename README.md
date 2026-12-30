# Python Email Automation

A simple Flask web app to upload a contact file (CSV, Excel, TXT, or JSON), extract email addresses, and send emails with a plain text or HTML body plus optional attachments.

## Features

- Upload `.csv`, `.xlsx`, `.xls`, `.txt`, or `.json` files
- Automatically detects common email columns (`Email`, `Email Id`, `Email Address`, etc.) or scans the file for valid addresses
- Preview extracted emails and skipped invalid entries before sending
- Send **Plain Text** or **HTML** emails (with a sandboxed live HTML preview and automatic plain-text fallback)
- Support for multiple attachments (up to 16 MB combined)
- Sender credentials and SMTP settings live strictly in `config.py` / `.env`, never in the web form
- Reuses a single SMTP connection per batch and reports sent vs. failed recipients

## Setup

1. Install dependencies:

   ```bash
   pip install -r requirements.txt
   ```

   > If you need to read legacy `.xls` files, also install `xlrd`.

2. Copy `.env.example` to `.env` and add your sender credentials:

   ```bash
   cp .env.example .env
   ```

   For Gmail, turn on 2-Step Verification and generate a 16-character **App Password** for `SENDER_PASSWORD`.

3. Run the app:

   ```bash
   python app.py
   ```

4. Open `http://127.0.0.1:5000` in your browser.

## Project Structure

```
.
├── app.py               # Flask routes and request validation
├── config.py            # Loads sender credentials and SMTP settings from .env
├── email_sender.py      # Email extraction and SMTP sending logic
├── templates/
│   └── index.html       # Upload form, HTML preview, and delivery summary
├── static/
│   └── style.css        # Page styling
├── requirements.txt
├── .env.example
└── .gitignore
```

## Notes

- Keep `.env` out of Git (already listed in `.gitignore`).
- Each recipient receives an individual email, so addresses are not exposed to other recipients.

## 👨‍💻 Author

**Hiro Desai**  
M.Sc.IT | Python | Machine Learning | Computer Vision
