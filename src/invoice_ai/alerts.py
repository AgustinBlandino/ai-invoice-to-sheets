"""Alerts for invoices that need a human: Slack webhook and/or email."""

from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

import httpx

from .config import Settings
from .models import ProcessResult

log = logging.getLogger(__name__)


def format_alert(r: ProcessResult) -> tuple[str, str]:
    inv = r.invoice
    who = f"{inv.vendor_name or 'Unknown vendor'} #{inv.invoice_number or '?'}" if inv else r.file_name
    subject = f"[{r.status.value}] Invoice needs review: {who}"
    lines = [f"File: {r.file_name} (source: {r.source})"]
    if inv and inv.total is not None:
        lines.append(f"Total: {inv.total:,.2f} {inv.currency or ''}".rstrip())
    lines.append("Issues:")
    lines += [f"  - {i.message}" for i in r.issues] or ["  - (none)"]
    return subject, "\n".join(lines)


class Notifier:
    def __init__(self, settings: Settings) -> None:
        self.s = settings

    def notify(self, r: ProcessResult) -> None:
        subject, body = format_alert(r)
        log.warning("%s\n%s", subject, body)
        if self.s.slack_webhook_url:
            self._slack(subject, body)
        if self.s.smtp_host and self.s.alert_email_to:
            self._email(subject, body)

    def _slack(self, subject: str, body: str) -> None:
        try:
            resp = httpx.post(self.s.slack_webhook_url, json={"text": f"*{subject}*\n```{body}```"}, timeout=10)
            resp.raise_for_status()
        except httpx.HTTPError as exc:
            log.error("Slack alert failed: %s", exc)

    def _email(self, subject: str, body: str) -> None:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = self.s.alert_email_from or self.s.smtp_user
        msg["To"] = self.s.alert_email_to
        msg.set_content(body)
        try:
            with smtplib.SMTP(self.s.smtp_host, self.s.smtp_port, timeout=15) as smtp:
                smtp.starttls()
                if self.s.smtp_user:
                    smtp.login(self.s.smtp_user, self.s.smtp_password)
                smtp.send_message(msg)
        except (smtplib.SMTPException, OSError) as exc:
            log.error("Email alert failed: %s", exc)
