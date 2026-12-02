
from email_service import send_email
import os
from dotenv import load_dotenv

load_dotenv()

sender_email = os.getenv("SMTP_EMAIL")

success = send_email(
    to_email=sender_email,
    subject="Visa Monitor - Email Test",
    body="""
Hello!

Your Pakistan Visa Monitor email notification
system is working successfully.

This is a test email.
"""
)

if success:
    print("Test email sent successfully!")
else:
    print("Test email could not be sent.")
