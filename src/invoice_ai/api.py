"""HTTP API so n8n, Make or Zapier can send invoices to the pipeline.

POST /invoices  (multipart field "file")  ->  ProcessResult JSON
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

log = logging.getLogger(__name__)
app = FastAPI(title="AI Invoice to Sheets", version="0.1.0")
MAX_BYTES = 20 * 1024 * 1024


@lru_cache
def get_settings() -> Settings:
    return Settings.from_env()


@lru_cache
def get_pipeline() -> Pipeline:
    return build_pipeline(get_settings())


def check_token(x_api_key: str = Header(default=""),
                settings: Settings = Depends(get_settings)) -> None:
    expected = settings.api_token
    if expected and not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}


@app.post("/invoices", response_model=ProcessResult, dependencies=[Depends(check_token)])
async def process_invoice(file: UploadFile, source: str = "api", write: bool = True,
                          notify: bool = True,
                          pipeline: Pipeline = Depends(get_pipeline)) -> ProcessResult:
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
    return pipeline.process(data, name, source=source, write=write, notify=notify)
