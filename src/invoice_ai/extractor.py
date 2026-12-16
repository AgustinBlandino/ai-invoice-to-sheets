"""Claude-based extraction: document bytes in, validated InvoiceData out."""

from __future__ import annotations

import base64
import logging
import mimetypes
from typing import Protocol

import anthropic

from .models import InvoiceData

log = logging.getLogger(__name__)

SUPPORTED_TYPES = {
    "application/pdf": "document",
    "image/png": "image",
    "image/jpeg": "image",
    "image/webp": "image",
    "image/gif": "image",
}

SYSTEM_PROMPT = """You extract data from invoices for an accounts-payable team.

Read the whole document, including scanned or photographed pages, and fill in the schema.
- Copy values as printed. Do not fix, recompute or guess amounts: if the printed total \
does not match the line items, report both as printed. A separate validation step checks the math.
- Amounts are plain numbers. Convert local formats (1.234,56 -> 1234.56).
- Dates are YYYY-MM-DD. Read day/month order from the document's country and language.
- If a field is not on the document, use null. Never invent a value.
- If the document is not an invoice, bill or receipt, set is_invoice to false and leave the rest null or empty.
- notes is only for text you could not read with confidence (blurry, cut off, handwritten). \
Do not comment on totals, taxes or math there, and leave notes null when everything was readable."""


class ExtractionError(Exception):
    """Raised when a document cannot be turned into InvoiceData."""


class Extractor(Protocol):
    model: str

    def extract(self, data: bytes, file_name: str) -> InvoiceData: ...


def detect_media_type(file_name: str) -> str:
    media_type, _ = mimetypes.guess_type(file_name)
    if media_type not in SUPPORTED_TYPES:
        raise ExtractionError(f"Unsupported file type for {file_name!r}: {media_type or 'unknown'}")
    return media_type


class ClaudeExtractor:
    """Sends the document to Claude and parses the reply with structured outputs."""

    def __init__(self, model: str = "claude-haiku-5-5", effort: str = "medium",
                 client: anthropic.Anthropic | None = None) -> None:
        self.model = model
        self.effort = effort
        # Credentials: ANTHROPIC_API_KEY, or a profile from `ant auth login`.
        self.client = client or anthropic.Anthropic()

    def extract(self, data: bytes, file_name: str) -> InvoiceData:
        media_type = detect_media_type(file_name)
        block_type = SUPPORTED_TYPES[media_type]
        content = [
            {
                "type": block_type,
                "source": {
                    "type": "base64",
                    "media_type": media_type,
                    "data": base64.standard_b64encode(data).decode("ascii"),
                },
            },
            {"type": "text", "text": f"File name: {file_name}\nExtract the invoice data."},
        ]

        try:
            response = self.client.messages.parse(
                model=self.model,
                max_tokens=16000,
                system=SYSTEM_PROMPT,
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                messages=[{"role": "user", "content": content}],
                output_format=InvoiceData,
            )
        except anthropic.AuthenticationError as exc:
            raise ExtractionError("Claude API key was rejected. Check ANTHROPIC_API_KEY.") from exc
        except anthropic.RateLimitError as exc:
            raise ExtractionError(f"Rate limited by the Claude API: {exc}") from exc
        except anthropic.APIStatusError as exc:
            raise ExtractionError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ExtractionError(f"Could not reach the Claude API: {exc}") from exc
        except TypeError as exc:  # the SDK raises this when no credentials are configured
            if "authentication" not in str(exc).lower():
                raise
            raise ExtractionError("No Claude credentials. Set ANTHROPIC_API_KEY.") from exc

        if response.stop_reason == "refusal":
            raise ExtractionError("Claude declined to process this document.")
        if response.stop_reason == "max_tokens":
            raise ExtractionError("Response was cut off (max_tokens); document may be too long.")
        if response.parsed_output is None:
            raise ExtractionError("Claude returned no structured output.")

        usage = response.usage
        log.info("Extracted %s with %s (in=%s out=%s tokens)", file_name, self.model,
                 usage.input_tokens, usage.output_tokens)
        return response.parsed_output
