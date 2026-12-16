import os
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import upload_youtube as yt


class YouTubeMetadataTests(unittest.TestCase):
    def setUp(self):
        self.script = {
            "title": "UK NOW: Today's Top Developments",
            "intro": "The latest UK headlines.",
            "short_title": "Three UK stories to know today",
            "short_intro": "Three stories in under a minute. First: Short one.",
            "short_outro": "Follow UK NOW for tomorrow's briefing.",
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
        self.now = datetime(2026, 12, 9, 12, 0, tzinfo=timezone.utc)

    def test_landscape_metadata(self):
        meta = yt.build_metadata(self.script, "landscape", "private")
        self.assertEqual(meta["status"]["privacyStatus"], "private")
        self.assertTrue(meta["status"]["containsSyntheticMedia"])
        self.assertEqual(meta["snippet"]["categoryId"], "25")
        self.assertEqual(meta["snippet"]["defaultLanguage"], "en-GB")
        self.assertIn("Story one", meta["snippet"]["description"])
        self.assertIn("https://example.com/1", meta["snippet"]["description"])
        self.assertIn("AI-assisted production", meta["snippet"]["description"])
        self.assertIn("#UKNews", meta["snippet"]["description"])
        self.assertNotIn("#Shorts", meta["snippet"]["title"])
        self.assertIn("BBC News", meta["snippet"]["tags"])

    def test_synthetic_disclosure_can_be_disabled(self):
        meta = yt.build_metadata(self.script, "landscape", "private", synthetic=False)
        self.assertFalse(meta["status"]["containsSyntheticMedia"])

    def test_vertical_short_metadata(self):
        meta = yt.build_metadata(self.script, "vertical", "public")
        self.assertIn("#Shorts", meta["snippet"]["title"])
        self.assertIn("Three UK stories to know today", meta["snippet"]["title"])
        self.assertIn("Three stories in under a minute", meta["snippet"]["description"])
        self.assertIn("Watch the full UK NOW briefing", meta["snippet"]["description"])
        self.assertIn("Short one", meta["snippet"]["description"])
        self.assertNotIn("The latest UK headlines.", meta["snippet"]["description"])
        self.assertIn("#Shorts", meta["snippet"]["description"])
        self.assertEqual(meta["status"]["privacyStatus"], "public")

    def test_title_override_keeps_shorts(self):
        meta = yt.build_metadata(self.script, "vertical", "private", title_override="My Short")
        self.assertTrue(meta["snippet"]["title"].startswith("My Short #Shorts"))

    def test_short_specific_title_and_comment_question(self):
        script = {
            **self.script,
            "short_youtube_title": "Arsenal's title statement",
            "comment_question": "Who wins the title from here?",
        }
        meta = yt.build_metadata(script, "vertical", "public")
        self.assertIn("Arsenal's title statement", meta["snippet"]["title"])
        self.assertIn("Who wins the title from here?", meta["snippet"]["description"])
        self.assertIn("Who wins the title from here?", yt.first_comment_text(script, "vertical"))

    def test_sport_stories_add_sport_tags(self):
        script = {
            **self.script,
            "stories": [
                {
                    "headline": "Arsenal win title race",
                    "source_url": "https://example.com/sport",
                    "source_name": "BBC Sport",
                    "category": "Sport",
                }
            ],
        }
        tags = yt.build_tags(script, script["stories"], "landscape", self.now)
        self.assertIn("UK sport", tags)
        self.assertIn("football news", tags)

    def test_titles_include_edition_time(self):
        morning = datetime(2026, 12, 9, 6, 0, tzinfo=timezone.utc)
        evening = datetime(2026, 12, 9, 18, 0, tzinfo=timezone.utc)
        landscape = yt.build_title(self.script, "landscape", morning)
        vertical = yt.build_title(self.script, "vertical", morning)
        self.assertIn("06:00 UTC", landscape)
        self.assertIn("06:00 UTC", vertical)
        self.assertNotEqual(landscape, yt.build_title(self.script, "landscape", evening))
        self.assertNotEqual(vertical, yt.build_title(self.script, "vertical", evening))
        self.assertLessEqual(len(landscape), 100)
        self.assertLessEqual(len(vertical), 100)

    def test_landscape_chapters_and_seo_title(self):
        script = {
            **self.script,
            "stories": [
                {"headline": "Story one", "source_url": "https://example.com/1"},
                {"headline": "Story two", "source_url": "https://example.com/2"},
            ],
        }
        timings = {
            "segments": [
                {"kind": "intro", "duration": 30, "index": None},
                {"kind": "story", "duration": 40, "index": 0},
                {"kind": "story", "duration": 35, "index": 1},
                {"kind": "outro", "duration": 20, "index": None},
            ]
        }
        meta = yt.build_metadata(
            script, "landscape", "private", timings=timings, now=self.now
        )
        self.assertIn("9 December 2026", meta["snippet"]["title"])
        self.assertIn("UK News Today", meta["snippet"]["title"])
        self.assertIn("Chapters:", meta["snippet"]["description"])
        self.assertIn("00:00 Intro", meta["snippet"]["description"])
        self.assertIn("00:30 Story one", meta["snippet"]["description"])
        self.assertIn("01:10 Story two", meta["snippet"]["description"])
        self.assertIn("01:45 Wrap-up", meta["snippet"]["description"])

    def test_chapters_skipped_when_first_segment_is_too_short(self):
        timings = {
            "segments": [
                {"kind": "intro", "duration": 5, "index": None},
                {"kind": "story", "duration": 40, "index": 0},
                {"kind": "outro", "duration": 20, "index": None},
            ]
        }
        self.assertEqual(yt.build_chapters(self.script, timings), [])

    def test_tags_fit_youtube_limit_and_are_unique(self):
        script = {
            **self.script,
            "stories": [
                {
                    "headline": f"Long headline about UK politics and economy number {index}",
                    "source_name": "BBC News",
                    "category": "Politics",
                }
                for index in range(20)
            ],
        }
        tags = yt.build_tags(script, script["stories"], "landscape", self.now)
        self.assertLessEqual(sum(len(tag) + 1 for tag in tags), 500)
        self.assertEqual(len(tags), len({tag.lower() for tag in tags}))

    def test_playlist_title_uses_utc_day(self):
        self.assertEqual(yt.playlist_title(self.now), "UK NOW Daily | 9 December 2026")

    def test_playlist_is_reused_when_it_exists(self):
        youtube = mock.MagicMock()
        youtube.playlists.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "PL-existing", "snippet": {"title": "UK NOW Daily | 9 December 2026"}}]
        }
        youtube.playlists.return_value.list_next.return_value = None
        playlist_id = yt.ensure_daily_playlist(youtube, self.now, "public")
        self.assertEqual(playlist_id, "PL-existing")
        youtube.playlists.return_value.insert.assert_not_called()

    def test_daily_playlist_is_created_with_requested_privacy(self):
        youtube = mock.MagicMock()
        youtube.playlists.return_value.list.return_value.execute.return_value = {"items": []}
        youtube.playlists.return_value.list_next.return_value = None
        youtube.playlists.return_value.insert.return_value.execute.return_value = {
            "id": "PL-new"
        }
        playlist_id = yt.ensure_daily_playlist(youtube, self.now, "unlisted")
        self.assertEqual(playlist_id, "PL-new")
        body = youtube.playlists.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(body["snippet"]["title"], "UK NOW Daily | 9 December 2026")
        self.assertEqual(body["status"]["privacyStatus"], "unlisted")

    def test_video_is_added_to_playlist_once(self):
        youtube = mock.MagicMock()
        youtube.playlistItems.return_value.list.return_value.execute.return_value = {
            "items": []
        }
        added = yt.add_video_to_playlist(youtube, "PL-1", "video-1")
        self.assertTrue(added)
        body = youtube.playlistItems.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(body["snippet"]["playlistId"], "PL-1")
        self.assertEqual(body["snippet"]["resourceId"]["videoId"], "video-1")

    def test_existing_playlist_item_is_not_duplicated(self):
        youtube = mock.MagicMock()
        youtube.playlistItems.return_value.list.return_value.execute.return_value = {
            "items": [{"id": "PLI-1"}]
        }
        added = yt.add_video_to_playlist(youtube, "PL-1", "video-1")
        self.assertFalse(added)
        youtube.playlistItems.return_value.insert.assert_not_called()

    def test_archive_metadata_url_is_derived_from_archive_video(self):
        video_url = (
            "https://github.com/Jaywinner/uk-now-cloud-newsroom/releases/download/"
            "archive/uk-now-landscape-48195300487.mp4"
        )
        self.assertEqual(
            yt.metadata_url_for(video_url),
            "https://github.com/Jaywinner/uk-now-cloud-newsroom/releases/download/"
            "archive/uk-now-metadata-48195300487.json",
        )
        self.assertEqual(yt.metadata_url_for("https://example.com/latest.mp4"), "")

    def test_sidecar_timestamp_is_parsed_as_utc(self):
        parsed = yt.parse_datetime("2026-12-09T08:30:00Z")
        self.assertEqual(parsed, datetime(2026, 12, 9, 8, 30, tzinfo=timezone.utc))

    def test_upload_cadence(self):
        at_four = datetime(2026, 12, 8, 4, 5, tzinfo=timezone.utc)
        at_five = datetime(2026, 12, 8, 5, 5, tzinfo=timezone.utc)
        self.assertTrue(yt.should_upload(at_four, 4))
        self.assertFalse(yt.should_upload(at_five, 4))
        self.assertTrue(yt.should_upload(at_five, 1))
        self.assertTrue(yt.should_upload(at_five, 0))

    def test_shorts_use_their_own_upload_schedule(self):
        noon = datetime(2026, 12, 8, 12, 5, tzinfo=timezone.utc)
        evening = datetime(2026, 12, 8, 18, 5, tzinfo=timezone.utc)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertEqual(yt.format_upload_hours("vertical"), "6,12,18")
            self.assertEqual(yt.format_upload_hours("landscape"), "6,18")
            self.assertTrue(yt.format_due("vertical", noon))
            self.assertFalse(yt.format_due("landscape", noon))
            self.assertTrue(yt.format_due("vertical", evening))
            self.assertTrue(yt.format_due("landscape", evening))

    def test_delayed_run_stays_inside_its_upload_window(self):
        after_morning = datetime(2026, 12, 8, 7, 5, tzinfo=timezone.utc)
        after_noon = datetime(2026, 12, 8, 13, 5, tzinfo=timezone.utc)
        after_evening = datetime(2026, 12, 8, 19, 5, tzinfo=timezone.utc)
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertTrue(yt.format_due("landscape", after_morning))
            self.assertTrue(yt.format_due("vertical", after_morning))
            self.assertFalse(yt.format_due("landscape", after_noon))
            self.assertTrue(yt.format_due("vertical", after_noon))
            self.assertTrue(yt.format_due("landscape", after_evening))
            self.assertTrue(yt.format_due("vertical", after_evening))

    def test_edition_hour_overrides_a_delayed_wall_clock(self):
        delayed_morning = datetime(2026, 12, 8, 9, 5, tzinfo=timezone.utc)
        delayed_noon = datetime(2026, 12, 8, 14, 5, tzinfo=timezone.utc)
        with mock.patch.dict(os.environ, {"UKNOW_EDITION_HOUR": "6"}, clear=True):
            self.assertTrue(yt.format_due("landscape", delayed_morning))
            self.assertTrue(yt.format_due("vertical", delayed_morning))
        with mock.patch.dict(os.environ, {"UKNOW_EDITION_HOUR": "12"}, clear=True):
            self.assertFalse(yt.format_due("landscape", delayed_noon))
            self.assertTrue(yt.format_due("vertical", delayed_noon))

    def test_format_schedule_can_be_overridden(self):
        midnight = datetime(2026, 12, 8, 0, 5, tzinfo=timezone.utc)
        with mock.patch.dict(
            os.environ,
            {
                "YOUTUBE_SHORTS_UPLOAD_HOURS": "0,4,8,12,16,20",
                "YOUTUBE_LANDSCAPE_UPLOAD_HOURS": "6,18",
            },
            clear=True,
        ):
            self.assertTrue(yt.format_due("vertical", midnight))
            self.assertFalse(yt.format_due("landscape", midnight))
            self.assertTrue(yt.format_due("landscape", midnight, manual=True))

    def test_shorts_can_disable_captions_and_series_playlist(self):
        with mock.patch.dict(
            os.environ,
            {
                "YOUTUBE_CAPTIONS_ENABLED": "true",
                "YOUTUBE_SHORTS_CAPTIONS_ENABLED": "false",
            },
            clear=True,
        ):
            self.assertFalse(yt.format_enabled("CAPTIONS_ENABLED", "vertical", True))
            self.assertTrue(yt.format_enabled("CAPTIONS_ENABLED", "landscape", True))
            self.assertFalse(yt.format_enabled("COMMENT_ENABLED", "vertical", False))
            self.assertTrue(yt.format_enabled("COMMENT_ENABLED", "landscape", True))
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(
                yt.format_enabled("SERIES_PLAYLIST_ENABLED", "vertical", False)
            )
            self.assertTrue(
                yt.format_enabled("SERIES_PLAYLIST_ENABLED", "landscape", True)
            )
            self.assertFalse(
                yt.format_enabled(
                    "UPDATE_DESCRIPTION_WITH_PLAYLIST", "vertical", False
                )
            )
            self.assertTrue(
                yt.format_enabled(
                    "UPDATE_DESCRIPTION_WITH_PLAYLIST", "landscape", True
                )
            )

    def test_attention_title_uses_generated_youtube_title(self):
        script = {
            **self.script,
            "youtube_title": "UK mortgage costs: what changed and who pays",
        }
        landscape = yt.build_title(script, "landscape", self.now)
        vertical = yt.build_title(script, "vertical", self.now)
        self.assertTrue(landscape.startswith("UK mortgage costs"))
        self.assertIn("UK NOW", landscape)
        self.assertTrue(vertical.startswith("UK mortgage costs"))
        self.assertIn("#Shorts", vertical)
        self.assertLessEqual(len(landscape), 100)
        self.assertLessEqual(len(vertical), 100)

    def test_growth_search_terms_and_promotion_fill_metadata(self):
        promotion = {
            "description_intro": "UK NOW explains the stories behind the headlines.",
            "channel_cta": "Subscribe to UK NOW for the daily UK news briefing.",
            "pinned_comment": "Follow UK NOW for the next UK news briefing.",
            "channel_url": "https://www.youtube.com/@UKNOW",
        }
        meta = yt.build_metadata(
            self.script,
            "landscape",
            "public",
            now=self.now,
            search_terms=["Premier League", "UK economy"],
            promotion=promotion,
            growth_hashtags=["#Sport"],
        )
        self.assertEqual(meta["status"]["privacyStatus"], "public")
        self.assertIn("Premier League", meta["snippet"]["tags"])
        self.assertIn("UK economy", meta["snippet"]["tags"])
        self.assertIn("More UK coverage: Premier League, UK economy", meta["snippet"]["description"])
        self.assertIn("UK NOW explains the stories", meta["snippet"]["description"])
        self.assertIn("Subscribe to UK NOW for the daily", meta["snippet"]["description"])
        self.assertIn("https://www.youtube.com/@UKNOW", meta["snippet"]["description"])
        self.assertIn("#Sport", meta["snippet"]["description"])

    def test_growth_policy_is_public_unless_explicitly_overridden(self):
        self.assertEqual(yt.resolve_privacy("", {"privacy_status": "public"}), "public")
        self.assertEqual(yt.resolve_privacy("", {}), "public")
        self.assertEqual(yt.resolve_privacy("private", {"privacy_status": "public"}), "private")
        self.assertEqual(yt.resolve_location("", {"location": "United Kingdom"}), "United Kingdom")

    def test_first_comment_uses_growth_promotion(self):
        promotion = {"pinned_comment": "Subscribe to UK NOW for the next briefing."}
        text = yt.first_comment_text(
            {**self.script, "comment_question": "Who wins it from here?"},
            "vertical",
            promotion,
        )
        self.assertIn("Who wins it from here?", text)
        self.assertIn("Subscribe to UK NOW", text)

    def test_metadata_fills_growth_and_location_fields(self):
        script = {
            **self.script,
            "hook": "A quiet change could affect millions of UK households.",
            "youtube_title": "UK mortgage costs: what changed",
            "thumbnail_text": "MORTGAGE SHOCK",
        }
        meta = yt.build_metadata(
            script,
            "landscape",
            "private",
            now=self.now,
            trend_terms=["cost of living", "interest rates"],
            location="United Kingdom",
            made_for_kids=False,
            embeddable=True,
            license_type="youtube",
            public_stats=True,
        )
        self.assertIn("A quiet change", meta["snippet"]["description"])
        self.assertIn("Location: United Kingdom", meta["snippet"]["description"])
        self.assertIn("Subscribe to UK NOW", meta["snippet"]["description"])
        self.assertIn("cost of living", meta["snippet"]["tags"])
        self.assertTrue(meta["status"]["embeddable"])
        self.assertEqual(meta["status"]["license"], "youtube")
        self.assertTrue(meta["status"]["publicStatsViewable"])
        self.assertIn("recordingDate", meta["recordingDetails"])

    def test_captions_are_built_from_segment_timings(self):
        script = {
            **self.script,
            "intro": "The opening hook.",
            "outro": "The closing line.",
        }
        timings = {
            "segments": [
                {"duration": 2.0},
                {"duration": 3.0},
                {"duration": 2.0},
            ]
        }
        srt = yt.build_captions(script, timings)
        self.assertIn("00:00:00,000 -->", srt)
        self.assertIn("The opening hook.", srt)
        self.assertIn("The closing line.", srt)
        self.assertIn("\n2\n", srt)

    def test_captions_prefer_timing_text_for_vertical_short(self):
        script = {
            **self.script,
            "intro": "Landscape intro that does not match the Short.",
            "outro": "Landscape outro that does not match the Short.",
        }
        timings = {
            "segments": [
                {"text": "Short hook.", "duration": 2.0},
                {"text": "Short story.", "duration": 3.0},
            ]
        }
        srt = yt.build_captions(script, timings)
        self.assertIn("Short hook.", srt)
        self.assertIn("Short story.", srt)
        self.assertNotIn("Landscape intro", srt)

    def test_thumbnail_upload_uses_generated_image(self):
        youtube = mock.MagicMock()
        youtube.thumbnails.return_value.set.return_value.execute.return_value = {
            "items": [
                {
                    "thumbnails": {
                        "high": {"url": "https://i.ytimg.com/vi/abc/hqdefault.jpg"}
                    }
                }
            ]
        }
        fake_google = mock.MagicMock()
        fake_google.http.MediaFileUpload.return_value = mock.MagicMock()
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "thumb.jpg"
            path.write_bytes(b"fake")
            with mock.patch.dict(
                sys.modules,
                {
                    "googleapiclient": fake_google,
                    "googleapiclient.http": fake_google.http,
                },
            ), mock.patch.object(yt, "thumbnail_path", return_value=path):
                url, error = yt.set_thumbnail(youtube, "video-1", "landscape")
        self.assertEqual(url, "https://i.ytimg.com/vi/abc/hqdefault.jpg")
        self.assertEqual(error, "")
        self.assertEqual(
            youtube.thumbnails.return_value.set.call_args.kwargs["videoId"], "video-1"
        )

    def test_series_playlist_is_created_when_missing(self):
        youtube = mock.MagicMock()
        youtube.playlists.return_value.list.return_value.execute.return_value = {"items": []}
        youtube.playlists.return_value.list_next.return_value = None
        youtube.playlists.return_value.insert.return_value.execute.return_value = {
            "id": "PL-series"
        }
        playlist_id = yt.ensure_playlist(
            youtube, "UK NOW | UK News Explained", "The library.", "public"
        )
        self.assertEqual(playlist_id, "PL-series")
        body = youtube.playlists.return_value.insert.call_args.kwargs["body"]
        self.assertEqual(body["snippet"]["title"], "UK NOW | UK News Explained")

    def test_trending_news_terms_extracts_uk_news_keywords(self):
        youtube = mock.MagicMock()
        youtube.videos.return_value.list.return_value.execute.return_value = {
            "items": [
                {"snippet": {"title": "UK interest rates fall as inflation eases"}},
                {"snippet": {"title": "Storm warning for northern England"}},
            ]
        }
        terms = yt.trending_news_terms(youtube)
        self.assertIn("interest", terms)
        self.assertIn("inflation", terms)
        self.assertIn("Storm", terms)

    def test_hashtags_include_shorts_category_and_growth_terms(self):
        tags = yt.hashtags_for("vertical", [{"category": "Politics"}], ["#Sport"])
        self.assertIn("#Shorts", tags)
        self.assertIn("#Politics", tags)
        self.assertIn("#Sport", tags)


if __name__ == "__main__":
    unittest.main()
