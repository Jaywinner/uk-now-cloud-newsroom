import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.update_newsroom import available_formats, edition_title, published_story_rows


class EditionTitleTests(unittest.TestCase):
    def test_vertical_uses_short_title(self):
        title = edition_title(
            "Long bulletin title",
            "vertical",
            "2026-12-10T09:37:47+00:00",
            short_title="Short, specific title",
        )
        self.assertIn("Short, specific title", title)
        self.assertNotIn("Long bulletin title", title)
        self.assertIn("Short", title)

    def test_landscape_keeps_bulletin_title(self):
        title = edition_title(
            "Long bulletin title",
            "landscape",
            "2026-12-10T09:37:47+00:00",
            short_title="Short, specific title",
        )
        self.assertIn("Long bulletin title", title)
        self.assertNotIn("Short, specific title", title)


class PublishedStoryRowsTests(unittest.TestCase):
    def test_short_only_marks_only_short_clips_as_covered(self):
        script = {
            "stories": [{"headline": "Landscape only"}],
            "short_clips": [{"headline": "Short one"}, {"headline": "Short two"}],
        }
        rows = published_story_rows(script, [("vertical", "uk-now-vertical.mp4")])
        self.assertEqual([row["headline"] for row in rows], ["Short one", "Short two"])

    def test_both_formats_mark_stories_and_clips(self):
        script = {
            "stories": [{"headline": "Landscape story"}],
            "short_clips": [{"headline": "Short story"}],
        }
        rows = published_story_rows(
            script,
            [("landscape", "uk-now-landscape.mp4"), ("vertical", "uk-now-vertical.mp4")],
        )
        self.assertEqual(
            [row["headline"] for row in rows], ["Landscape story", "Short story"]
        )


class AvailableFormatsTests(unittest.TestCase):
    def test_only_rendered_formats_are_returned(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            out = root / "remotion" / "out"
            out.mkdir(parents=True)
            (out / "uk-now-vertical.mp4").write_bytes(b"short")
            self.assertEqual(available_formats(root), [("vertical", "uk-now-vertical.mp4")])


if __name__ == "__main__":
    unittest.main()
