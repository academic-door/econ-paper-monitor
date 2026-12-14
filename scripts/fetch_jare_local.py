"""Capture the official JARE REST list on the existing Windows supplement lane.

The public REST endpoint works with the system HTTP client on the local
runner. Reuse the ordinary priority-TOC parser; no cookies or access bypass.
A failure must not replace a previous raw capture with an empty list.
"""
from __future__ import annotations

import argparse
import base64
import json
import subprocess
from pathlib import Path

from common import DATA_DIR, load_journals, now_iso, read_json, today_str, write_json
from fetch_priority_toc import TARGETS, jare_article_records, jare_rest_blocks

JOURNAL_ID = "journal-of-agricultural-and-resource-economics"
TARGET = TARGETS[JOURNAL_ID][0]


def fetch_rest() -> str:
    url = TARGET["url"]
    command = (
        "$ErrorActionPreference='Stop';"
        f"$r=Invoke-WebRequest -Uri '{url}' -UseBasicParsing -TimeoutSec 12;"
        "if($r.StatusCode -ne 200){throw 'JARE REST non-200'};"
        "[Convert]::ToBase64String($r.RawContentStream.ToArray())"
    )
    result = subprocess.run(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
        capture_output=True, text=True, timeout=20, check=True,
    )
    return base64.b64decode(result.stdout.strip(), validate=True).decode("utf-8-sig")


def run_pipeline(output: Path, status_path: Path) -> dict:
    previous = read_json(status_path, {})
    try:
        payload = fetch_rest()
        blocks = jare_rest_blocks(payload)
        if not blocks or len(blocks) != len(json.loads(payload)):
            raise ValueError("empty or partially parsed JARE REST list")
        journal = next(j for j in load_journals() if j["id"] == JOURNAL_ID)
        records = jare_article_records(
            journal, TARGET, blocks, acquisition="local-windows-rest",
            rest_outcome="SUCCESS", max_items=len(blocks),
        )
        write_json(output, records)
        stamp = now_iso()
        status = {
            "ok": True, "state": "published", "updated_at": stamp,
            "last_success_at": stamp, "count": len(records),
            "authors_available": sum(bool(r["authors"]) for r in records),
            "abstracts_available": sum(bool(r["abstract"]) for r in records),
            "dates_available": sum(bool(r["published_online"]) for r in records),
            "source": "jare-local-rest",
        }
    except Exception as exc:
        status = {
            "ok": False, "state": "error", "updated_at": now_iso(),
            "last_success_at": previous.get("last_success_at"),
            "count": 0, "source": "jare-local-rest",
            "message": type(exc).__name__,
        }
    write_json(status_path, status)
    print(f"JARE local REST ok={status['ok']} count={status['count']}")
    return status


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "raw" / "jare-local" / f"{today_str()}.json")
    parser.add_argument("--status", type=Path, default=DATA_DIR / "local_jare_status.json")
    args = parser.parse_args()
    if not run_pipeline(args.output, args.status)["ok"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
