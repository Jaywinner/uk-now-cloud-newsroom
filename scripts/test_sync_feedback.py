import unittest
from unittest import mock

import sync_feedback as sf


class SyncFeedbackTests(unittest.TestCase):
    def test_netlify_rejection_reason(self):
        payload = {
            "decisions": {
                "v1": {
                    "status": "rejected",
                    "decision_note": "Too long",
                    "decided_at": "2026-12-08T21:00:00Z",
                },
                "v2": {"status": "approved"},
            }
        }
        values = {"NETLIFY_SITE_URL": "https://example.test", "NETLIFY_ADMIN_TOKEN": "token"}
        with (
            mock.patch.object(sf, "env", side_effect=lambda name: values.get(name, "")),
            mock.patch.object(sf, "fetch_json", return_value=payload),
        ):
            items = sf.netlify_feedback()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["reason"], "Too long")
        self.assertEqual(items[0]["video_id"], "v1")

    def test_github_rejection_reason(self):
        issues = [
            {
                "title": "Reject v1",
                "body": "Decision: rejected\nVideo: v1\n\nNote: The voice was robotic",
                "created_at": "2026-12-08T21:00:00Z",
            },
            {"title": "Approve v2", "body": "Decision: approved"},
        ]
        values = {"GITHUB_REPOSITORY": "owner/repo", "GITHUB_TOKEN": "token"}
        with (
            mock.patch.object(sf, "env", side_effect=lambda name: values.get(name, "")),
            mock.patch.object(sf, "fetch_json", return_value=issues),
        ):
            items = sf.github_feedback()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0]["reason"], "The voice was robotic")


if __name__ == "__main__":
    unittest.main()
