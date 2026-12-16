"""Settings loaded from environment variables (see .env.example)."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


@dataclass(frozen=True)
class Settings:
    claude_model: str = "claude-haiku-5-5"
    claude_effort: str = "medium"

    sink: str = "sheets"
    google_service_account_file: str = "./service-account.json"
    google_service_account_json: str = field(default="", repr=False)
    google_sheet_id: str = ""
    invoices_worksheet: str = "Invoices"
    line_items_worksheet: str = "Line Items"
    csv_output_dir: str = "./output"

    default_currency: str = "USD"
    amount_tolerance: float = 0.05
    max_invoice_age_days: int = 365

    slack_webhook_url: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = field(default="", repr=False)
    alert_email_from: str = ""
    alert_email_to: str = ""

    imap_host: str = ""
    imap_user: str = ""
    imap_password: str = field(default="", repr=False)
    imap_folder: str = "INBOX"

    api_token: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            claude_model=_env("CLAUDE_MODEL", "claude-haiku-5-5"),
            claude_effort=_env("CLAUDE_EFFORT", "medium"),
            sink=_env("SINK", "sheets").lower(),
            google_service_account_file=_env("GOOGLE_SERVICE_ACCOUNT_FILE", "./service-account.json"),
            google_service_account_json=_env("GOOGLE_SERVICE_ACCOUNT_JSON"),
            google_sheet_id=_env("GOOGLE_SHEET_ID"),
            invoices_worksheet=_env("INVOICES_WORKSHEET", "Invoices"),
            line_items_worksheet=_env("LINE_ITEMS_WORKSHEET", "Line Items"),
            csv_output_dir=_env("CSV_OUTPUT_DIR", "./output"),
            default_currency=_env("DEFAULT_CURRENCY", "USD"),
            amount_tolerance=float(_env("AMOUNT_TOLERANCE", "0.05")),
            max_invoice_age_days=int(_env("MAX_INVOICE_AGE_DAYS", "365")),
            slack_webhook_url=_env("SLACK_WEBHOOK_URL"),
            smtp_host=_env("SMTP_HOST", "smtp.gmail.com") if _env("SMTP_USER") else _env("SMTP_HOST"),
            smtp_port=int(_env("SMTP_PORT", "587")),
            smtp_user=_env("SMTP_USER"),
            smtp_password=_env("SMTP_PASSWORD"),
            # Alerts default to the sending Gmail account itself
            alert_email_from=_env("ALERT_EMAIL_FROM") or _env("SMTP_USER"),
            alert_email_to=_env("ALERT_EMAIL_TO") or _env("SMTP_USER"),
            imap_host=_env("IMAP_HOST"),
            imap_user=_env("IMAP_USER"),
            imap_password=_env("IMAP_PASSWORD"),
            imap_folder=_env("IMAP_FOLDER", "INBOX"),
            api_token=_env("API_TOKEN"),
        )
