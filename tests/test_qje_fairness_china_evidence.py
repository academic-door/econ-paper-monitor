"""Full-text evidence overrides a title/abstract-only China classification."""
import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from apply_overrides import apply_to_record, load_overrides
from enrich_china_relevance import classify
from render_site import article_topics, is_public_china_related

def test_fairness_china_country_result():
    doi = "10.1093/qje/qjag044"
    override = load_overrides(ROOT / "data/manual_overrides.yml")[doi]
    row = next(x for x in json.loads((ROOT / "data/daily/2026-09-07.json").read_text(encoding="utf-8")) if x.get("doi") == doi)
    assert row["title"] == "Fairness Across the World"
    assert row["journal_id"] == "quarterly-journal-of-economics"
    assert override["china_related"] == "true"
    assert doi in override["china_reason"]
    original = deepcopy(row)
    apply_to_record(row, override)
    assert row["china_related"] is True
    assert row["china_related_source"] == "manual"
    assert row["china_relevance_status"] == "confirmed"
    assert classify(row)[0] == "confirmed"
    assert is_public_china_related(row)
    assert "china" in article_topics(row)
    assert not apply_to_record(row, override)
    for key in ("id", "title", "url", "doi", "first_seen", "available_online", "published_online", "date_source", "date_confidence", "abstract", "abstract_zh", "authors"):
        assert row.get(key) == original.get(key)
