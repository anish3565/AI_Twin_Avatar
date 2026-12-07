"""Sends admin emails over SMTP (any provider: Gmail, Resend, etc.)."""

import os
import smtplib
from email.message import EmailMessage


class MailNotConfigured(RuntimeError):
    pass


def _env(name: str) -> str:
    return os.environ.get(name, "").strip()


def mail_configured() -> bool:
    return all(_env(name) for name in ("ADMIN_EMAIL", "SMTP_HOST", "SMTP_USER", "SMTP_PASSWORD"))


def send_email(to: str, subject: str, text: str, html: str | None = None) -> None:
    if not mail_configured():
        raise MailNotConfigured("Admin email is not configured.")
    sender = _env("SMTP_FROM") or _env("SMTP_USER")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = to
    message.set_content(text)
    if html:
        message.add_alternative(html, subtype="html")
    port = int(_env("SMTP_PORT") or "587")
    if port == 465:
        server = smtplib.SMTP_SSL(_env("SMTP_HOST"), port, timeout=10)
    else:
        server = smtplib.SMTP(_env("SMTP_HOST"), port, timeout=10)
    with server:
        if port != 465:
            server.starttls()
        server.login(_env("SMTP_USER"), _env("SMTP_PASSWORD"))
        server.send_message(message)


def send_admin_code(code: str, minutes: int, to: str | None = None) -> None:
    send_email(
        to or _env("ADMIN_EMAIL"),
        "Your admin login code",
        f"Your login code is {code}. It expires in {minutes} minutes.\n\n"
        "If you did not try to log in, change the admin password and check your email account.",
    )
