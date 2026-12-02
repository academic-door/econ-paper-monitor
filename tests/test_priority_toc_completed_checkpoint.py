"""Broad priority TOC partial completion preserves real per-journal evidence."""
from datetime import UTC, datetime
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fetch_priority_toc as toc
from audit_source_health import specialized_paths
from common import read_json

TE = "theoretical-economics"
QE = "quantitative-economics"


def state(count, publisher=True):
    return {"count": count, "fallback_count": 0, "publisher_ok": publisher,
            "failed": 0 if publisher else 1, "outcomes": ["SUCCESS" if publisher else "NETWORK_FAILURE"]}


def test_checkpoint_preserves_uncompleted_raw_records_and_exact_status(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(toc, "record_source", lambda key, **kwargs: calls.append((key, kwargs)))
    output = tmp_path / "raw.json"
    old = [{"journal_id": TE, "title": "old TE"}, {"journal_id": QE, "title": "old QE"}]
    new = [{"journal_id": TE, "title": "new TE"}, {"journal_id": QE, "title": "partial QE"}]
    completed = set()
    toc.checkpoint_completed_journal(output, old, new, completed, TE, state(1))
    assert read_json(output, []) == [old[1], new[0]]
    assert completed == {TE}
    assert [key for key, _ in calls] == [f"priority-toc:journal:{TE}"]
    assert calls[0][1]["details"]["journals"][TE]["publisher_ok"]
    toc.checkpoint_completed_journal(output, old, new, completed, QE, state(1, False))
    assert read_json(output, []) == new
    assert calls[-1][1]["details"]["journals"][QE]["publisher_ok"] is False


def test_checkpoint_newest_exact_evidence_and_no_sibling_freshness():
    now = datetime(2026, 12, 2, 13, tzinfo=UTC)
    old = {"updated_at": "2026-11-19T12:43:56+00:00", "ok": True,
           "journals": {TE: toc.journal_result(state(37)), QE: toc.journal_result(state(15))}}
    fresh = {"updated_at": "2026-12-02T12:00:00+00:00", "ok": True,
             "journals": {TE: toc.journal_result(state(37))}}
    sources = {"priority-toc": old, f"priority-toc:journal:{TE}": fresh}
    assert "priority-toc" in specialized_paths(TE, {"sources": sources}, now, 7)[0]
    assert "priority-toc" not in specialized_paths(QE, {"sources": sources}, now, 7)[0]
    failure = {"updated_at": "2026-12-02T12:10:00+00:00", "ok": False,
               "journals": {TE: toc.journal_result(state(0, False))}}
    sources[f"priority-toc:journal:{TE}"] = failure
    paths, _, failures = specialized_paths(TE, {"sources": sources}, now, 7)
    assert "priority-toc" not in paths
    assert any(f["message"] == "NETWORK_FAILURE" for f in failures)
    sources["priority-toc"] = {"updated_at": "2026-12-02T12:20:00+00:00", "ok": True,
                               "journals": {TE: toc.journal_result(state(37))}}
    assert "priority-toc" in specialized_paths(TE, {"sources": sources}, now, 7)[0]
