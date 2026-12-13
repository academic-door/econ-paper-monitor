from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import enrich_metadata as enrich


def test_verified_published_jpe_repec_abstract(monkeypatch):
    record = {
        "journal": "Journal of Political Economy",
        "doi": "10.1086/740226",
        "title": "Financial Aid and Upward Mobility: Evidence from Colombia’s Ser Pilo   Paga",
        "first_seen": "2026-06-26T18:57:45+00:00",
    }
    text = "This synthetic complete article abstract is deliberately long enough to test the named bibliographic field, not a description or working paper."
    page = f"""
    <meta name="handle" content="RePEc:ucp:jpolec:doi:10.1086/740226">
    <meta name="citation_journal_title" content="Journal of Political Economy">
    <meta name="citation_title" content="Financial Aid and Upward Mobility: Evidence from Colombia&#8217;s Ser Pilo Paga">
    <meta name="citation_abstract" content="{text}">
    <meta name="description" content="Do not use this field.">
    """
    monkeypatch.setattr(enrich, "fetch_text_and_url", lambda url, timeout: (page, url))
    assert enrich.verified_jpe_repec_abstract(record, 10) == {
        "abstract": text, "abstract_source": "repec_publisher:ucp_jpolec:citation_abstract"
    }
    assert enrich.verified_jpe_repec_abstract({**record, "doi": "10.1086/744505"}, 10) == {}
    assert enrich.verified_jpe_repec_abstract({**record, "title": "Different research paper"}, 10) == {}
    assert enrich.verified_jpe_repec_abstract({**record, "journal": "Other Journal"}, 10) == {}
    for bad in (page.replace("RePEc:ucp:jpolec:doi:10.1086/740226", "RePEc:nbr:nberwo:31737"),
                page.replace(text, text + "...")):
        monkeypatch.setattr(enrich, "fetch_text_and_url", lambda url, timeout, bad=bad: (bad, url))
        assert enrich.verified_jpe_repec_abstract(record, 10) == {}
    monkeypatch.setattr(enrich, "fetch_text_and_url", lambda url, timeout: (page, "https://other.example/"))
    assert enrich.verified_jpe_repec_abstract(record, 10) == {}
    assert record["first_seen"] == "2026-06-26T18:57:45+00:00"
