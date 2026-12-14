import unittest
from datetime import datetime, timezone

import youtube_growth as growth


class MonetisationTests(unittest.TestCase):
    def test_best_path_is_shorts_when_shorts_views_are_ahead(self):
        progress = growth.monetisation_progress(600, 500, 7_000_000)
        self.assertEqual(progress["best_path"], "shorts_views")
        self.assertGreater(progress["paths"]["shorts_views"]["progress"], 0.5)
        self.assertFalse(progress["eligible"])

    def test_eligible_needs_subscribers_and_one_view_threshold(self):
        progress = growth.monetisation_progress(1200, 4200, 0)
        self.assertTrue(progress["eligible"])
        self.assertEqual(progress["best_path"], "watch_hours")

    def test_gaps_are_reported(self):
        progress = growth.monetisation_progress(250, 1000, 1_000_000)
        self.assertEqual(progress["paths"]["watch_hours"]["gap"]["subscribers"], 750)
        self.assertEqual(progress["paths"]["watch_hours"]["gap"]["watch_hours"], 3000.0)
        self.assertEqual(
            progress["paths"]["shorts_views"]["gap"]["shorts_views"], 9_000_000
        )


class VideoTests(unittest.TestCase):
    def test_parse_duration_and_format(self):
        self.assertEqual(growth.parse_duration("PT45S"), 45)
        self.assertEqual(growth.parse_duration("PT1M2S"), 62)
        self.assertEqual(growth.parse_duration("PT1H2M3S"), 3723)
        self.assertEqual(growth.classify_format(45), "short")
        self.assertEqual(growth.classify_format(400), "landscape")

    def test_engagement_and_score_reward_comments(self):
        quiet = {
            "title": "Arsenal win",
            "views": 10000,
            "likes": 100,
            "comments": 5,
            "duration_seconds": 45,
            "format": "short",
            "topic": "Sport",
        }
        chatty = {**quiet, "comments": 500}
        self.assertGreater(
            growth.engagement_rate(chatty["views"], chatty["likes"], chatty["comments"]),
            growth.engagement_rate(quiet["views"], quiet["likes"], quiet["comments"]),
        )
        self.assertGreater(growth.video_score(chatty), growth.video_score(quiet))

    def test_topic_inference_and_top_topics(self):
        videos = [
            {"title": "Arsenal beat Chelsea in title race", "views": 1000},
            {"title": "Man Utd relegation pressure grows", "views": 800},
            {"title": "NHS waiting lists rise", "views": 200},
        ]
        self.assertEqual(growth.infer_topic(videos[0]["title"]), "Sport")
        topics = growth.top_topics(videos)
        self.assertEqual(topics[0]["topic"], "Sport")
        self.assertEqual(topics[0]["views"], 1800)


class BriefTests(unittest.TestCase):
    def test_growth_brief_has_editorial_fields_and_sport_priority(self):
        channel = {"subscribers": 500, "views": 10000, "videos": 20}
        videos = [
            {
                "title": "Arsenal win the title race",
                "views": 5000,
                "likes": 250,
                "comments": 100,
                "duration_seconds": 45,
                "format": "short",
                "topic": "Sport",
            }
        ]
        analytics = {"available": True, "watch_hours_12m": 900, "shorts_views_90d": 200000}
        brief = growth.build_growth_brief(
            channel, videos, analytics, now=datetime(2026, 12, 14, tzinfo=timezone.utc)
        )
        self.assertEqual(brief["status"], "ok")
        self.assertIn("Sport", brief["editorial_brief"]["priority_topics"])
        self.assertTrue(brief["editorial_brief"]["hook_formula"])
        self.assertTrue(brief["editorial_brief"]["thumbnail_formula"])
        self.assertTrue(brief["editorial_brief"]["comment_question"])
        self.assertTrue(brief["recommendations"])
        self.assertEqual(brief["performance"]["videos_checked"], 1)

    def test_growth_brief_owns_public_upload_and_discovery_policy(self):
        brief = growth.build_growth_brief(
            {"subscribers": 500, "views": 10000, "videos": 20},
            [
                {
                    "title": "Arsenal win the Premier League title race",
                    "views": 5000,
                    "likes": 250,
                    "comments": 100,
                    "duration_seconds": 45,
                    "format": "short",
                    "topic": "Sport",
                }
            ],
            {"available": True, "watch_hours_12m": 900, "shorts_views_90d": 200000},
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        policy = brief["upload_policy"]
        self.assertEqual(policy["privacy_status"], "public")
        self.assertTrue(policy["notify_subscribers"])
        self.assertEqual(policy["location"], "United Kingdom")
        self.assertEqual(policy["default_language"], "en-GB")
        self.assertTrue(any("sport" in term.lower() for term in brief["discovery"]["search_terms"]))
        self.assertTrue(brief["discovery"]["description_line"])
        self.assertTrue(brief["promotion"]["channel_cta"])
        self.assertTrue(brief["promotion"]["pinned_comment"])
        self.assertIn("search_terms", brief["editorial_brief"])

    def test_missing_analytics_recommends_reauthorisation(self):
        brief = growth.build_growth_brief(
            {"subscribers": 0, "views": 0, "videos": 0},
            [],
            {"available": False, "error": "insufficient scope"},
            status="no_credentials",
        )
        self.assertEqual(brief["status"], "no_credentials")
        self.assertTrue(
            any("yt-analytics.readonly" in item for item in brief["recommendations"])
        )
        self.assertIn("Sport", brief["editorial_brief"]["priority_topics"])


if __name__ == "__main__":
    unittest.main()
