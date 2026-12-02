"""Read-only audit of TOP5 China-relevance coverage, using public renderer inputs.

No API calls, no record mutations, and no automatic classification decisions.
The screen is intentionally broader than the public classifier, not ground truth.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from typing import Any

from common import DATA_DIR
from enrich_china_relevance import has_explicit_china_signal, has_strong_china_signal
from render_site import (
    article_topics, display_key, is_journal_article, is_public_china_related,
    load_all_daily, public_records, unique_records,
)

TOP5 = (
    "american-economic-review", "econometrica", "journal-of-political-economy",
    "quarterly-journal-of-economics", "review-of-economic-studies",
)
EXTRA = re.compile(
    r"\b(?:china|chinese|sino[- ]|hong kong|taiwan|taipei|macau|macao|prc|"
    r"beijing|peking|shanghai|shenzhen|guangdong|canton|guangzhou|"
    r"wuhan|chengdu|chongqing|tianjin|jiangsu|zhejiang|shandong|"
    r"hukou|renminbi|yuan|qing dynasty|great leap forward|"
    r"one.child policy|belt and road|million.rouble|taiping|"
    r"cultural revolution|people.s republic of china)\b|"
    r"中国|中华|中共|中国大陆|香港|澳门|台湾|臺灣|北京|上海|深圳|广东|"
    r"户籍|人民币|中苏|大跃进|一孩政策|一带一路",
    re.I,
)
NON_RESEARCH = re.compile(
    r"^(?:erratum|corrigendum|correction(?: to)?|retraction(?: notice)?|"
    r"editorial|editor.s note|front matter|back matter|in memoriam|"
    r"book review|comment on|reply to|response to)\b", re.I,
)


def screen(record: dict[str, Any]) -> dict[str, Any]:
    original = str(record.get("abstract") or "")
    title = str(record.get("title") or "")
    combined = " ".join(str(record.get(k) or "") for k in (
        "title", "title_zh", "abstract", "abstract_zh"
    ))
    combined = combined.replace("发展中国家", "").replace("最不发达国家", "")
    matches = sorted({m.group(0).casefold().strip() for m in EXTRA.finditer(combined)})
    preview = bool(record.get("abstract_truncated") or
                   record.get("abstract_completeness") == "preview" or
                   record.get("abstract_status_code") == "preview_truncated")
    status = "missing" if not original.strip() else "preview" if preview else "full_or_unflagged"
    return {
        "topic_member": "china" in article_topics(record),
        "public_china": is_public_china_related(record),
        "explicit_signal": has_explicit_china_signal(record),
        "strong_signal": has_strong_china_signal(record),
        "expanded_signals": matches,
        "status": str(record.get("china_relevance_status") or "unset"),
        "decision_source": str(record.get("china_related_source") or ""),
        "decision_reason": str(record.get("china_relevance_reason") or record.get("china_reason") or "")[:300],
        "abstract_state": status,
        "notice_suspect": bool(NON_RESEARCH.search(title.strip())),
    }


def audit(records: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    public = public_records(records)
    summaries = {}
    review = []
    for journal in TOP5:
        raw = [r for r in records if r.get("journal_id") == journal and is_journal_article(r)]
        eligible = [r for r in public if r.get("journal_id") == journal and is_journal_article(r)]
        unique = unique_records(eligible)
        counts = Counter()
        for row in unique:
            result = screen(row)
            counts["topic_member"] += int(result["topic_member"])
            counts["public_china"] += int(result["public_china"])
            counts["candidate"] += int(result["status"] == "candidate")
            counts["missing_abstract"] += int(result["abstract_state"] == "missing")
            counts["preview_abstract"] += int(result["abstract_state"] == "preview")
            counts["notice_suspect"] += int(result["notice_suspect"])
            untagged_signal = not result["topic_member"] and (
                result["explicit_signal"] or result["strong_signal"] or bool(result["expanded_signals"])
            )
            counts["untagged_signal"] += int(untagged_signal)
            counts["untagged_strong"] += int(not result["topic_member"] and result["strong_signal"])
            if result["topic_member"] or untagged_signal or result["status"] == "candidate" or result["abstract_state"] != "full_or_unflagged" or result["notice_suspect"]:
                review.append({
                    "journal": journal, "key": display_key(row), "id": row.get("id"),
                    "title": row.get("title"), "url": row.get("url"), "doi": row.get("doi"),
                    "first_seen": row.get("first_seen"), **result,
                })
        summaries[journal] = {
            "archive_counter": len(raw), "public_eligible": len(eligible),
            "public_unique": len(unique), "seen_only_unique": sum(bool(r.get("_from_seen_only")) for r in unique),
            **{k: counts[k] for k in ("topic_member", "public_china", "candidate", "missing_abstract", "preview_abstract",
                                      "notice_suspect", "untagged_signal", "untagged_strong")},
        }
    return summaries, review


def main() -> None:
    summary, review = audit(load_all_daily(DATA_DIR / "daily"))
    print("TOP5_AUDIT_SUMMARY " + json.dumps(summary, ensure_ascii=False, sort_keys=True))
    for item in review:
        print("TOP5_AUDIT_REVIEW " + json.dumps(item, ensure_ascii=False, sort_keys=True))
    print("TOP5_AUDIT_END " + json.dumps({"review_rows": len(review), "read_only": True}))


if __name__ == "__main__":
    main()
