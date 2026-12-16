"""One document in, one validated row out (plus an alert if something is off)."""

from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone

from .alerts import Notifier
from .extractor import ExtractionError, Extractor
from .models import Issue, ProcessResult, Severity, Status
from .sinks import Sink
from .validator import invoice_key, validate

log = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, extractor: Extractor, sink: Sink | None, notifier: Notifier | None,
                 *, tolerance: float = 0.05, max_age_days: int = 365) -> None:
        self.extractor = extractor
        self.sink = sink
        self.notifier = notifier
        self.tolerance = tolerance
        self.max_age_days = max_age_days

    def process(self, data: bytes, file_name: str, source: str = "upload",
                *, write: bool = True, notify: bool = True) -> ProcessResult:
        file_hash = hashlib.sha256(data).hexdigest()[:16]
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        keys, hashes = self.sink.known() if self.sink else (set(), set())

        if file_hash in hashes:
            result = ProcessResult(
                file_name=file_name, file_hash=file_hash, source=source, processed_at=now,
                status=Status.NEEDS_REVIEW, model=None,
                issues=[Issue(code="DUPLICATE_FILE", severity=Severity.ERROR,
                              message="This exact file was already processed.")],
            )
            log.info("Skipping extraction for %s: same file already processed", file_name)
        else:
            try:
                invoice = self.extractor.extract(data, file_name)
                issues = validate(invoice, existing_keys=keys, tolerance=self.tolerance,
                                  max_age_days=self.max_age_days)
                has_errors = any(i.severity == Severity.ERROR for i in issues)
                if not has_errors:  # extractor notes only matter when a human reviews the row
                    issues = [i for i in issues if i.code != "EXTRACTION_NOTE"]
                result = ProcessResult(
                    file_name=file_name, file_hash=file_hash, source=source, processed_at=now,
                    status=Status.NEEDS_REVIEW if has_errors else Status.OK,
                    issues=issues, invoice=invoice, model=self.extractor.model,
                )
            except ExtractionError as exc:
                log.error("Extraction failed for %s: %s", file_name, exc)
                result = ProcessResult(
                    file_name=file_name, file_hash=file_hash, source=source, processed_at=now,
                    status=Status.FAILED, model=self.extractor.model,
                    issues=[Issue(code="EXTRACTION_FAILED", severity=Severity.ERROR, message=str(exc))],
                )

        if write and self.sink:
            self.sink.write(result)
            result.written = True
        if notify and self.notifier and result.status != Status.OK:
            self.notifier.notify(result)

        key = invoice_key(result.invoice) if result.invoice else None
        log.info("%s -> %s %s", file_name, result.status.value, key or "")
        return result
