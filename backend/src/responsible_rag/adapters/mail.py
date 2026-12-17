"""Mailer adapters: SMTP (Mailpit locally) and Amazon SES. Both raise on failure."""

import smtplib
from email.message import EmailMessage

from responsible_rag.config import Settings

SMTP_TIMEOUT_SECONDS = 15


def _message(sender: str, to: str, subject: str, text: str, html: str | None) -> EmailMessage:
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = sender, to, subject
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    return msg


class SmtpMailer:
    """Plain SMTP. Local default is the Mailpit catcher; credentials enable STARTTLS relays."""

    def __init__(self, settings: Settings) -> None:
        self._cfg = settings.mail

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        cfg = self._cfg
        msg = _message(cfg.from_address, to, subject, text, html)
        with smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=SMTP_TIMEOUT_SECONDS) as server:
            if cfg.smtp_starttls:
                server.starttls()
            if cfg.smtp_user:
                server.login(cfg.smtp_user, cfg.smtp_password)
            server.send_message(msg)


class SesMailer:
    """Amazon SES (v2). The Lambda role needs ``ses:SendEmail`` on the verified identity."""

    def __init__(self, settings: Settings, client=None) -> None:
        self._cfg = settings.mail
        if client is None:
            import boto3

            client = boto3.client("sesv2", region_name=self._cfg.aws_region)
        self._client = client

    def send(self, to: str, subject: str, text: str, html: str | None = None) -> None:
        body = {"Text": {"Data": text, "Charset": "UTF-8"}}
        if html:
            body["Html"] = {"Data": html, "Charset": "UTF-8"}
        self._client.send_email(
            FromEmailAddress=self._cfg.from_address,
            Destination={"ToAddresses": [to]},
            Content={
                "Simple": {"Subject": {"Data": subject, "Charset": "UTF-8"}, "Body": body}
            },
        )
