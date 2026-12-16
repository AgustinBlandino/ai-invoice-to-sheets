import json
from pathlib import Path

import pytest

from invoice_ai.models import InvoiceData

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ROOT / "samples" / "invoices"
EXPECTED = ROOT / "samples" / "expected"


class FixtureExtractor:
    """Stands in for Claude: returns the hand-checked expected JSON for each sample file."""

    model = "fixture"

    def __init__(self):
        self.calls = []

    def extract(self, data: bytes, file_name: str) -> InvoiceData:
        self.calls.append(file_name)
        path = EXPECTED / (Path(file_name).stem + ".json")
        return InvoiceData.model_validate(json.loads(path.read_text()))


@pytest.fixture
def fixture_extractor():
    return FixtureExtractor()


def load_expected(name: str) -> InvoiceData:
    return InvoiceData.model_validate(json.loads((EXPECTED / f"{name}.json").read_text()))
