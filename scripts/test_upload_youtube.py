import unittest
from datetime import datetime, timezone

import upload_youtube as yt


class YouTubeMetadataTests(unittest.TestCase):
    def setUp(self):
        self.script = {
            "title": "UK NOW: Today's Top Developments",
            "intro": "The latest UK headlines.",
            "stories": [
                {
                    "headline": "Story one",
                    "source_url": "https://example.com/1",
                    "source_name": "BBC News",
                }
            ],
            "short_clips": [
                {
                    "headline": "Short one",
                    "source_url": "https://example.com/2",
                    "source_name": "BBC News",
                }
            ],
        }

    def test_landscape_metadata(self):
        meta = yt.build_metadata(self.script, "landscape", "private")
        self.assertEqual(meta["status"]["privacyStatus"], "private")
        self.assertTrue(meta["status"]["containsSyntheticMedia"])
        self.assertEqual(meta["snippet"]["categoryId"], "25")
        self.assertEqual(meta["snippet"]["defaultLanguage"], "en-GB")
        self.assertIn("Story one", meta["snippet"]["description"])
        self.assertIn("https://example.com/1", meta["snippet"]["description"])
        self.assertIn("AI-assisted production", meta["snippet"]["description"])
        self.assertNotIn("#Shorts", meta["snippet"]["title"])
        self.assertIn("BBC News", meta["snippet"]["tags"])

    def test_synthetic_disclosure_can_be_disabled(self):
        meta = yt.build_metadata(self.script, "landscape", "private", synthetic=False)
        self.assertFalse(meta["status"]["containsSyntheticMedia"])

    def test_vertical_short_metadata(self):
        meta = yt.build_metadata(self.script, "vertical", "public")
        self.assertIn("#Shorts", meta["snippet"]["title"])
        self.assertIn("Short one", meta["snippet"]["description"])
        self.assertEqual(meta["status"]["privacyStatus"], "public")

    def test_title_override_keeps_shorts(self):
        meta = yt.build_metadata(self.script, "vertical", "private", title_override="My Short")
        self.assertTrue(meta["snippet"]["title"].startswith("My Short #Shorts"))

    def test_upload_cadence(self):
        at_four = datetime(2026, 12, 8, 4, 5, tzinfo=timezone.utc)
        at_five = datetime(2026, 12, 8, 5, 5, tzinfo=timezone.utc)
        self.assertTrue(yt.should_upload(at_four, 4))
        self.assertFalse(yt.should_upload(at_five, 4))
        self.assertTrue(yt.should_upload(at_five, 1))
        self.assertTrue(yt.should_upload(at_five, 0))


if __name__ == "__main__":
    unittest.main()
