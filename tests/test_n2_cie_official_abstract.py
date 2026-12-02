"""Offline fixtures for CIE named official abstract and preview recovery."""

from __future__ import annotations

import io
import sys
import unittest
from copy import deepcopy
from datetime import date
from email.message import Message
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import build_metadata_retry_queue as queue
import enrich_metadata
import fetch_cn_journals
from public_integrity import merge_record
from sources import cie_official as cie


TITLE = "中国经济的区域发展与产业协同"
FULL = "本文分析区域发展与产业协同的理论机制和经验事实。" * 20
PREVIEW = FULL[:200] + "..."
URL = "http://ciejournal.ajcass.com/Magazine/Show?id=123993"
HTTPS = URL.replace("http:", "https:")


def record(**updates):
    return {
        "id": "url:synthetic-cie", "journal": cie.JOURNAL, "journal_id": cie.JOURNAL_ID,
        "source_type": "journal", "source": "cn-official", "title": TITLE,
        "url": URL, "authors": ["测试作者"], "doi": None,
        "first_seen": "2026-11-26T13:17:18+00:00",
        "available_online": "2026-12-01", "published_online": "2026-12-01",
        "date_source": "cnki_rss_pubdate", "date_confidence": "A",
        "source_issue": "2026 年,第 10 期 :5-29 页",
        "abstract": PREVIEW, "abstract_zh": PREVIEW, "abstract_completeness": "preview",
        "abstract_truncated": True, "abstract_status_code": "preview_truncated",
        **updates,
    }


def page(title=TITLE, abstract=FULL, label="摘要："):
    return (
        '<html><head><title>中国工业经济</title></head><body>'
        f'<span style="color: #044693; font-size: 16px; font-weight: bold;">{title}</span>'
        f'<table><tbody><tr style="text-align: left;"><td valign="middle">{label}</td>'
        f'<td style="line-height: 28px;">{abstract}</td></tr>'
        '<tr><td>年.期:页码</td><td>2026.10:5-29</td></tr></tbody></table></body></html>'
    )


class Response:
    status = 200

    def __init__(self, body, url=HTTPS):
        self.body = io.BytesIO(body.encode("utf-8"))
        self.url = url
        self.headers = Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.body.close()

    def geturl(self):
        return self.url

    def read(self, amount):
        return self.body.read(amount)


class CIETests(unittest.TestCase):
    def test_real_shape_and_exact_title(self):
        self.assertEqual(cie.parse_official_abstract(record(), page()), FULL)
        for bad in (page(title="另一篇文章"), page(abstract=PREVIEW),
                    page(abstract="完全无关的内容。" * 40), page(label="关键词："),
                    page() + page(), "<html>login</html>"):
            self.assertEqual(cie.parse_official_abstract(record(), bad), "")

    def test_source_scope(self):
        for bad in (record(journal="中国农村经济"), record(journal_id="wrong"),
                    record(url=URL.replace("ciejournal.ajcass.com", "example.org")),
                    record(url=URL + "&other=1"), record(url=URL + "#wrong")):
            self.assertFalse(cie.needs_abstract(bad))
        self.assertFalse(cie.needs_abstract(record(abstract=FULL, abstract_completeness="full",
                                                  abstract_truncated=False, abstract_status_code="available")))

    @patch.object(cie.urllib.request, "urlopen")
    def test_recovery_and_no_date_mutation(self, mocked):
        for route in (enrich_metadata.enrich_record, enrich_metadata.enrich_abstract_record):
            item = record()
            original = deepcopy(item)
            mocked.return_value = Response(page())
            changed, status = route(item, 12)
            self.assertTrue(changed)
            self.assertEqual(status, "cie-official-abstract:SUCCESS")
            self.assertEqual(item["abstract"], FULL)
            self.assertEqual(item["abstract_zh"], FULL)
            self.assertEqual(item["abstract_source"], cie.SOURCE)
            self.assertEqual(item["abstract_completeness"], "full")
            self.assertNotIn("abstract_truncated", item)
            for field in ("id", "title", "url", "doi", "authors", "first_seen", "available_online",
                          "published_online", "date_source", "date_confidence", "source_issue"):
                self.assertEqual(item[field], original[field])
            self.assertEqual(mocked.call_args.args[0].full_url, HTTPS)
            self.assertEqual(mocked.call_args.kwargs["timeout"], 8)
            self.assertFalse(cie.recover(item, 12)[0])

    @patch.object(cie.urllib.request, "urlopen")
    def test_wrong_redirect_and_failed_preview_preserve_state(self, mocked):
        item = record()
        before = deepcopy(item)
        mocked.return_value = Response(page(), HTTPS.replace("123993", "999999"))
        self.assertFalse(enrich_metadata.enrich_abstract_record(item, 12)[0])
        self.assertFalse(enrich_metadata.update_abstract_attempt_status(item, "failed"))
        self.assertEqual(item, before)

    def test_preview_queue_and_priority(self):
        item = record()
        queued = queue.queue_item(item, date(2026, 12, 2), date(2026, 11, 2))
        self.assertIn("preview_abstract", queued["reasons"])
        self.assertEqual(enrich_metadata.abstract_enrich_priority(item)[:2], (0, 0))
        self.assertIsNone(queue.queue_item(record(journal="Other", journal_id="other"),
                                          date(2026, 12, 2), date(2026, 11, 2)))

    @patch.object(cie.urllib.request, "urlopen")
    def test_initial_toc_and_daily_seen_merge(self, mocked):
        item = record(abstract=None, abstract_zh=None, abstract_completeness="missing",
                      abstract_truncated=False, abstract_status_code="missing_retry")
        mocked.return_value = Response(page())
        with patch.object(fetch_cn_journals, "DETAIL_LIMIT", 1), patch.object(fetch_cn_journals, "DETAIL_ATTEMPTED", 0):
            fetch_cn_journals.enrich_cn_detail(item)
        self.assertEqual(item["abstract"], FULL)
        seen = record()
        merge_record(seen, item)
        self.assertEqual(seen["abstract"], FULL)
        self.assertEqual(seen["abstract_zh"], FULL)
        self.assertEqual(seen["abstract_completeness"], "full")
        self.assertNotIn("abstract_truncated", seen)
        merge_record(item, record())
        self.assertEqual(item["abstract"], FULL)
        self.assertEqual(item["abstract_completeness"], "full")


if __name__ == "__main__":
    unittest.main()
