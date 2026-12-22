"""Sending through Gmail SMTP with an App Password."""

import email.utils
import smtplib
import ssl
import time
from email.message import EmailMessage
from typing import Optional

from jobsieve.profile import Secrets

SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465
SMTP_ATTEMPTS = 3
SMTP_RETRY_SECONDS = 20


def pause(seconds: float) -> None:
    time.sleep(seconds)


def _refused(exc: smtplib.SMTPAuthenticationError) -> str:
    return f"Gmail refused the login (SMTP {exc.smtp_code}). Check the GMAIL_USER and GMAIL_APP_PASSWORD secrets."


def check_login(secrets: Secrets) -> str:
    """Why Gmail will not take the login, or "" when it does. A connection that fails says
    nothing about the password, so it counts as no answer: sending tries again on its own."""
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context(), timeout=30) as server:
            server.login(secrets.gmail_user, secrets.gmail_app_password)
    except smtplib.SMTPAuthenticationError as exc:
        return _refused(exc)
    except (smtplib.SMTPException, OSError) as exc:
        print(f"[WARN] Could not check the Gmail login: {type(exc).__name__}")
    return ""


def build_message(secrets: Secrets, subject: str, plain_text: str, html_content: Optional[str] = None) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = secrets.gmail_user
    msg["To"] = secrets.recipient_email or secrets.gmail_user
    msg["Date"] = email.utils.formatdate(localtime=True)
    msg["Message-ID"] = email.utils.make_msgid(domain="gmail.com")
    msg.set_content(plain_text, charset="utf-8")
    if html_content:
        msg.add_alternative(html_content, subtype="html", charset="utf-8")
    return msg


def send(secrets: Secrets, subject: str, plain_text: str, html_content: Optional[str] = None) -> bool:
    """Send the email. Returns False, and says why in the log, instead of raising.

    Gmail sometimes drops a connection, so a failure is tried again. A refused login is not:
    the same password would be refused again.
    """
    msg = build_message(secrets, subject, plain_text, html_content)
    last_error = ""
    step = "connect"
    for attempt in range(1, SMTP_ATTEMPTS + 1):
        step = "connect"
        try:
            with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, context=ssl.create_default_context(), timeout=30) as server:
                step = "login"
                server.login(secrets.gmail_user, secrets.gmail_app_password)
                step = "send"
                server.send_message(msg)
            print("[OK] Email sent.")
            return True
        except smtplib.SMTPAuthenticationError as exc:
            print(f"[ERROR] {_refused(exc)}")
            return False
        except (smtplib.SMTPException, OSError) as exc:
            last_error = f"{type(exc).__name__} during {step}: {exc}"
            print(f"[WARN] Email attempt {attempt} of {SMTP_ATTEMPTS} failed: {last_error}")
            if attempt < SMTP_ATTEMPTS:
                pause(SMTP_RETRY_SECONDS * attempt)
    print(f"[ERROR] Could not send the email: {last_error}")
    if step == "login":
        # Changing the Google password revokes every App Password, and Gmail may then close
        # the connection at login instead of refusing it.
        print("[HINT] Gmail dropped the login every time. If your Google password changed, create a new "
              "App Password and update the GMAIL_APP_PASSWORD secret.")
    return False
