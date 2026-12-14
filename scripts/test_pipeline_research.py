import pathlib
import sys
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.run import (
    collect_query,
    collect_selected_research,
    in_date_range,
    is_published_today,
    parse_date_value,
    published_uk_date,
    research_date_range,
    uk_today,
)


class ResearchDateTests(unittest.TestCase):
    def test_uk_today_uses_london_time(self):
        now = datetime(2026, 7, 1, 23, 30, tzinfo=timezone.utc)
        self.assertEqual(uk_today(now).isoformat(), "2026-07-02")

    def test_rfc822_published_date_is_converted_to_uk_time(self):
        entry = {"published": "Sat, 12 Dec 2026 07:30:24 GMT"}
        self.assertEqual(published_uk_date(entry).isoformat(), "2026-12-12")

    def test_iso_published_date_is_supported(self):
        entry = {"published": "2026-12-11T23:30:00Z"}
        self.assertEqual(published_uk_date(entry).isoformat(), "2026-12-11")

    def test_undated_and_invalid_entries_are_not_today(self):
        today = uk_today()
        self.assertIsNone(published_uk_date({}))
        self.assertFalse(is_published_today({}, today))
        self.assertFalse(is_published_today({"published": "not-a-date"}, today))

    def test_only_same_uk_day_is_accepted(self):
        today = datetime(2026, 12, 12, 9, 0, tzinfo=timezone.utc)
        self.assertTrue(
            is_published_today(
                {"published": "Sat, 12 Dec 2026 07:30:24 GMT"}, uk_today(today)
            )
        )
        self.assertFalse(
            is_published_today(
                {"published": "Fri, 11 Dec 2026 23:30:24 GMT"}, uk_today(today)
            )
        )


class ResearchVerificationTests(unittest.TestCase):
    RSS = """<?xml version="1.0"?>
    <rss><channel><item>
      <title>RSS says today</title>
      <link>https://example.com/story</link>
      <pubDate>Sun, 14 Dec 2026 08:00:00 GMT</pubDate>
      <description>A story</description>
      <source url="https://example.com">Example</source>
    </item></channel></rss>"""

    def feed_response(self):
        return SimpleNamespace(
            content=self.RSS.encode("utf-8"),
            raise_for_status=lambda: None,
        )

    def test_query_rejects_article_whose_publisher_date_is_yesterday(self):
        article = {
            "title": "RSS says today",
            "source": "Example",
            "url": "https://example.com/story",
            "summary": "",
            "published_date": "2026-12-13",
            "date_verified": True,
        }
        with (
            patch("pipeline.run.requests.get", return_value=self.feed_response()),
            patch("pipeline.run.collect_article", return_value=article),
        ):
            rows = collect_query("test", "2026-12-14", "2026-12-14")
        self.assertEqual(rows, [])

    def test_query_keeps_article_verified_inside_range(self):
        article = {
            "title": "Verified story",
            "source": "Example",
            "url": "https://example.com/story",
            "summary": "",
            "published_date": "2026-12-14",
            "date_verified": True,
        }
        with (
            patch("pipeline.run.requests.get", return_value=self.feed_response()),
            patch("pipeline.run.collect_article", return_value=article),
        ):
            rows = collect_query("test", "2026-12-14", "2026-12-14")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["published_date"], "2026-12-14")
        self.assertTrue(rows[0]["date_verified"])

    def test_selected_research_filters_outside_dates(self):
        article = {
            "title": "Yesterday",
            "source": "Example",
            "url": "https://example.com/story",
            "summary": "",
            "published_date": "2026-12-13",
            "date_verified": True,
        }
        with patch("pipeline.run.collect_article", return_value=article):
            rows = collect_selected_research(
                [{"title": "Yesterday", "url": "https://example.com/story"}],
                "2026-12-14",
                "2026-12-14",
            )
        self.assertEqual(rows, [])

    def test_date_range_validation(self):
        self.assertEqual(parse_date_value("2026-12-14").isoformat(), "2026-12-14")
        self.assertIsNone(parse_date_value("14/12/2026"))
        with self.assertRaises(RuntimeError):
            research_date_range("2026-12-15", "2026-12-14")
        with self.assertRaises(RuntimeError):
            research_date_range("not-a-date", "")
        self.assertTrue(in_date_range("2026-12-14", *research_date_range("2026-12-14", "2026-12-14")))
        self.assertFalse(in_date_range("2026-12-13", *research_date_range("2026-12-14", "2026-12-14")))


if __name__ == "__main__":
    unittest.main()
