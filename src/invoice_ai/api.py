"""HTTP API: send an invoice, get back extracted data, validation issues and a sheet-ready row.

POST /invoices  (multipart field "file")

The API stores nothing. In the n8n workflow, n8n checks for duplicates in the
Google Sheet, appends the row and sends the alert, all with the client's own
Google login.
"""

from __future__ import annotations

import hmac
import logging
from functools import lru_cache

from fastapi import Depends, FastAPI, Header, HTTPException, UploadFile

from .config import Settings
from .extractor import ExtractionError, detect_media_type
from .factory import build_pipeline
from .models import ProcessResult
from .pipeline import Pipeline
from .sinks import invoice_row_dict
from .validator import invoice_key

log = logging.getLogger(__name__)
app = FastAPI(title="AI Invoice to Sheets", version="0.2.0")
MAX_BYTES = 20 * 1024 * 1024


class InvoiceResponse(ProcessResult):
    invoice_key: str | None = None
    row: dict


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


@lru_cache
def get_pipeline() -> Pipeline:
    return build_pipeline(get_settings(), with_csv=False)


def check_token(x_api_key: str = Header(default=""),
                settings: Settings = Depends(get_settings)) -> None:
    expected = settings.api_token
    if expected and not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/invoices", response_model=InvoiceResponse, dependencies=[Depends(check_token)])
async def process_invoice(file: UploadFile, source: str = "api",
                          pipeline: Pipeline = Depends(get_pipeline)) -> InvoiceResponse:
    name = file.filename or "upload.pdf"
    try:
        detect_media_type(name)
    except ExtractionError as exc:
        raise HTTPException(status_code=415, detail=str(exc)) from exc
    data = await file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    if len(data) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="File larger than 20 MB")
    result = pipeline.process(data, name, source=source, write=False)
    return InvoiceResponse(
        **result.model_dump(),
        invoice_key=invoice_key(result.invoice) if result.invoice else None,
        row=invoice_row_dict(result),
    )
