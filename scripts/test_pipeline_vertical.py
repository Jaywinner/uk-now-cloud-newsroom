import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pipeline.run import (
    VERTICAL_TEMPLATE,
    annotate_trend_matches,
    build_vertical,
    category_for,
    collect_x_trend_stories,
    dedupe_stories,
    editorial_mix,
    fallback_script,
    filter_covered_stories,
    is_foreign_story,
    normalise_script,
    page_image,
    rank_stories,
    story_engagement_score,
    subscriber_outro,
)


class XTrendStoryTests(unittest.TestCase):
    def test_x_trend_searches_news_and_keeps_a_uk_story(self):
        candidate = {
            "title": "NHS waiting lists fall in England",
            "source": "BBC News",
            "url": "https://example.test/nhs-waiting-lists",
            "summary": "Waiting lists fell in England.",
            "published_at": "2026-12-23T12:00:00+00:00",
        }
        with mock.patch(
            "pipeline.run.collect_query", return_value=[candidate]
        ) as query:
            rows = collect_x_trend_stories(
                [{"term": "NHS", "kind": "x_trend", "news": []}]
            )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["trend_terms"], ["NHS"])
        self.assertEqual(rows[0]["trend_score"], 10)
        query.assert_called_once()

    def test_x_trend_must_match_the_story_text(self):
        candidate = {
            "title": "Christmas Day one of the mildest on record",
            "source": "Manchester Evening News",
            "url": "https://example.test/weather",
            "summary": "The Met Office said it was mild.",
            "published_at": "2026-12-23T12:00:00+00:00",
        }
        with mock.patch("pipeline.run.collect_query", return_value=[candidate]):
            rows = collect_x_trend_stories(
                [{"term": "Yorkshire", "kind": "x_trend", "news": []}]
            )
        self.assertEqual(rows, [])

    def test_multiple_x_trends_do_not_collide_on_the_query_result(self):
        with mock.patch("pipeline.run.collect_query", return_value=[]) as query:
            rows = collect_x_trend_stories(
                [
                    {"term": "NHS", "kind": "x_trend", "news": []},
                    {"term": "Yorkshire", "kind": "x_trend", "news": []},
                ]
            )
        self.assertEqual(rows, [])
        self.assertEqual(query.call_count, 2)

    def test_unrelated_x_trend_does_not_add_a_story(self):
        with mock.patch("pipeline.run.collect_query", return_value=[]) as query:
            rows = collect_x_trend_stories(
                [{"term": "NFL", "kind": "x_trend", "news": []}]
            )
        self.assertEqual(rows, [])
        query.assert_not_called()


class SubscriberCopyTests(unittest.TestCase):
    def test_landscape_outro_always_contains_one_subscribe_ask(self):
        outro = subscriber_outro("That is your UK NOW briefing.")
        self.assertIn("Subscribe to UK NOW for the daily UK briefing.", outro)
        self.assertEqual(outro.count("Subscribe"), 1)

    def test_existing_subscribe_outro_is_not_duplicated(self):
        original = "That is your briefing. Subscribe to UK NOW for the daily UK briefing."
        self.assertEqual(subscriber_outro(original), original)


class VerticalTemplateLockTests(unittest.TestCase):
    def setUp(self):
        self.stories = [
            {
                "url": "https://example.com/top",
                "title": "Top story",
                "source": "BBC News",
                "summary": "A short summary for the card.",
                "image": "",
            }
        ]

    def test_every_generated_vertical_uses_the_locked_template(self):
        vertical = build_vertical(fallback_script(self.stories))
        self.assertEqual(vertical["template"], VERTICAL_TEMPLATE)
        self.assertEqual(len(vertical["stories"]), 1)
        self.assertIn("daily", vertical["outro"].lower())
        for clip in vertical["stories"]:
            self.assertTrue(clip["headline"])
            self.assertTrue(clip["narration"])
            self.assertTrue(clip["source_name"])
            self.assertTrue(clip["category"])
            self.assertTrue(clip["points"][0])
            self.assertTrue(clip["why_it_matters"])

    def test_missing_card_fields_are_filled_not_left_blank(self):
        vertical = build_vertical(
            {
                **fallback_script(self.stories),
                "short_clips": [
                    {
                        "headline": "Top story",
                        "narration": "Top story narration.",
                        "points": [],
                        "why_it_matters": "",
                    }
                ],
                "short_outro": "",
            }
        )
        clip = vertical["stories"][0]
        self.assertTrue(clip["points"][0])
        self.assertTrue(clip["why_it_matters"])
        self.assertEqual(clip["source_name"], "Source")
        self.assertIn("daily", vertical["outro"].lower())

    def test_remotion_vertical_components_are_wired_to_the_locked_layout(self):
        source = (ROOT / "remotion/src/short-v2.jsx").read_text()
        intro = source[
            source.index("export function PaperVerticalIntro") :
            source.index("export function PaperVerticalStory")
        ]
        story = source[
            source.index("export function PaperVerticalStory") :
            source.index("export function PaperVerticalOutro")
        ]
        outro = source[source.index("export function PaperVerticalOutro") :]
        self.assertIn("THE 60-SECOND BRIEFING", intro)
        self.assertIn("short_headline", intro)
        self.assertIn("left: 97", intro)
        self.assertIn("right: 97", intro)
        self.assertNotIn("IN THIS BRIEFING", intro)
        self.assertNotIn("PaperBottomBand", intro)
        self.assertNotIn("VerticalRail", intro)
        self.assertIn("REPORT ", story)
        self.assertIn("left: 97", story)
        self.assertIn("right: 97", story)
        self.assertIn("SOURCE ·", story)
        self.assertIn("image_url", story)
        self.assertIn("accentFor(story)", story)
        self.assertNotIn("UP NEXT", story)
        self.assertNotIn("PaperBottomBand", story)
        self.assertNotIn("VerticalRail", story)
        self.assertIn("Your turn.", outro)
        self.assertIn("FOLLOW UK NOW", outro)
        self.assertIn("FOR DAILY UK BRIEFINGS", outro)
        self.assertNotIn("PaperBottomBand", outro)
        self.assertNotIn("VerticalRail", outro)

    def test_vertical_render_uses_1440p_for_youtube(self):
        source = (ROOT / ".github/workflows/daily.yml").read_text()
        package = (ROOT / "remotion/package.json").read_text()
        self.assertIn("--scale=1.5", source)
        self.assertIn("--video-bitrate=24M", source)
        self.assertIn("--scale=1.5", package)
        self.assertIn("--video-bitrate=24M", package)
        self.assertIn('"uk-now-vertical.mp4": (1620, 2880)', source)
        self.assertIn('size != "1080x1920"', source)


class PageImageTests(unittest.TestCase):
    def test_page_image_reads_open_graph_image(self):
        response = mock.Mock(status_code=200)
        response.text = (
            '<meta property="og:image" '
            'content="https://example.com/photo.jpg">'
        )
        with mock.patch("pipeline.run.requests.get", return_value=response):
            self.assertEqual(
                page_image("https://example.com/story"),
                "https://example.com/photo.jpg",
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
            "short_outro": "Follow UK NOW for the daily UK briefings.",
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
        self.assertEqual(script["short_outro"], "Follow UK NOW for the daily UK briefings.")
        self.assertEqual(script["short_clips"][0]["points"], ["The detail that matters"])
        self.assertEqual(
            script["short_clips"][0]["why_it_matters"], "This is why it matters."
        )

    def test_unsupplied_story_is_dropped_and_copy_is_rebuilt(self):
        script = {
            "title": "UK NOW Daily News",
            "hook": "Werwulf review: a cursed beast is hard to love.",
            "intro": "Werwulf review: a cursed beast is hard to love. The latest headlines.",
            "stories": [
                {
                    "headline": "Top story",
                    "narration": "Top narration.",
                    "source_url": "https://example.com/top",
                },
                {
                    "headline": "Werwulf review: a cursed beast is hard to love",
                    "narration": "An unsupplied review.",
                    "source_url": "https://example.com/werwulf",
                },
            ],
            "short_title": "Werwulf review: a cursed beast is hard to love",
            "short_hook": "Werwulf review: a cursed beast is hard to love.",
            "short_intro": "Werwulf review: a cursed beast is hard to love. One story.",
            "short_clips": [
                {
                    "headline": "Werwulf review: a cursed beast is hard to love",
                    "narration": "An unsupplied review.",
                    "source_url": "https://example.com/werwulf",
                }
            ],
        }
        normalised = normalise_script(script, self.stories)
        self.assertEqual([row["headline"] for row in normalised["stories"]], ["Top story"])
        self.assertEqual(normalised["stories"][0]["source_url"], "https://example.com/top")
        self.assertEqual(normalised["hook"], "Top story.")
        self.assertNotIn("Werwulf", normalised["intro"])
        self.assertEqual(normalised["short_title"], "Top story")
        self.assertEqual(normalised["short_clips"][0]["headline"], "Top story")

    def test_long_bulletin_is_filled_from_supplied_stories(self):
        stories = [
            {
                "url": f"https://example.com/{index}",
                "title": f"Supplied story {index}",
                "source": "BBC News",
                "summary": f"Summary {index}.",
                "engagement_score": 20 - index,
            }
            for index in range(8)
        ]
        script = {
            "title": "UK NOW Daily News",
            "stories": [
                {
                    "headline": "Supplied story 0",
                    "narration": "Narration.",
                    "source_url": "https://example.com/0",
                }
            ],
            "short_clips": [],
        }
        normalised = normalise_script(script, stories)
        self.assertEqual(len(normalised["stories"]), 8)
        self.assertEqual(
            {row["source_url"] for row in normalised["stories"]},
            {story["url"] for story in stories},
        )

    def test_vertical_uses_short_intro_not_landscape_intro(self):
        script = normalise_script(self.script, self.stories)
        vertical = build_vertical(script)
        self.assertEqual(vertical["outro"], self.script["short_outro"])
        self.assertEqual(vertical["short_title"], self.script["short_title"])
        self.assertNotEqual(vertical["intro"], self.script["intro"])
        self.assertNotIn("First: Top story", vertical["intro"])
        self.assertIn("Three stories in under a minute", vertical["intro"])
        self.assertEqual(vertical["thumbnail_badge"], "Politics")
        self.assertEqual(vertical["comment_question"], "Which story matters most to you? Tell us below.")

    def test_short_hook_opens_the_intro_without_reading_the_headline_again(self):
        script = {
            **self.script,
            "short_hook": "Britain just picked a fight over the UN's top job.",
            "short_intro": (
                "Three stories in under a minute. "
                "First: Three UK stories to know. Top story."
            ),
        }
        vertical = build_vertical(normalise_script(script, self.stories))
        self.assertTrue(vertical["intro"].startswith(script["short_hook"]))
        self.assertNotIn("First:", vertical["intro"])
        self.assertEqual(vertical["intro_context"], "Three stories in under a minute.")

    def test_short_hook_drops_standalone_reaction_words(self):
        script = {
            **self.script,
            "short_hook": "Britain just picked a fight over the UN's top job. Awkward.",
        }
        vertical = build_vertical(normalise_script(script, self.stories))
        self.assertEqual(
            vertical["short_hook"],
            "Britain just picked a fight over the UN's top job.",
        )
        self.assertNotIn("Awkward", vertical["intro"])

    def test_short_intro_screen_headline_comes_from_the_first_clip(self):
        script = normalise_script(self.script, self.stories)
        vertical = build_vertical(script)
        self.assertEqual(vertical["short_headline"], vertical["stories"][0]["headline"])

    def test_short_hook_does_not_repeat_itself_in_the_context(self):
        script = {
            **self.script,
            "short_hook": "Britain just picked a fight over the UN's top job.",
            "short_intro": (
                "Britain just picked a fight over the UN's top job. "
                "The vote is now a five-power row."
            ),
        }
        vertical = build_vertical(normalise_script(script, self.stories))
        self.assertEqual(
            vertical["intro"],
            "Britain just picked a fight over the UN's top job. "
            "The vote is now a five-power row.",
        )

    def test_repeated_short_intro_sentences_are_compacted(self):
        script = {
            **self.script,
            "short_intro": (
                "Two people died on the M5. "
                "Two people died in a major crash on the M5 today."
            ),
        }
        vertical = build_vertical(normalise_script(script, self.stories))
        self.assertNotIn("Two people died on the M5.", vertical["intro"])
        self.assertIn("Two people died in a major crash on the M5 today.", vertical["intro"])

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
        self.assertIn("daily", fallback["short_outro"])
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
            "comment_question": "What matters most in this story?",
            "trend_terms": ["arsenal", "premier league"],
        }
        normalised = normalise_script(script, self.stories)
        vertical = build_vertical(normalised)
        self.assertEqual(vertical["youtube_title"], "Arsenal's title statement")
        self.assertEqual(vertical["thumbnail_text"], "TITLE RACE")
        self.assertEqual(vertical["thumbnail_badge"], "SPORT")
        self.assertEqual(vertical["comment_question"], "What matters most in this story?")
        self.assertEqual(vertical["trend_terms"], ["arsenal", "premier league"])

    def test_unrelated_comment_question_falls_back(self):
        script = {
            **self.script,
            "comment_question": "Should the Premier League impose a points deduction?",
        }
        vertical = build_vertical(normalise_script(script, self.stories))
        self.assertEqual(vertical["comment_question"], "Which UK story should we cover next?")

    def test_covered_story_url_is_skipped(self):
        stories = [
            {"url": "https://example.com/old", "title": "Old story"},
            {"url": "https://example.com/new", "title": "New story"},
        ]
        fresh, skipped = filter_covered_stories(
            stories, [{"url": "https://example.com/old?utm=1", "headline": "Old story"}]
        )
        self.assertEqual([story["title"] for story in fresh], ["New story"])
        self.assertEqual(skipped, ["Old story"])

    def test_covered_story_similar_headline_is_skipped(self):
        stories = [
            {"url": "https://example.com/a", "title": "Arsenal edge thriller to leave Man Utd bottom"},
            {"url": "https://example.com/b", "title": "NHS waiting lists hit record high"},
        ]
        fresh, skipped = filter_covered_stories(
            stories,
            [{"headline": "Arsenal edge five-goal contest to leave Man Utd bottom"}],
        )
        self.assertEqual([story["title"] for story in fresh], ["NHS waiting lists hit record high"])
        self.assertEqual(len(skipped), 1)

    def test_dedupe_removes_same_story_from_two_feeds(self):
        stories = [
            {"url": "https://example.com/a", "title": "Arsenal edge thriller to leave Man Utd bottom"},
            {"url": "https://example.com/b", "title": "Arsenal edge five-goal contest to leave Man Utd bottom"},
            {"url": "https://example.com/c", "title": "NHS waiting lists hit record high"},
        ]
        unique = dedupe_stories(stories)
        self.assertEqual(len(unique), 2)
        self.assertEqual(unique[1]["url"], "https://example.com/c")

    def test_short_clips_use_highest_engagement_story(self):
        stories = [
            {
                "url": "https://example.com/low",
                "title": "Low story",
                "source": "BBC News",
                "summary": "Low summary.",
                "engagement_score": 1,
            },
            {
                "url": "https://example.com/high",
                "title": "High story",
                "source": "BBC News",
                "summary": "High summary.",
                "engagement_score": 20,
            },
            {
                "url": "https://example.com/mid",
                "title": "Middle story",
                "source": "BBC News",
                "summary": "Middle summary.",
                "engagement_score": 10,
            },
        ]
        script = {
            "title": "Long title",
            "stories": [
                {"headline": "Low story", "narration": "Low narration.", "source_url": "https://example.com/low"},
                {"headline": "High story", "narration": "High narration.", "source_url": "https://example.com/high"},
                {"headline": "Middle story", "narration": "Middle narration.", "source_url": "https://example.com/mid"},
            ],
            "short_clips": [
                {"headline": "Low story", "narration": "Low short narration.", "source_url": "https://example.com/low"},
                {"headline": "High story", "narration": "High short narration.", "source_url": "https://example.com/high"},
                {"headline": "Middle story", "narration": "Middle short narration.", "source_url": "https://example.com/mid"},
            ],
        }
        normalised = normalise_script(script, stories)
        self.assertEqual(normalised["short_clips"][0]["headline"], "High story")
        self.assertEqual(normalised["short_title"], "High story")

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

    def test_foreign_entertainment_is_rejected_by_source_and_host(self):
        self.assertTrue(
            is_foreign_story(
                {
                    "source": "The Hollywood Reporter",
                    "url": "https://www.hollywoodreporter.com/movies/example",
                }
            )
        )
        self.assertTrue(
            is_foreign_story(
                {"source": "", "url": "https://variety.com/2026/film/example"}
            )
        )
        self.assertTrue(
            is_foreign_story(
                {
                    "source": "The Times",
                    "url": "https://www.thetimes.com/world/asia/example",
                }
            )
        )
        self.assertFalse(
            is_foreign_story(
                {"source": "BBC News", "url": "https://www.bbc.co.uk/news/example"}
            )
        )

    def test_foreign_sport_is_demoted_below_uk_stories(self):
        from datetime import datetime, timezone

        published = datetime.now(timezone.utc).isoformat()
        foreign = {
            "url": "https://cwibc.co.id/nepal-kuwait",
            "title": "Nepal face Kuwait in Cricket World Cup qualifier",
            "source": "cwibc.co.id",
            "summary": "Cricket World Cup qualifier report.",
            "category": "Sport",
            "published_at": published,
        }
        arsenal = {
            "url": "https://www.bbc.co.uk/sport/football/arsenal",
            "title": "Arsenal beat Man Utd to leave rivals bottom at Christmas",
            "source": "BBC Sport",
            "summary": "Arsenal won the Premier League match.",
            "category": "Sport",
            "published_at": published,
        }
        health = {
            "url": "https://www.bbc.co.uk/news/health",
            "title": "Folic acid fortification added to UK flour",
            "source": "BBC News",
            "summary": "The UK government confirmed the change.",
            "category": "Health",
            "published_at": published,
        }
        self.assertGreater(story_engagement_score(arsenal), story_engagement_score(foreign))
        self.assertGreater(story_engagement_score(health), story_engagement_score(foreign))
        ranked = rank_stories([foreign, health, arsenal])
        self.assertNotEqual(ranked[0]["url"], foreign["url"])
        self.assertEqual(ranked[-1]["url"], foreign["url"])

    def test_short_clips_keep_one_sport_and_use_a_uk_news_mix(self):
        stories = [
            {"url": "https://example.com/arsenal", "title": "Arsenal beat Man Utd", "source": "BBC Sport", "category": "Sport", "engagement_score": 20},
            {"url": "https://example.com/brighton", "title": "Brighton dismantle Ipswich", "source": "BBC Sport", "category": "Sport", "engagement_score": 18},
            {"url": "https://example.com/nhs", "title": "NHS waiting lists hit record high", "source": "BBC News", "category": "Health", "engagement_score": 10},
        ]
        script = {
            "title": "Long title",
            "stories": [
                {"headline": "Arsenal beat Man Utd", "narration": "Arsenal narration.", "source_url": "https://example.com/arsenal"},
                {"headline": "Brighton dismantle Ipswich", "narration": "Brighton narration.", "source_url": "https://example.com/brighton"},
                {"headline": "NHS waiting lists hit record high", "narration": "NHS narration.", "source_url": "https://example.com/nhs"},
            ],
            "short_clips": [
                {"headline": "Arsenal beat Man Utd", "narration": "Arsenal short.", "source_url": "https://example.com/arsenal"},
                {"headline": "Brighton dismantle Ipswich", "narration": "Brighton short.", "source_url": "https://example.com/brighton"},
                {"headline": "NHS waiting lists hit record high", "narration": "NHS short.", "source_url": "https://example.com/nhs"},
            ],
        }
        normalised = normalise_script(script, stories)
        headlines = [row["headline"] for row in normalised["short_clips"]]
        self.assertIn("Arsenal beat Man Utd", headlines)
        self.assertIn("NHS waiting lists hit record high", headlines)
        self.assertNotIn("Brighton dismantle Ipswich", headlines)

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
