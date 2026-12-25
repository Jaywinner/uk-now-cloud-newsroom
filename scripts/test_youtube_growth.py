import unittest
from datetime import datetime, timezone
from unittest import mock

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

    def test_fetch_video_analytics_queries_first_seven_days(self):
        analytics = object()
        videos = [{"id": "v1", "published_at": "2026-12-10T12:00:00Z"}]
        with mock.patch.object(
            growth,
            "analytics_rows",
            return_value=[
                {
                    "views": 123,
                    "estimatedMinutesWatched": 45,
                    "averageViewDuration": 22,
                    "averageViewPercentage": 48,
                    "subscribersGained": 3,
                    "subscribersLost": 1,
                    "likes": 10,
                    "comments": 2,
                    "shares": 1,
                }
            ],
        ) as rows:
            result = growth.fetch_video_analytics(
                analytics, videos, now=datetime(2026, 12, 14, tzinfo=timezone.utc)
            )
        self.assertEqual(result["v1"]["views"], 123)
        self.assertEqual(result["v1"]["averageViewPercentage"], 48.0)
        kwargs = rows.call_args.kwargs
        self.assertEqual(kwargs["filters"], "video==v1")
        self.assertEqual(kwargs["startDate"], "2026-12-10")
        self.assertEqual(kwargs["endDate"], "2026-12-14")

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

    def test_subscriber_conversion_is_reported_per_thousand_views(self):
        metrics = growth.video_metrics(
            {
                "views": 10_000,
                "analytics_7d": {
                    "views": 2_000,
                    "subscribersGained": 10,
                    "subscribersLost": 2,
                },
            }
        )
        self.assertEqual(metrics["subscribers_gained"], 10)
        self.assertEqual(metrics["subscriber_conversion_per_1k"], 5.0)

    def test_diagnosis_explains_strong_and_weak_videos(self):
        baseline = {"views": 100, "retention": 40, "engagement": 0.02}
        strong = {
            "title": "Strong",
            "views": 500,
            "likes": 25,
            "comments": 5,
            "format": "short",
            "duration_seconds": 45,
            "analytics_28d": {
                "views": 500,
                "averageViewPercentage": 60,
                "averageViewDuration": 30,
                "estimatedMinutesWatched": 250,
            },
        }
        weak = {
            "title": "Weak",
            "views": 20,
            "likes": 0,
            "comments": 0,
            "format": "landscape",
            "duration_seconds": 600,
            "analytics_28d": {
                "views": 20,
                "averageViewPercentage": 20,
                "averageViewDuration": 30,
                "estimatedMinutesWatched": 10,
            },
        }
        self.assertIn("retention held", growth.video_diagnosis(strong, baseline)["why"][0])
        self.assertIn("retention fell", growth.video_diagnosis(weak, baseline)["why"][0])
        self.assertTrue(growth.video_diagnosis(weak, baseline)["try"])

    def test_test_upload_is_excluded_from_the_brief(self):
        videos = [
            {"title": "UK NOW upload check", "views": 0, "duration_seconds": 3},
            {
                "title": "NHS waiting lists rise",
                "views": 100,
                "likes": 2,
                "comments": 1,
                "duration_seconds": 400,
                "format": "landscape",
            },
        ]
        brief = growth.build_growth_brief(
            {"subscribers": 1, "views": 100, "videos": 2},
            videos,
            {"available": True, "watch_hours_12m": 1, "shorts_views_90d": 0},
            now=datetime(2026, 12, 14, tzinfo=timezone.utc),
        )
        self.assertEqual(brief["performance"]["videos_checked"], 1)
        self.assertNotIn(
            "upload check",
            " ".join(row["title"] for row in brief["performance"]["weakest_videos"]),
        )

    def test_subscriber_scorecard_ranks_conversion_not_just_views(self):
        videos = []
        for index in range(3):
            videos.append(
                {
                    "id": f"sport-{index}",
                    "title": "Arsenal win the Premier League title race",
                    "views": 1000,
                    "duration_seconds": 45,
                    "format": "short",
                    "topic": "Sport",
                    "analytics_7d": {
                        "views": 1000,
                        "subscribersGained": 5,
                        "subscribersLost": 0,
                    },
                }
            )
        for index in range(3):
            videos.append(
                {
                    "id": f"health-{index}",
                    "title": "NHS waiting lists rise",
                    "views": 3000,
                    "duration_seconds": 400,
                    "format": "landscape",
                    "topic": "Health",
                    "analytics_7d": {
                        "views": 3000,
                        "subscribersGained": 0,
                        "subscribersLost": 0,
                    },
                }
            )
        scorecard = growth.subscriber_growth_scorecard(videos)
        self.assertEqual(scorecard["total_subscribers_gained"], 15)
        self.assertEqual(scorecard["best_topic"]["name"], "Sport")
        self.assertEqual(scorecard["best_topic"]["conversion_per_1k"], 5.0)
        self.assertTrue(scorecard["sample_sufficient"])

    def test_zero_conversion_is_reported_as_no_signal(self):
        videos = [
            {
                "id": f"health-{index}",
                "title": "NHS waiting lists rise",
                "views": 500,
                "duration_seconds": 400,
                "format": "landscape",
                "topic": "Health",
                "analytics_7d": {
                    "views": 500,
                    "subscribersGained": 0,
                    "subscribersLost": 0,
                },
            }
            for index in range(3)
        ]
        scorecard = growth.subscriber_growth_scorecard(videos)
        self.assertEqual(scorecard["total_subscribers_gained"], 0)
        self.assertIsNone(scorecard["best_topic"])
        self.assertFalse(scorecard["sample_sufficient"])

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
    def test_growth_brief_has_editorial_fields_and_uk_news_priority(self):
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
        self.assertEqual(brief["editorial_brief"]["priority_topics"][0], "UK News")
        self.assertIn("Sport", brief["editorial_brief"]["priority_topics"])
        self.assertIn("UK-news-first", brief["editorial_brief"]["focus"])
        self.assertTrue(brief["editorial_brief"]["lead_angle"])
        self.assertTrue(brief["editorial_brief"]["hook_formula"])
        self.assertTrue(brief["editorial_brief"]["thumbnail_formula"])
        self.assertTrue(brief["editorial_brief"]["comment_question"])
        self.assertTrue(brief["recommendations"])
        self.assertEqual(brief["performance"]["videos_checked"], 1)
        self.assertTrue(
            any("broad UK news mix" in item for item in brief["recommendations"])
        )
        self.assertFalse(
            any("story in every edition" in item for item in brief["recommendations"])
        )

    def test_current_trends_lead_discovery_terms(self):
        trend_brief = {
            "status": "ok",
            "queries": [{"term": "tv licence fee", "news": []}],
            "news_queries": [],
            "recommended_search_terms": ["tv licence fee", "BBC licence fee"],
            "recommended_hashtags": ["#TvLicenceFee"],
            "guidance": "Only use a trend when it fits the story.",
        }
        brief = growth.build_growth_brief(
            {"subscribers": 500, "views": 10000, "videos": 20},
            [
                {
                    "title": "TV licence fee cut explained",
                    "views": 100,
                    "likes": 2,
                    "comments": 0,
                    "duration_seconds": 45,
                    "format": "short",
                    "topic": "Politics",
                }
            ],
            {"available": True, "watch_hours_12m": 900, "shorts_views_90d": 200000},
            now=datetime(2026, 12, 18, tzinfo=timezone.utc),
            trend_brief=trend_brief,
        )
        self.assertEqual(brief["discovery"]["search_terms"][0], "tv licence fee")
        self.assertIn("#TvLicenceFee", brief["discovery"]["trend_hashtags"])
        self.assertEqual(brief["editorial_brief"]["trend_queries"], ["tv licence fee"])
        self.assertEqual(brief["trend_brief"], trend_brief)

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
        self.assertEqual(
            brief["editorial_brief"]["subscriber_strategy"]["primary_goal"],
            "subscriber growth",
        )
        self.assertIn("subscriber_growth", brief)

    def test_recent_cohort_and_scorecard_use_publication_dates(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        videos = [
            {
                "id": "new",
                "title": "Arsenal win the Premier League title race",
                "views": 1000,
                "likes": 100,
                "comments": 20,
                "published_at": "2026-12-13T12:00:00Z",
                "duration_seconds": 45,
                "format": "short",
                "topic": "Sport",
            },
            {
                "id": "old",
                "title": "NHS waiting lists rise",
                "views": 100,
                "likes": 1,
                "comments": 0,
                "published_at": "2026-11-01T12:00:00Z",
                "duration_seconds": 400,
                "format": "landscape",
                "topic": "Health",
            },
        ]
        cohort = growth.build_cohort_summary(videos, now=now)
        self.assertEqual(cohort["videos"], 1)
        self.assertEqual(cohort["basis"], "lifetime")
        self.assertEqual(cohort["top_topics"][0]["name"], "Sport")
        scorecard = growth.build_video_scorecard(videos, now=now)
        self.assertEqual(scorecard[0]["id"], "new")
        self.assertEqual(scorecard[0]["format"], "short")
        self.assertGreater(scorecard[0]["views_per_day"], 0)

    def test_recent_topic_drives_priority_and_recommendations(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        videos = [
            {
                "id": f"sport-{index}",
                "title": "Arsenal win the Premier League title race",
                "views": 2000 + index,
                "likes": 200,
                "comments": 40,
                "published_at": "2026-12-13T12:00:00Z",
                "duration_seconds": 45,
                "format": "short",
                "topic": "Sport",
                "analytics_7d": {
                    "views": 1800 + index * 100,
                    "estimatedMinutesWatched": 800,
                    "averageViewDuration": 30,
                    "averageViewPercentage": 62,
                    "subscribersGained": 5,
                    "subscribersLost": 1,
                },
            }
            for index in range(3)
        ] + [
            {
                "id": f"health-{index}",
                "title": "NHS waiting lists rise",
                "views": 100 - index * 10,
                "likes": 2,
                "comments": 0,
                "published_at": "2026-12-12T12:00:00Z",
                "duration_seconds": 400,
                "format": "landscape",
                "topic": "Health",
                "analytics_7d": {
                    "views": 100 - index * 10,
                    "averageViewPercentage": 35,
                },
            }
            for index in range(2)
        ]
        brief = growth.build_growth_brief(
            {"subscribers": 500, "views": 10000, "videos": 20},
            videos,
            {"available": True, "watch_hours_12m": 900, "shorts_views_90d": 200000},
            now=now,
        )
        self.assertEqual(brief["editorial_brief"]["priority_topics"][0], "UK News")
        self.assertIn("Sport", brief["editorial_brief"]["priority_topics"])
        self.assertEqual(brief["editorial_brief"]["recent_top_topic"], "Sport")
        self.assertEqual(brief["performance"]["recent_cohort"]["videos"], 5)
        self.assertEqual(brief["performance"]["recent_cohort"]["basis"], "first_7_days")
        self.assertEqual(brief["performance"]["recent_cohort"]["confidence"], "medium")
        self.assertTrue(
            any("Most-viewed recent topic: Sport" in item for item in brief["recommendations"])
        )
        scorecard = brief["performance"]["video_scorecard"]
        sport_row = next(row for row in scorecard if row["id"] == "sport-0")
        self.assertEqual(sport_row["average_view_percentage"], 62.0)
        self.assertEqual(sport_row["subscribers_gained"], 5)

    def test_small_cohort_keeps_default_priority(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        videos = [
            {
                "id": "old-economy",
                "title": "Bank of England holds interest rates",
                "views": 5000,
                "likes": 200,
                "comments": 40,
                "published_at": "2026-11-01T12:00:00Z",
                "duration_seconds": 420,
                "format": "landscape",
                "topic": "Economy",
            }
        ] + [
            {
                "id": f"health-{index}",
                "title": "NHS waiting lists rise",
                "views": 10,
                "likes": 0,
                "comments": 0,
                "published_at": "2026-12-13T12:00:00Z",
                "duration_seconds": 420,
                "format": "landscape",
                "topic": "Health",
            }
            for index in range(3)
        ]
        brief = growth.build_growth_brief(
            {"subscribers": 10, "views": 100, "videos": 4},
            videos,
            {"available": True, "watch_hours_12m": 1, "shorts_views_90d": 10},
            now=now,
        )
        cohort = brief["performance"]["recent_cohort"]
        self.assertFalse(cohort["sample_sufficient"])
        self.assertEqual(cohort["confidence"], "low")
        self.assertEqual(brief["editorial_brief"]["recent_top_topic"], "")
        self.assertEqual(brief["editorial_brief"]["priority_topics"][:2], ["UK News", "Economy"])
        self.assertIn("Sport", brief["editorial_brief"]["priority_topics"])
        self.assertTrue(
            any("Recent data is not reliable" in item for item in brief["recommendations"])
        )

    def test_performance_lessons_and_diagnosis_feed_the_brief(self):
        now = datetime(2026, 12, 14, tzinfo=timezone.utc)
        videos = [
            {
                "id": "strong",
                "title": "NHS waiting lists fall",
                "views": 1000,
                "likes": 50,
                "comments": 10,
                "published_at": "2026-12-13T12:00:00Z",
                "duration_seconds": 45,
                "format": "short",
                "topic": "Health",
                "analytics_28d": {
                    "views": 1000,
                    "averageViewPercentage": 60,
                    "averageViewDuration": 30,
                    "estimatedMinutesWatched": 500,
                },
            },
            {
                "id": "weak",
                "title": "Council budget explained",
                "views": 10,
                "likes": 0,
                "comments": 0,
                "published_at": "2026-12-12T12:00:00Z",
                "duration_seconds": 700,
                "format": "landscape",
                "topic": "Politics",
                "analytics_28d": {
                    "views": 10,
                    "averageViewPercentage": 20,
                    "averageViewDuration": 30,
                    "estimatedMinutesWatched": 5,
                },
            },
        ]
        brief = growth.build_growth_brief(
            {"subscribers": 100, "views": 2000, "videos": 2},
            videos,
            {"available": True, "watch_hours_12m": 10, "shorts_views_90d": 500},
            now=now,
        )
        lessons = brief["performance"]["performance_lessons"]
        self.assertTrue(lessons)
        self.assertEqual(brief["editorial_brief"]["performance_lessons"], lessons)
        self.assertTrue(brief["performance"]["best_videos"][0]["diagnosis"]["why"])
        self.assertTrue(brief["performance"]["weakest_videos"][0]["diagnosis"]["why"])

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
