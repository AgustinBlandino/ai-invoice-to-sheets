from conftest import SAMPLES, FixtureExtractor

from invoice_ai.extractor import ExtractionError
from invoice_ai.models import Status
from invoice_ai.pipeline import Pipeline
from invoice_ai.sinks import CsvSink
from invoice_ai.sources import process_path


class RecordingNotifier:
    def __init__(self):
        self.sent = []

    def notify(self, result):
        self.sent.append(result)


def test_end_to_end_on_samples(tmp_path, fixture_extractor):
    notifier = RecordingNotifier()
    pipeline = Pipeline(fixture_extractor, CsvSink(str(tmp_path)), notifier)

    results = {r.file_name: r for r in process_path(pipeline, SAMPLES)}

    assert results["acme-office-supplies-INV-10482.pdf"].status == Status.OK
    assert results["brightline-cloud-BL-2026-1187-scanned.pdf"].status == Status.OK
    assert results["distribuidora-del-sur-A-0003-00012877.pdf"].status == Status.OK

    resent = results["resent-acme-office-supplies-INV-10482.pdf"]
    assert resent.status == Status.NEEDS_REVIEW
    assert [i.code for i in resent.issues] == ["DUPLICATE"]

    northwind = results["northwind-logistics-NW-55310.pdf"]
    assert northwind.status == Status.NEEDS_REVIEW
    assert "LINE_ITEMS_MISMATCH" in {i.code for i in northwind.issues}

    assert {r.file_name for r in notifier.sent} == {
        "resent-acme-office-supplies-INV-10482.pdf", "northwind-logistics-NW-55310.pdf"}

    rows = (tmp_path / "invoices.csv").read_text().splitlines()
    assert len(rows) == 1 + 5
    lines = (tmp_path / "line_items.csv").read_text().splitlines()
    assert len(lines) == 1 + 4 + 4 + 3 + 3 + 3


def test_same_file_twice_skips_extraction(tmp_path, fixture_extractor):
    pipeline = Pipeline(fixture_extractor, CsvSink(str(tmp_path)), None)
    path = SAMPLES / "acme-office-supplies-INV-10482.pdf"
    pipeline.process(path.read_bytes(), path.name)
    second = pipeline.process(path.read_bytes(), path.name)
    assert second.issues[0].code == "DUPLICATE_FILE"
    assert fixture_extractor.calls == [path.name]  # Claude is not called (or billed) again


def test_extraction_failure_is_reported_not_raised(tmp_path):
    class Broken(FixtureExtractor):
        def extract(self, data, file_name):
            raise ExtractionError("Claude API error 529: overloaded")

    notifier = RecordingNotifier()
    pipeline = Pipeline(Broken(), CsvSink(str(tmp_path)), notifier)
    result = pipeline.process(b"%PDF-1.4 fake", "x.pdf")
    assert result.status == Status.FAILED
    assert notifier.sent == [result]
