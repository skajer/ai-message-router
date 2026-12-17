"""Wysyłka maili przez SMTP. Zwykły kod, bez AI."""

import os
import smtplib
from email.message import EmailMessage
from email.utils import localtime, make_msgid

SMTP_HOST = os.getenv("SMTP_HOST", "localhost")
SMTP_PORT = int(os.getenv("SMTP_PORT", "1025"))
MAIL_FROM = os.getenv("MAIL_FROM", "router@example.com")


class MailDeliveryError(Exception):
    """Serwer pocztowy jest niedostępny albo odrzucił wiadomość."""


def send(to: str, reply_to: str, subject: str, reason: str, message: str) -> None:
    mail = EmailMessage()
    mail["From"] = MAIL_FROM
    mail["To"] = to
    mail["Reply-To"] = reply_to
    mail["Subject"] = subject
    mail["Date"] = localtime()
    mail["Message-ID"] = make_msgid(domain=MAIL_FROM.rpartition("@")[2])
    mail.set_content(f"{message}\n\n---\nNadawca: {reply_to}\nUzasadnienie wyboru działu (AI): {reason}\n")
    try:
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as smtp:
            smtp.send_message(mail)
    except OSError as exc:  # obejmuje też smtplib.SMTPException
        raise MailDeliveryError(repr(exc)) from exc
