import pathlib
import sys
import unittest
from unittest import mock

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.youtube_publish import publish_video


class YouTubePublishTests(unittest.TestCase):
    def test_public_preserves_status_and_clears_publish_at(self):
        youtube = mock.Mock()
        youtube.videos.return_value.list.return_value.execute.return_value = {
            "items": [
                {
                    "status": {
                        "privacyStatus": "unlisted",
                        "uploadStatus": "processed",
                        "license": "youtube",
                        "embeddable": True,
                        "publicStatsViewable": True,
                        "selfDeclaredMadeForKids": False,
                        "publishAt": "2026-12-30T18:00:00Z",
                    }
                }
            ]
        }

        publish_video(youtube, "0m12eWjqypA", "public")

        body = youtube.videos.return_value.update.call_args.kwargs["body"]
        self.assertEqual(body["id"], "0m12eWjqypA")
        self.assertEqual(body["status"]["privacyStatus"], "public")
        self.assertEqual(body["status"]["license"], "youtube")
        self.assertNotIn("uploadStatus", body["status"])
        self.assertNotIn("publishAt", body["status"])

    def test_missing_video_fails(self):
        youtube = mock.Mock()
        youtube.videos.return_value.list.return_value.execute.return_value = {
            "items": []
        }

        with self.assertRaises(SystemExit):
            publish_video(youtube, "missing", "public")


if __name__ == "__main__":
    unittest.main()
