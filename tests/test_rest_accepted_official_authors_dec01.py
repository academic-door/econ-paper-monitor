"""REStud Dec 1 first-party authors: exact identity and immutable metadata."""

import json
import sys
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import apply_overrides

CASES = {
    "url:39245e722883d9a5": ("Job levels and Wages", "https://www.restud.com/job-levels-and-wages/", ["Christian Bayer","Moritz Kuhn"]),
    "url:cbf4b267d17e4e7b": ("Markups, Labor Market Inequality and the Nature of Work", "https://www.restud.com/markups-labor-market-inequality-and-the-nature-of-work/", ["Greg Kaplan","Piotr Zoch"]),
    "url:8066056c2edf59a3": ("Does Speculation in Financial Markets Have Real Effects?", "https://www.restud.com/does-speculation-in-financial-markets-have-real-effects/", ["Tao Li","Mark Loewenstein"]),
}


def test_verified_dec01_bylines_and_identity_invariance():
    overrides = apply_overrides.load_overrides(ROOT / "data/manual_overrides.yml")
    records = json.loads((ROOT / "data/daily/2026-12-01.json").read_text(encoding="utf-8"))
    actual = {row["id"]: row for row in records if row.get("id") in CASES}
    assert set(actual) == set(CASES)
    for identity, (title, url, authors) in CASES.items():
        row = actual[identity]
        assert row["title"] == title
        assert row["journal"] == "Review of Economic Studies"
        assert row["url"] == url
        assert overrides[identity]["authors"] == authors
        assert "Ann" not in authors
        missing = deepcopy(row)
        missing["authors"] = []
        missing["authors_status_code"] = "missing_retry"
        missing["authors_status"] = "作者信息待核验"
        assert apply_overrides.apply_to_record(missing, overrides[identity])
        assert missing["authors"] == authors
        assert missing["authors_status_code"] == "available"
        assert not apply_overrides.apply_to_record(missing, overrides[identity])
        for field in ("id", "detail_key", "first_seen", "available_online", "published_online", "date_source", "date_confidence", "doi", "url", "abstract"):
            assert missing.get(field) == row.get(field)
        seen = {"id": identity, "authors": [], "first_seen": row["first_seen"]}
        assert apply_overrides.apply_to_record(seen, overrides[identity])
        assert seen["authors"] == authors
        assert seen["first_seen"] == row["first_seen"]
