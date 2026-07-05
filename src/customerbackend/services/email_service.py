import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from ..core.config import settings

def send_verification_email(to_email: str, code: str):
    subject = "Verify Your Email"
    body = f"Your email verification code is: {code}\nThis code expires in 15 minutes."
    send_email(to_email, subject, body)

def send_reset_email(to_email: str, code: str):
    subject = "Password Reset Request"
    body = f"Your password reset code is: {code}\nThis code expires in 15 minutes."
    send_email(to_email, subject, body)

def send_email(to_email: str, subject: str, body: str):
    msg = MIMEMultipart()
    msg['From'] = settings.SMTP_FROM_EMAIL
    msg['To'] = to_email
    msg['Subject'] = subject
    
    msg.attach(MIMEText(body, 'plain'))
    
    try:
        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT) as server:
            server.starttls()
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
            text = msg.as_string()
            server.sendmail(settings.SMTP_FROM_EMAIL, to_email, text)
    except Exception as e:
        print(f"Error sending email: {e}")
