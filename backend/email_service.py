
import os
import smtplib
from email.message import EmailMessage
from email.utils import parseaddr
from dotenv import load_dotenv

load_dotenv()


def send_email(to_email, subject, body):
    smtp_host = os.getenv("SMTP_HOST")
    smtp_port = int(os.getenv("SMTP_PORT", "587"))
    smtp_email = os.getenv("SMTP_EMAIL")
    smtp_password = os.getenv("SMTP_APP_PASSWORD")

    if not all([smtp_host, smtp_email, smtp_password]):
        raise ValueError("SMTP configuration is incomplete.")

    if not parseaddr(to_email)[1]:
        raise ValueError("Invalid recipient email address.")

    message = EmailMessage()
    message["From"] = smtp_email
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(smtp_email, smtp_password)
            server.send_message(message)

        return True

    except Exception:
        print("Email sending failed. Check SMTP settings and Gmail access.")
        return False
