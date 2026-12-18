import pathlib
import sys
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.run import (
    annotate_trend_matches,
    build_vertical,
    category_for,
    editorial_mix,
    fallback_script,
    normalise_script,
    rank_stories,
    story_engagement_score,
)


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
        self.assertEqual(vertical["thumbnail_badge"], "Politics")
        self.assertEqual(vertical["comment_question"], "Which story matters most to you? Tell us below.")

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

    def test_fallback_specific_keeps_requested_story(self):
        stories = [
            self.stories[0],
            {
                "url": "https://example.com/sport",
                "title": "Sport story",
                "source": "BBC Sport",
                "summary": "A sport summary.",
                "category": "Sport",
            },
        ]
        fallback = fallback_script(stories, specific=True)
        self.assertEqual(fallback["stories"][0]["headline"], "Top story")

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

    def test_short_specific_fields_are_preserved(self):
        script = {
            **self.script,
            "short_youtube_title": "Arsenal's title statement",
            "short_thumbnail_text": "TITLE RACE",
            "thumbnail_badge": "SPORT",
            "comment_question": "Who wins the title from here?",
            "trend_terms": ["arsenal", "premier league"],
        }
        normalised = normalise_script(script, self.stories)
        vertical = build_vertical(normalised)
        self.assertEqual(vertical["youtube_title"], "Arsenal's title statement")
        self.assertEqual(vertical["thumbnail_text"], "TITLE RACE")
        self.assertEqual(vertical["thumbnail_badge"], "SPORT")
        self.assertEqual(vertical["comment_question"], "Who wins the title from here?")
        self.assertEqual(vertical["trend_terms"], ["arsenal", "premier league"])

    def test_sport_source_and_score_outrank_generic_news(self):
        sport = {
            "url": "https://example.com/sport",
            "title": "Arsenal win title race thriller",
            "source": "BBC Sport",
            "summary": "Arsenal beat Chelsea in a dramatic title race.",
            "published_at": "2026-12-14T05:00:00Z",
        }
        politics = {
            "url": "https://example.com/politics",
            "title": "Council publishes new parking plan",
            "source": "BBC News",
            "summary": "A local council has published a parking plan.",
            "published_at": "2026-12-14T05:00:00Z",
        }
        self.assertEqual(category_for(sport), "Sport")
        self.assertGreater(
            story_engagement_score(sport, trend_terms=["arsenal"]),
            story_engagement_score(politics),
        )
        ranked = rank_stories([politics, sport], trend_terms=["arsenal"])
        self.assertEqual(ranked[0]["url"], sport["url"])

    def test_trend_match_boosts_a_story_and_adds_terms(self):
        story = {
            "id": "story-1",
            "url": "https://example.com/licence",
            "title": "TV licence fee cut for millions explained",
            "source": "BBC News",
            "summary": "The government confirmed the licence fee change.",
            "published_at": "2026-12-14T05:00:00Z",
        }
        trends = [
            {
                "term": "tv licence fee",
                "news": [
                    {
                        "title": "TV licence fee cut for millions explained",
                        "url": "https://example.com/licence",
                        "source": "BBC News",
                    }
                ],
            }
        ]
        plain = story_engagement_score(dict(story))
        annotate_trend_matches([story], trends)
        self.assertIn("tv licence fee", story["trend_terms"])
        self.assertGreater(story_engagement_score(story), plain)

    def test_editorial_mix_keeps_sport_in_a_broad_mix(self):
        stories = [
            {"url": f"https://example.com/news-{index}", "title": f"News {index}", "source": "BBC News", "summary": "", "category": "UK News"}
            for index in range(10)
        ] + [
            {"url": "https://example.com/sport", "title": "Arsenal win", "source": "BBC Sport", "summary": "", "category": "Sport"}
        ]
        selected = editorial_mix(stories, 12)
        self.assertEqual(len(selected), 11)
        self.assertIn("https://example.com/sport", {story["url"] for story in selected})

    def test_editorial_mix_caps_sport_stories(self):
        sports = [
            {"url": f"https://example.com/sport-{index}", "title": title, "source": "BBC Sport", "summary": "", "category": "Sport"}
            for index, title in enumerate(
                ["Arsenal win", "Chelsea win", "Liverpool win", "Man City win", "Tottenham win"]
            )
        ]
        news = [
            {"url": f"https://example.com/news-{index}", "title": f"News {index}", "source": "BBC News", "summary": "", "category": "UK News"}
            for index in range(10)
        ]
        selected = editorial_mix(sports + news, 8)
        self.assertEqual(len(selected), 8)
        self.assertLessEqual(
            sum(1 for story in selected if story["category"] == "Sport"), 2
        )

    def test_general_news_outranks_sport_without_trend(self):
        sport = {
            "url": "https://example.com/sport",
            "title": "Arsenal win title race thriller",
            "source": "BBC Sport",
            "summary": "Arsenal beat Chelsea in a dramatic title race.",
            "published_at": "2026-12-14T05:00:00Z",
        }
        health = {
            "url": "https://example.com/nhs",
            "title": "NHS waiting lists hit record high",
            "source": "BBC News",
            "summary": "Hospitals warn the backlog is still growing.",
            "published_at": "2026-12-14T05:00:00Z",
        }
        self.assertGreater(
            story_engagement_score(health), story_engagement_score(sport)
        )


if __name__ == "__main__":
    unittest.main()
