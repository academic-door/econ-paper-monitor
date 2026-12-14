from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import fetch_jare_local as local
from audit_source_health import inspect_journal


def test_local_jare_valid_capture_and_failure_preserves_raw(tmp_path, monkeypatch):
    row = {"id": 42, "acf": {
        "preprint_title": "A verified JARE article",
        "ppauthor": "First Author; Second Author",
        "ppabstract": "The publisher supplies the complete abstract of this article.",
        "ppissue_date": "2026-09-15",
        "ppdirect_pdf_link": "https://ageconsearch.umn.edu/record/1234",
    }}
    monkeypatch.setattr(local, "fetch_rest", lambda: json.dumps([row]))
    monkeypatch.setattr(local, "load_journals", lambda: [
        {"id": local.JOURNAL_ID, "title": "Journal of Agricultural and Resource Economics"}
    ])
    out, status = tmp_path / "raw.json", tmp_path / "status.json"
    result = local.run_pipeline(out, status)
    assert result["ok"] and result["count"] == 1
    assert result["authors_available"] == result["abstracts_available"] == result["dates_available"] == 1
    rows = json.loads(out.read_text(encoding="utf-8"))
    assert rows[0]["raw_data"]["jare_acquisition"] == "local-windows-rest"
    assert rows[0]["source"] == "priority_toc"
    assert rows[0]["published_online"] == "2026-09-15"
    before = out.read_bytes()
    monkeypatch.setattr(local, "fetch_rest", lambda: "[]")
    failure = local.run_pipeline(out, status)
    assert not failure["ok"]
    assert failure["last_success_at"] == result["last_success_at"]
    assert out.read_bytes() == before


def test_local_jare_health_is_fresh_and_not_double_counted():
    now = datetime(2026, 12, 13, 14, tzinfo=timezone.utc)
    stamp = now.isoformat()
    journal = {"id": local.JOURNAL_ID, "title": "JARE"}
    registry = {"journals": {local.JOURNAL_ID: {
        "last_crossref_status": "ok", "last_checked_at": stamp,
    }}}
    local_status = {"ok": True, "state": "published", "count": 17,
                    "source": "jare-local-rest", "updated_at": stamp}
    row = inspect_journal(journal, registry, date(2026, 12, 13), now, 1.5,
                          local_jare_status=local_status)
    assert row["level"] == "healthy"
    assert "jare-local-rest" in row["usable_paths"]
    stale = {**local_status, "updated_at": (now - timedelta(days=3)).isoformat()}
    row = inspect_journal(journal, registry, date(2026, 12, 13), now, 1.5,
                          local_jare_status=stale)
    assert "jare-local-rest" not in row["usable_paths"]
    cloud = {"sources": {"priority-toc:jare": {"updated_at": stamp,
        "journals": {local.JOURNAL_ID: {"ok": True, "publisher_ok": True}}}}}
    row = inspect_journal(journal, registry, date(2026, 12, 13), now, 1.5,
                          cloud, local_jare_status=local_status)
    assert "priority-toc" in row["usable_paths"]
    assert "jare-local-rest" not in row["usable_paths"]
