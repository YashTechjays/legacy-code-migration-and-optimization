"""PHP mail() for the migrated app: plain SMTP to MAIL_HOST:MAIL_PORT. Returns True when
the message was accepted, like mail()."""

import os
import smtplib
from email.message import EmailMessage


def send(to: str, subject: str, body: str, sender: str = "lma@localhost") -> bool:
    msg = EmailMessage()
    msg["To"], msg["Subject"], msg["From"] = to, subject, sender
    msg.set_content(body)
    try:
        host = os.environ.get("MAIL_HOST", "localhost")
        with smtplib.SMTP(host, int(os.environ.get("MAIL_PORT", "25")), timeout=10) as s:
            s.send_message(msg)
    except OSError:
        return False
    return True
