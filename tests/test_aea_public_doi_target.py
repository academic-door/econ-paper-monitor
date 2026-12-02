"""Public DOI links must preserve AEA's exact publisher article URL."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from render_site import doi_target, static_detail_body

DOI = "10.1257/aer.20230619"
URL = "https://www.aeaweb.org/articles?id=10.1257%2Faer.20230619"

def test_aea_forthcoming_link_uses_publisher_not_unregistered_doi():
    record = {"doi": DOI, "url": URL, "title": "Example", "date_source": "aea_forthcoming"}
    assert doi_target(record) == URL
    detail = static_detail_body({"doi": DOI, "url": URL, "doi_href": doi_target(record)})
    assert "https://doi.org/" + DOI not in detail
    assert URL in detail
    assert DOI in detail
    assert record["doi"] == DOI

def test_only_exact_first_party_identity_changes_target():
    for url in ("https://example.org/articles?id=" + DOI,
                "https://www.aeaweb.org.evil.example/articles?id=" + DOI,
                "https://www.aeaweb.org/articles?id=10.1257/aer.other",
                "http://www.aeaweb.org/articles?id=" + DOI,
                "https://www.aeaweb.org/articles?id=" + DOI + "&id=another"):
        assert doi_target({"doi": DOI, "url": url}) == "https://doi.org/" + DOI
    assert doi_target({"doi": "10.1093/restud/rdag047", "url": URL}) == "https://doi.org/10.1093/restud/rdag047"
    assert doi_target({"url": URL}) == ""
