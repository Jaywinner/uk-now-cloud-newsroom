import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.run import build_vertical, fallback_script, normalise_script


class VerticalScriptTests(unittest.TestCase):
    def setUp(self):
        self.stories = [
            {
                "url": "https://example.com/top",
                "title": "Top story",
                "source": "BBC News",
                "summary": "A short summary.",
                "image": "",
            }
        ]
        self.script = {
            "title": "Long bulletin title",
            "intro": "This is the long landscape intro that should not be used in a Short.",
            "stories": [
                {
                    "headline": "Top story",
                    "narration": "A long landscape narration.",
                    "source_url": "https://example.com/top",
                    "category": "Politics",
                    "points": ["A landscape point"],
                    "why_it_matters": "Landscape context.",
                }
            ],
            "outro": "This is the long landscape outro.",
            "short_title": "Three UK stories to know",
            "short_intro": "Three stories in under a minute. First: Top story.",
            "short_outro": "Follow UK NOW for tomorrow's briefing.",
            "short_clips": [
                {
                    "headline": "Top story",
                    "narration": "A short, punchy narration.",
                    "source_url": "https://example.com/top",
                    "category": "Politics",
                    "points": ["The detail that matters"],
                    "why_it_matters": "This is why it matters.",
                }
            ],
        }

    def test_short_fields_are_preserved(self):
        script = normalise_script(self.script, self.stories)
        self.assertEqual(script["short_title"], "Three UK stories to know")
        self.assertEqual(script["short_intro"], "Three stories in under a minute. First: Top story.")
        self.assertEqual(script["short_outro"], "Follow UK NOW for tomorrow's briefing.")
        self.assertEqual(script["short_clips"][0]["points"], ["The detail that matters"])
        self.assertEqual(
            script["short_clips"][0]["why_it_matters"], "This is why it matters."
        )

    def test_vertical_uses_short_intro_not_landscape_intro(self):
        script = normalise_script(self.script, self.stories)
        vertical = build_vertical(script)
        self.assertEqual(vertical["intro"], self.script["short_intro"])
        self.assertEqual(vertical["outro"], self.script["short_outro"])
        self.assertEqual(vertical["short_title"], self.script["short_title"])
        self.assertNotEqual(vertical["intro"], self.script["intro"])

    def test_vertical_falls_back_to_top_headline(self):
        script = {
            **self.script,
            "short_title": "",
            "short_intro": "",
            "short_outro": "",
        }
        normalised = normalise_script(script, self.stories)
        vertical = build_vertical(normalised)
        self.assertEqual(vertical["short_title"], "Top story")
        self.assertIn("One story in under a minute", vertical["intro"])
        self.assertIn("Follow UK NOW", vertical["outro"])

    def test_fallback_script_has_short_fields(self):
        fallback = fallback_script(self.stories)
        self.assertTrue(fallback["short_title"])
        self.assertIn("One story in under a minute", fallback["short_intro"])
        self.assertIn("Top story", fallback["short_intro"])
        self.assertIn("UK NOW briefing", fallback["outro"])
        self.assertIn("tomorrow", fallback["short_outro"])
        self.assertEqual(len(fallback["short_clips"]), 1)

    def test_fallback_narration_uses_summary(self):
        fallback = fallback_script(self.stories)
        narration = fallback["short_clips"][0]["narration"]
        self.assertIn("A short summary", narration)
        self.assertNotEqual(narration, "BBC News reports: Top story.")

    def test_missing_short_clips_are_compacted(self):
        script = {
            **self.script,
            "short_clips": [],
        }
        normalised = normalise_script(script, self.stories)
        clip = normalised["short_clips"][0]
        self.assertIn("A short summary", clip["narration"])
        self.assertLessEqual(len(clip["narration"].split()), 55)

    def test_specific_research_fallback_uses_one_story(self):
        fallback = fallback_script(self.stories, research=True, specific=True)
        self.assertEqual(len(fallback["stories"]), 1)

    def test_single_research_story_uses_singular_intro(self):
        fallback = fallback_script(self.stories, research=True)
        self.assertIn("One research story in under a minute", fallback["short_intro"])
        self.assertIn("Research briefing", fallback["title"])


if __name__ == "__main__":
    unittest.main()
