import os
import smtplib
import logging
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from datetime import datetime

from flask import Flask, request, jsonify
from flask_cors import CORS
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)
CORS(app, origins=os.getenv("ALLOWED_ORIGINS", "*"))

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ── Email config (set these in your .env file) ────────────────────────────────
SMTP_HOST     = os.getenv("SMTP_HOST", "smtp.gmail.com")
SMTP_PORT     = int(os.getenv("SMTP_PORT", 587))
SMTP_USER     = os.getenv("SMTP_USER")          # your sending email
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")      # app password / SMTP password
ADMIN_EMAIL   = os.getenv("ADMIN_EMAIL")        # where submissions land
# ─────────────────────────────────────────────────────────────────────────────


def validate_payload(data: dict) -> list[str]:
    """Return a list of validation error messages (empty = all good)."""
    errors = []
    if not data.get("name", "").strip():
        errors.append("Name is required.")
    if not data.get("email", "").strip():
        errors.append("Email is required.")
    elif "@" not in data["email"]:
        errors.append("Email is invalid.")
    if not data.get("phone", "").strip():
        errors.append("Phone number is required.")
    if not data.get("message", "").strip():
        errors.append("Message is required.")
    return errors


def build_html_email(name: str, email: str, phone: str, message: str) -> str:
    timestamp = datetime.now().strftime("%B %d, %Y at %I:%M %p")
    return f"""
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">
      <style>
        body      {{ font-family: 'Segoe UI', Arial, sans-serif; background:#f4f6f9; margin:0; padding:20px; }}
        .card     {{ background:#fff; border-radius:10px; max-width:560px; margin:auto;
                     padding:32px; box-shadow:0 4px 24px rgba(0,0,0,.08); }}
        h2        {{ margin:0 0 24px; color:#1a1a2e; border-bottom:3px solid #e63946;
                     padding-bottom:12px; font-size:22px; }}
        .field    {{ margin-bottom:18px; }}
        .label    {{ font-size:11px; font-weight:700; text-transform:uppercase;
                     letter-spacing:.08em; color:#888; margin-bottom:4px; }}
        .value    {{ font-size:15px; color:#222; line-height:1.5; }}
        .message  {{ background:#f8f9fc; border-left:4px solid #e63946; border-radius:0 6px 6px 0;
                     padding:14px 16px; font-size:15px; color:#333; line-height:1.6; }}
        .footer   {{ margin-top:28px; font-size:12px; color:#aaa; text-align:center; }}
      </style>
    </head>
    <body>
      <div class="card">
        <h2>📬 New Contact Form Submission</h2>
        <div class="field">
          <div class="label">Full Name</div>
          <div class="value">{name}</div>
        </div>
        <div class="field">
          <div class="label">Email Address</div>
          <div class="value"><a href="mailto:{email}" style="color:#e63946;">{email}</a></div>
        </div>
        <div class="field">
          <div class="label">Phone Number</div>
          <div class="value">{phone}</div>
        </div>
        <div class="field">
          <div class="label">Message</div>
          <div class="message">{message}</div>
        </div>
        <div class="footer">Received on {timestamp}</div>
      </div>
    </body>
    </html>
    """


def send_email(name: str, email: str, phone: str, message: str) -> None:
    """Send formatted notification email to admin."""
    if not all([SMTP_USER, SMTP_PASSWORD, ADMIN_EMAIL]):
        raise EnvironmentError(
            "Missing email config. Set SMTP_USER, SMTP_PASSWORD, and ADMIN_EMAIL in .env"
        )

    msg = MIMEMultipart("alternative")
    msg["Subject"] = f"New Contact: {name}"
    msg["From"]    = SMTP_USER
    msg["To"]      = ADMIN_EMAIL
    msg["Reply-To"] = email

    # Plain-text fallback
    plain = (
        f"New contact form submission\n\n"
        f"Name:    {name}\n"
        f"Email:   {email}\n"
        f"Phone:   {phone}\n"
        f"Message:\n{message}\n"
    )
    msg.attach(MIMEText(plain, "plain"))
    msg.attach(MIMEText(build_html_email(name, email, phone, message), "html"))

    with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
        server.ehlo()
        server.starttls()
        server.login(SMTP_USER, SMTP_PASSWORD)
        server.sendmail(SMTP_USER, ADMIN_EMAIL, msg.as_string())


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.route("/", methods=["GET"])
def health():
    return jsonify({"status": "ok", "message": "Contact form API is running."}), 200


@app.route("/api/contact", methods=["POST"])
def contact():
    data = request.get_json(silent=True) or request.form.to_dict()

    errors = validate_payload(data)
    if errors:
        return jsonify({"success": False, "errors": errors}), 400

    name    = data["name"].strip()
    email   = data["email"].strip()
    phone   = data["phone"].strip()
    message = data["message"].strip()

    try:
        send_email(name, email, phone, message)
        logger.info("Contact email sent for: %s <%s>", name, email)
        return jsonify({
            "success": True,
            "message": "Your message has been sent! We'll be in touch soon."
        }), 200

    except EnvironmentError as exc:
        logger.error("Config error: %s", exc)
        return jsonify({"success": False, "errors": [str(exc)]}), 500

    except smtplib.SMTPAuthenticationError:
        logger.error("SMTP authentication failed.")
        return jsonify({"success": False, "errors": ["Email authentication failed. Check SMTP credentials."]}), 500

    except Exception as exc:
        logger.exception("Unexpected error sending email.")
        return jsonify({"success": False, "errors": ["Failed to send email. Please try again later."]}), 500


if __name__ == "__main__":
    port = int(os.getenv("PORT", 5000))
    debug = os.getenv("FLASK_ENV", "production") == "development"
    app.run(host="0.0.0.0", port=port, debug=debug)
