"""Input sources: local files/folders and an IMAP mailbox."""

from __future__ import annotations

import email
import imaplib
import logging
import shutil
import time
from email.message import Message
from pathlib import Path
from typing import Iterator

from .extractor import SUPPORTED_TYPES, ExtractionError, detect_media_type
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


def _attachments(msg: Message) -> Iterator[tuple[str, bytes]]:
    for part in msg.walk():
        name = part.get_filename()
        if not name:
            continue
        name = str(email.header.make_header(email.header.decode_header(name)))
        ctype = part.get_content_type()
        if ctype in SUPPORTED_TYPES or _is_supported(name):
            payload = part.get_payload(decode=True)
            if payload:
                yield name, payload


def poll_imap(pipeline: Pipeline, host: str, user: str, password: str,
              folder: str = "INBOX") -> list[ProcessResult]:
    """Process invoice attachments in unread emails, then mark those emails as read."""
    results: list[ProcessResult] = []
    with imaplib.IMAP4_SSL(host) as imap:
        imap.login(user, password)
        imap.select(folder)
        status, data = imap.search(None, "UNSEEN")
        if status != "OK":
            raise RuntimeError(f"IMAP search failed: {status}")
        ids = data[0].split()
        log.info("%d unread email(s) in %s", len(ids), folder)
        for msg_id in ids:
            _, msg_data = imap.fetch(msg_id, "(BODY.PEEK[])")
            msg = email.message_from_bytes(msg_data[0][1])
            sender = msg.get("From", "unknown")
            found = False
            for name, payload in _attachments(msg):
                found = True
                results.append(pipeline.process(payload, name, source=f"email:{sender}"))
            if found:
                imap.store(msg_id, "+FLAGS", "\\Seen")
    return results
