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
    csv_output_dir: str = "./output"
    amount_tolerance: float = 0.05
    max_invoice_age_days: int = 365
    api_token: str = field(default="", repr=False)

    @classmethod
    def from_env(cls) -> "Settings":
        load_dotenv()
        return cls(
            claude_model=_env("CLAUDE_MODEL", "claude-haiku-5-5"),
            claude_effort=_env("CLAUDE_EFFORT", "medium"),
            csv_output_dir=_env("CSV_OUTPUT_DIR", "./output"),
            amount_tolerance=float(_env("AMOUNT_TOLERANCE", "0.05")),
            max_invoice_age_days=int(_env("MAX_INVOICE_AGE_DAYS", "365")),
            api_token=_env("API_TOKEN"),
        )
