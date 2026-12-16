"""Command line entry point: `invoice-ai process|watch|imap|serve`."""

from __future__ import annotations

import argparse
import logging
import os
import sys
from pathlib import Path

from .config import Settings
from .factory import build_pipeline
from .models import Status
from .sources import poll_imap, process_path, watch_folder


def _print_results(results) -> int:
    width = max((len(r.file_name) for r in results), default=10)
    for r in results:
        inv = r.invoice
        total = f"{inv.total:>12,.2f} {inv.currency or ''}" if inv and inv.total is not None else " " * 16
        print(f"{r.status.value:<13} {r.file_name:<{width}} {total}  {r.issue_summary}")
    ok = sum(r.status == Status.OK for r in results)
    print(f"\n{len(results)} processed: {ok} OK, {len(results) - ok} need review.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="invoice-ai", description=__doc__)
    parser.add_argument("--sink", choices=["sheets", "csv"], help="Override SINK from .env")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("process", help="Process a file or every invoice in a folder")
    p.add_argument("path", type=Path)
    p.add_argument("--no-alerts", action="store_true")

    w = sub.add_parser("watch", help="Watch a folder for new invoices")
    w.add_argument("folder", type=Path, nargs="?", default=Path("inbox"))
    w.add_argument("--interval", type=int, default=10)

    sub.add_parser("imap", help="Process invoice attachments from unread emails (IMAP)")

    s = sub.add_parser("serve", help="Run the HTTP API used by the n8n workflow")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8000)

    args = parser.parse_args(argv)
    if args.sink:
        os.environ["SINK"] = args.sink
    logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"),
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env()

    if args.command == "serve":
        import uvicorn
        uvicorn.run("invoice_ai.api:app", host=args.host, port=args.port)
        return 0

    pipeline = build_pipeline(settings)
    if args.command == "process":
        if not args.path.exists():
            print(f"Not found: {args.path}", file=sys.stderr)
            return 2
        return _print_results(process_path(pipeline, args.path, notify=not args.no_alerts))
    if args.command == "watch":
        watch_folder(pipeline, args.folder, args.interval)
        return 0
    if args.command == "imap":
        if not (settings.imap_host and settings.imap_user and settings.imap_password):
            print("Set IMAP_HOST, IMAP_USER and IMAP_PASSWORD in .env", file=sys.stderr)
            return 2
        return _print_results(poll_imap(pipeline, settings.imap_host, settings.imap_user,
                                        settings.imap_password, settings.imap_folder))
    return 1


if __name__ == "__main__":
    sys.exit(main())
