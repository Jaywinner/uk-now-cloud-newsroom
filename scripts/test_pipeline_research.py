import pathlib
import sys
import unittest
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.run import is_published_today, published_uk_date, uk_today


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


if __name__ == "__main__":
    unittest.main()
