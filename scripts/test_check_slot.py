import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.check_slot import slot_published


class CheckSlotTests(unittest.TestCase):
    def test_matches_slot_and_today(self):
        videos = [
            {"slot": "6", "created_at": "2026-12-17T03:55:00+00:00"},
            {"slot": "12", "created_at": "2026-12-17T09:55:00+00:00"},
        ]
        self.assertTrue(slot_published(videos, "6", today="2026-12-17"))
        self.assertTrue(slot_published(videos, 12, today="2026-12-17"))

    def test_requires_every_scheduled_format(self):
        videos = [
            {
                "slot": "18",
                "format": "vertical",
                "created_at": "2026-12-17T17:10:00+00:00",
            }
        ]
        self.assertFalse(
            slot_published(
                videos, "18", today="2026-12-17", formats=["landscape", "vertical"]
            )
        )
        self.assertTrue(
            slot_published(videos, "18", today="2026-12-17", formats=["vertical"])
        )

    def test_ignores_other_slots_and_dates(self):
        videos = [
            {"slot": "6", "created_at": "2026-12-17T03:55:00+00:00"},
            {"slot": "12", "created_at": "2026-12-16T09:55:00+00:00"},
            {"created_at": "2026-12-17T09:55:00+00:00"},
        ]
        self.assertFalse(slot_published(videos, "12", today="2026-12-17"))
        self.assertFalse(slot_published(videos, "18", today="2026-12-17"))
        self.assertFalse(slot_published(videos, "", today="2026-12-17"))


if __name__ == "__main__":
    unittest.main()
