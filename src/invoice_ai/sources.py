"""Local inputs: a single file, a folder, or a watched folder."""

from __future__ import annotations

import logging
import shutil
import time
from pathlib import Path
from typing import Iterator

from .extractor import ExtractionError, detect_media_type
from .models import ProcessResult, Status
from .pipeline import Pipeline

log = logging.getLogger(__name__)


def _is_supported(name: str) -> bool:
    try:
        detect_media_type(name)
        return True
    except ExtractionError:
        return False


def iter_files(path: Path) -> Iterator[Path]:
    if path.is_file():
        yield path
        return
    for p in sorted(path.iterdir()):
        if p.is_file() and _is_supported(p.name):
            yield p


def process_path(pipeline: Pipeline, path: Path, **kwargs) -> list[ProcessResult]:
    return [pipeline.process(p.read_bytes(), p.name, source=f"file:{p.parent.name}", **kwargs)
            for p in iter_files(path)]


def watch_folder(pipeline: Pipeline, inbox: Path, interval: int = 10) -> None:
    """Poll a folder; move each file to processed/ or review/ after handling it."""
    done, review = inbox / "processed", inbox / "review"
    for d in (inbox, done, review):
        d.mkdir(parents=True, exist_ok=True)
    log.info("Watching %s every %ss (Ctrl+C to stop)", inbox, interval)
    while True:
        for p in iter_files(inbox):
            result = pipeline.process(p.read_bytes(), p.name, source="folder")
            target = done if result.status == Status.OK else review
            shutil.move(str(p), target / p.name)
        time.sleep(interval)
