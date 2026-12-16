from conftest import SAMPLES
from fastapi.testclient import TestClient

from invoice_ai import api
from invoice_ai.config import Settings
from invoice_ai.pipeline import Pipeline


def client(tmp_path, fixture_extractor, token="secret"):
    settings = Settings(api_token=token)
    pipeline = Pipeline(fixture_extractor)
    api.app.dependency_overrides = {
        api.get_settings: lambda: settings,
        api.get_pipeline: lambda: pipeline,
    }
    return TestClient(api.app)


def test_requires_token(tmp_path, fixture_extractor):
    c = client(tmp_path, fixture_extractor)
    pdf = (SAMPLES / "northwind-logistics-NW-55310.pdf").read_bytes()
    r = c.post("/invoices", files={"file": ("northwind-logistics-NW-55310.pdf", pdf, "application/pdf")})
    assert r.status_code == 401


def test_process_invoice(tmp_path, fixture_extractor):
    c = client(tmp_path, fixture_extractor)
    pdf = (SAMPLES / "northwind-logistics-NW-55310.pdf").read_bytes()
    r = c.post("/invoices", headers={"X-API-Key": "secret"},
               files={"file": ("northwind-logistics-NW-55310.pdf", pdf, "application/pdf")})
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "NEEDS_REVIEW"
    assert body["invoice"]["invoice_number"] == "NW-55310"
    assert body["invoice_key"] == "227654321|nw55310"
    assert body["row"]["Status"] == "NEEDS_REVIEW"
    assert body["row"]["Total"] == 1024.2
    assert body["row"]["Issues"].startswith("Line items add up to 752.20")
    assert list(body["row"])[:3] == ["Status", "Vendor", "Invoice #"]
    assert list(tmp_path.iterdir()) == []  # the API stores nothing


def test_rejects_unsupported_type(tmp_path, fixture_extractor):
    c = client(tmp_path, fixture_extractor)
    r = c.post("/invoices", headers={"X-API-Key": "secret"},
               files={"file": ("notes.docx", b"x", "application/octet-stream")})
    assert r.status_code == 415
