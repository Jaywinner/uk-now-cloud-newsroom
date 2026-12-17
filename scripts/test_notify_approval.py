import os
import pathlib
import sys
import unittest
from datetime import datetime, timezone
from unittest.mock import patch

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.notify_approval import (
    build_message,
    email_due,
    new_videos,
    parse_recipients,
    smtp_settings,
    subject_for,
)


class NotifyApprovalTests(unittest.TestCase):
    def setUp(self):
        self.videos = [
            {
                "id": "uk-now-landscape-123",
                "title": "UK NOW Evening Bulletin · Landscape",
                "format": "landscape",
                "status": "pending",
                "created_at": "2026-12-11T01:40:14+00:00",
                "media_url": "https://example.test/landscape.mp4",
                "metadata_url": "https://example.test/metadata.json",
            },
            {
                "id": "uk-now-vertical-123",
                "title": "UK NOW Evening Bulletin · Short",
                "format": "vertical",
                "status": "pending",
                "created_at": "2026-12-11T01:40:14+00:00",
                "media_url": "https://example.test/vertical.mp4",
                "metadata_url": "https://example.test/metadata.json",
            },
        ]

    def test_new_videos_prefers_current_run(self):
        old = {**self.videos[0], "id": "uk-now-landscape-999"}
        self.assertEqual(new_videos([*self.videos, old], "123"), self.videos)

    def test_new_videos_falls_back_to_pending(self):
        self.assertEqual(new_videos(self.videos, "missing"), self.videos)

    def test_message_has_approval_links_and_escapes_titles(self):
        videos = [{**self.videos[0], "title": "<script>alert(1)</script>"}]
        message = build_message(
            videos,
            dashboard_url="https://newsroom.test/#videos",
            run_url="https://github.test/actions/runs/123",
        )
        self.assertIn("published", subject_for(videos))
        plain = message.get_body(preferencelist=("plain",)).get_content()
        self.assertIn("https://newsroom.test/#videos", plain)
        self.assertIn("https://github.test/actions/runs/123", plain)
        self.assertIn("https://example.test/landscape.mp4", plain)
        html = message.get_body(preferencelist=("html",)).get_content()
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", html)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_parse_recipients_supports_commas_and_semicolons(self):
        self.assertEqual(
            parse_recipients("one@example.test; two@example.test,three@example.test"),
            ["one@example.test", "two@example.test", "three@example.test"],
        )

    def test_smtp_settings_require_host_and_recipient(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(smtp_settings())

    def test_email_due_uses_configured_hours(self):
        morning = datetime(2026, 12, 11, 6, 15, tzinfo=timezone.utc)
        afternoon = datetime(2026, 12, 11, 7, 15, tzinfo=timezone.utc)
        self.assertTrue(email_due(morning, hours="6,18"))
        self.assertFalse(email_due(afternoon, hours="6,18"))
        self.assertTrue(email_due(afternoon, hours="*"))
        self.assertTrue(email_due(afternoon, manual=True, hours="6,18"))
        with patch.dict(os.environ, {"UKNOW_SCHEDULED_DISPATCH": "1", "UKNOW_EDITION_HOUR": "12"}, clear=False):
            self.assertFalse(email_due(afternoon, manual=True, hours="6,18"))
        with patch.dict(os.environ, {"UKNOW_SCHEDULED_DISPATCH": "1", "UKNOW_EDITION_HOUR": "18"}, clear=False):
            self.assertTrue(email_due(afternoon, manual=True, hours="6,18"))

    def test_smtp_settings_use_implicit_tls_on_port_465(self):
        env = {
            "SMTP_HOST": "smtp.example.test",
            "SMTP_PORT": "465",
            "SMTP_USERNAME": "alerts@example.test",
            "SMTP_PASSWORD": "secret",
            "APPROVAL_EMAIL_TO": "owner@example.test",
        }
        with patch.dict(os.environ, env, clear=True):
            settings = smtp_settings()
        self.assertEqual(settings["security"], "ssl")
        self.assertEqual(settings["sender"], "alerts@example.test")
        self.assertEqual(settings["recipients"], ["owner@example.test"])


if __name__ == "__main__":
    unittest.main()
