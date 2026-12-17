import unittest

import channel_report


def video(video_id, title, why, views=100):
    return {
        "id": video_id,
        "title": title,
        "url": f"https://youtu.be/{video_id}",
        "format": "short",
        "topic": "Politics",
        "views": views,
        "diagnosis": {
            "why": [why],
            "try": ["tighten the hook"],
            "metrics": {"views": views, "retention": 50, "engagement_rate": 0.02},
        },
    }


class ReportTests(unittest.TestCase):
    def growth(self):
        return {
            "status": "ok",
            "channel": {
                "title": "UK NOW",
                "subscribers": 10,
                "views": 1000,
                "videos": 20,
            },
            "insights": {"analytics_available": True},
            "performance": {
                "best_videos": [video("good", "Good video", "retention held")],
                "weakest_videos": [video("bad", "Weak video", "retention fell")],
                "performance_lessons": ["Lead with the stake."],
                "traffic_sources": [{"source": "SHORTS_FEED", "views": 100}],
            },
        }

    def test_report_combines_best_and_weak(self):
        report = channel_report.build_report(
            self.growth(), {"status": "ok", "comments_checked": 0}
        )
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["performance"]["best_videos"][0]["why"], ["retention held"])
        self.assertEqual(report["performance"]["weakest_videos"][0]["id"], "bad")
        self.assertEqual(report["comments"]["checked"], 0)

    def test_action_needed_for_comment(self):
        comments = {
            "comments_checked": 3,
            "replies_posted": 1,
            "needs_human": [
                {
                    "author": "Viewer",
                    "text": "This is misleading",
                    "intent": "misinformation",
                    "why": "Accuracy dispute.",
                    "human_reason": "Needs a sourced reply.",
                    "suggested_reply": "",
                }
            ],
        }
        report = channel_report.build_report(self.growth(), comments)
        self.assertEqual(report["status"], "action_needed")
        self.assertTrue(report["human_intervention"])
        self.assertIn("ACTION NEEDED", channel_report.subject_for(report))

    def test_missing_analytics_needs_human(self):
        growth = self.growth()
        growth["insights"]["analytics_available"] = False
        report = channel_report.build_report(growth, {})
        self.assertEqual(report["status"], "action_needed")
        self.assertTrue(any("yt-analytics" in item for item in report["human_intervention"]))

    def test_empty_report_is_flagged(self):
        report = channel_report.build_report({}, {})
        self.assertEqual(report["status"], "action_needed")


if __name__ == "__main__":
    unittest.main()
