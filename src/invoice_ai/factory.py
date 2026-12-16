"""Builds a Pipeline from Settings."""

from __future__ import annotations

from .config import Settings
from .extractor import ClaudeExtractor
from .pipeline import Pipeline
from .sinks import CsvSink


def build_pipeline(settings: Settings, *, with_csv: bool = True) -> Pipeline:
    """CLI runs keep a local CSV (and catch duplicates there); the API only extracts and validates."""
    return Pipeline(
        extractor=ClaudeExtractor(settings.claude_model, settings.claude_effort),
        sink=CsvSink(settings.csv_output_dir) if with_csv else None,
        tolerance=settings.amount_tolerance,
        max_age_days=settings.max_invoice_age_days,
    )
