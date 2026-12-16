"""Builds a Pipeline from Settings."""

from __future__ import annotations

from .alerts import Notifier
from .config import Settings
from .extractor import ClaudeExtractor
from .pipeline import Pipeline
from .sinks import CsvSink, GoogleSheetsSink


def build_sink(settings: Settings):
    if settings.sink == "csv":
        return CsvSink(settings.csv_output_dir)
    if settings.sink == "sheets":
        return GoogleSheetsSink(settings.google_service_account_file, settings.google_sheet_id,
                                settings.invoices_worksheet, settings.line_items_worksheet,
                                settings.google_service_account_json)
    raise ValueError(f"Unknown SINK {settings.sink!r} (use 'sheets' or 'csv').")


def build_pipeline(settings: Settings) -> Pipeline:
    return Pipeline(
        extractor=ClaudeExtractor(settings.claude_model, settings.claude_effort),
        sink=build_sink(settings),
        notifier=Notifier(settings),
        tolerance=settings.amount_tolerance,
        max_age_days=settings.max_invoice_age_days,
    )
