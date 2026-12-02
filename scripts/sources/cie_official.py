"""Bounded first-party abstract recovery for 中国工业经济.

Only the publisher's exact article detail ID and visible title identify a
candidate. Never use the issue label, file upload timestamp, or preview as
an online publication date. Requests use verified HTTPS, without retries.
"""

from __future__ import annotations

import re
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from common import clean_abstract_text


HOST = "ciejournal.ajcass.com"
JOURNAL = "中国工业经济"
JOURNAL_ID = "journal-bf2aa9381f"
SOURCE = "cie_official:abstract_table"
_TITLE = re.compile(
    r'<span\b[^>]*font-size:\s*16px[^>]*font-weight:\s*bold[^>]*>([\s\S]*?)</span>',
    re.I,
)
_ABSTRACT = re.compile(
    r'<tr\b[^>]*>\s*<td\b[^>]*>\s*摘要[：:]?\s*</td>\s*'
    r'<td\b[^>]*>([\s\S]*?)</td>\s*</tr>',
    re.I,
)


def article_id(url: Any) -> str | None:
    try:
        parsed = urllib.parse.urlsplit(str(url or ""))
    except ValueError:
        return None
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.netloc.casefold() != HOST
        or parsed.path != "/Magazine/Show"
        or parsed.fragment
    ):
        return None
    match = re.fullmatch(r"id=(\d{1,12})", parsed.query)
    return match.group(1) if match else None


def in_scope(record: dict[str, Any]) -> bool:
    return (
        record.get("journal") == JOURNAL
        and record.get("journal_id") in {None, "", JOURNAL_ID}
        and bool(record.get("title"))
        and article_id(record.get("url")) is not None
    )


def is_preview(record: dict[str, Any]) -> bool:
    return (
        record.get("abstract_completeness") == "preview"
        or record.get("abstract_truncated") is True
        or record.get("abstract_status_code") == "preview_truncated"
    )


def needs_abstract(record: dict[str, Any]) -> bool:
    return in_scope(record) and (
        not str(record.get("abstract") or "").strip() or is_preview(record)
    )


def _normalized(value: Any) -> str:
    return re.sub(r"\s+", "", unicodedata.normalize("NFKC", clean_abstract_text(value)))


def parse_official_abstract(record: dict[str, Any], html: str) -> str:
    if not needs_abstract(record):
        return ""
    titles = _TITLE.findall(html)
    rows = _ABSTRACT.findall(html)
    if len(titles) != 1 or len(rows) != 1:
        return ""
    if _normalized(titles[0]) != _normalized(record.get("title")):
        return ""
    abstract = clean_abstract_text(rows[0])
    if not 100 <= len(abstract) <= 12_000 or re.search(r"(?:\.{3,}|…+)\s*$", abstract):
        return ""
    if not re.search(r"[\u4e00-\u9fff]", abstract):
        return ""
    prior = _normalized(record.get("abstract"))
    if prior:
        prior = re.sub(r"(?:\.{3,}|…+)$", "", prior)
        normalized = _normalized(abstract)
        if len(normalized) < len(prior) + 60 or not normalized.startswith(prior[:80]):
            return ""
    return abstract


def apply_verified_abstract(record: dict[str, Any], abstract: str) -> bool:
    """Apply only an already verified full abstract; never mutate dates/identity."""
    if not needs_abstract(record) or not abstract:
        return False
    record.update(
        abstract=abstract,
        abstract_zh=abstract,
        abstract_source=SOURCE,
        abstract_status_code="available",
        abstract_completeness="full",
        abstract_enrichment_status="available",
    )
    record.pop("abstract_status", None)
    record.pop("abstract_truncated", None)
    return True


def recover(record: dict[str, Any], timeout: int) -> tuple[bool, str]:
    if not needs_abstract(record):
        return False, "cie-abstract-not-needed"
    identifier = article_id(record.get("url"))
    url = f"https://{HOST}/Magazine/Show?id={identifier}"
    def outcome(code: str) -> tuple[bool, str]:
        print(f"CIE_OFFICIAL_ABSTRACT article_id={identifier} outcome={code}")
        return code == "SUCCESS", f"cie-official-abstract:{code}"

    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Academic-Door-Daily-Door-Source-Quality-Audit/1.0",
                 "Accept": "text/html"},
    )
    try:
        with urllib.request.urlopen(request, timeout=min(max(int(timeout), 1), 8)) as response:
            final_url = response.geturl()
            if (response.status != 200 or response.headers.get_content_type() != "text/html"
                    or not final_url.startswith("https://") or article_id(final_url) != identifier):
                return outcome("UNVERIFIED_RESPONSE")
            payload = response.read(260_001)
            charset = response.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        return outcome(f"HTTP_{exc.code}")
    except (OSError, TimeoutError, urllib.error.URLError):
        return outcome("NETWORK_FAILURE")
    if len(payload) > 260_000:
        return outcome("RESPONSE_TOO_LARGE")
    html = ""
    for encoding in dict.fromkeys((charset, "utf-8", "gb18030")):
        try:
            html = payload.decode(encoding)
            break
        except (UnicodeError, LookupError):
            continue
    abstract = parse_official_abstract(record, html)
    if not abstract:
        return outcome("NO_VERIFIED_FULL_ABSTRACT")
    if not apply_verified_abstract(record, abstract):
        return outcome("NO_CHANGE")
    return outcome("SUCCESS")
