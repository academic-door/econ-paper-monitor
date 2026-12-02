"""The audit only flags review cases; it never promotes or mutates records."""
import sys
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from audit_top5_china import audit, screen

def test_audit_distinguishes_tag_signal_and_missing():
    journal = "american-economic-review"
    base = {"journal_id": journal, "journal": "American Economic Review", "source_type": "journal_article",
            "first_seen": "2026-12-02T12:00:00+00:00"}
    rows = [
        dict(base, id="1", title="Evidence from Chinese households", abstract="Data from China.", china_related=True),
        dict(base, id="2", title="Migration and wages", abstract="We use Chinese and Indian workers in our analysis.",
             china_related=False, china_related_source="ai", china_relevance_status="none"),
        dict(base, id="3", title="Market design", abstract=""),
        dict(base, id="4", title="Networks and markets", abstract="We use data from Vietnam.", abstract_completeness="preview"),
        dict(base, id="5", title="Correction to a prior paper", abstract="Correction notice."),
    ]
    before = deepcopy(rows)
    summary, review = audit(rows)
    result = summary[journal]
    assert result["public_unique"] == 5
    assert result["missing_abstract"] == 1
    assert result["preview_abstract"] == 1
    assert result["notice_suspect"] == 1
    assert screen(rows[1])["explicit_signal"]
    assert any(x["id"] == "2" for x in review)
    assert rows == before
