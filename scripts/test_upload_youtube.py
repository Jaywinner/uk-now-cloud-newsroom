import unittest
from datetime import datetime, timezone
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


if __name__ == "__main__":
    unittest.main()
