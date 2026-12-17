import unittest

import youtube_comments as comments


class HeuristicTests(unittest.TestCase):
    def test_question_is_safe_and_gets_a_reply(self):
        result = comments.heuristic_analysis("Why did the NHS change this rule?")
        self.assertEqual(result["intent"], "question")
        self.assertFalse(result["needs_human"])
        self.assertTrue(result["reply"])

    def test_abuse_is_flagged_and_not_answered(self):
        result = comments.heuristic_analysis("You are an idiot")
        self.assertEqual(result["intent"], "abuse")
        self.assertTrue(result["needs_human"])
        self.assertEqual(result["reply"], "")

    def test_spam_link_is_flagged(self):
        result = comments.heuristic_analysis("Free crypto giveaway https://example.test")
        self.assertEqual(result["intent"], "spam")
        self.assertTrue(result["needs_human"])

    def test_criticism_is_left_for_a_human(self):
        result = comments.heuristic_analysis("This is biased and misleading")
        self.assertEqual(result["intent"], "misinformation")
        self.assertTrue(result["needs_human"])

    def test_anti_uk_propaganda_is_criticism(self):
        result = comments.heuristic_analysis("Anti UK propaganda.")
        self.assertEqual(result["intent"], "criticism")
        self.assertTrue(result["needs_human"])
        self.assertNotEqual(result["reply"], "")

    def test_negative_question_is_not_auto_replied(self):
        result = comments.heuristic_analysis("Why is this biased?")
        self.assertEqual(result["intent"], "criticism")
        self.assertTrue(result["needs_human"])

    def test_negative_reply_is_normalised_to_human(self):
        fallback = comments.heuristic_analysis("Nice video")
        result = comments.normalise_analysis(
            {
                "sentiment": "negative",
                "intent": "neutral",
                "why": "They disagree.",
                "reply": "Thanks, what did you dislike?",
                "needs_human": False,
            },
            fallback,
        )
        self.assertTrue(result["needs_human"])
        self.assertTrue(result["reply"])

    def test_reply_strips_links_and_limits_length(self):
        reply = comments.clean_reply("Thanks https://example.test " + "word " * 100)
        self.assertNotIn("http", reply)
        self.assertLessEqual(len(reply), 280)


class ThreadTests(unittest.TestCase):
    def thread(self, author, reply_author=None):
        replies = []
        if reply_author:
            replies.append(
                {"snippet": {"authorChannelId": {"value": reply_author}}}
            )
        return {
            "snippet": {
                "videoId": "v1",
                "topLevelComment": {
                    "id": "c1",
                    "snippet": {
                        "authorDisplayName": "Viewer",
                        "authorChannelId": {"value": author},
                        "textDisplay": "Why?",
                        "publishedAt": "2026-12-17T08:00:00Z",
                        "likeCount": 1,
                    },
                },
            },
            "replies": {"comments": replies},
        }

    def test_channel_author_is_ignored(self):
        rows = comments.thread_rows([self.thread("channel")], "channel", {})
        self.assertEqual(rows, [])

    def test_existing_channel_reply_is_marked(self):
        rows = comments.thread_rows([self.thread("viewer", "channel")], "channel", {})
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["channel_replied"])

    def test_new_question_is_ready_to_reply(self):
        fresh = comments.thread_rows([self.thread("viewer")], "channel", {})
        result = comments.merge_comments({}, fresh, {}, 5)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["ready_to_reply"])
        self.assertTrue(result[0]["reply_text"])
        self.assertFalse(result[0]["replied"])

    def test_stale_analysis_is_refreshed(self):
        previous = {
            "comments": [
                {
                    "comment_id": "c1",
                    "analysis_version": 1,
                    "needs_human": False,
                    "ready_to_reply": True,
                    "reply_text": "Old reply",
                    "text": "Anti UK propaganda.",
                }
            ]
        }
        fresh = comments.thread_rows([self.thread("viewer")], "channel", {})
        analyses = {"c1": comments.heuristic_analysis("Anti UK propaganda.")}
        result = comments.merge_comments(previous, fresh, analyses, 5)
        self.assertEqual(result[0]["intent"], "criticism")
        self.assertTrue(result[0]["needs_human"])
        self.assertFalse(result[0].get("ready_to_reply"))
        self.assertEqual(result[0]["analysis_version"], 2)

    def test_channel_reply_resolves_previous_queue(self):
        previous = {
            "comments": [
                {
                    "comment_id": "c1",
                    "needs_human": True,
                    "replied": False,
                    "text": "Why?",
                }
            ]
        }
        fresh = comments.thread_rows([self.thread("viewer", "channel")], "channel", {})
        result = comments.merge_comments(previous, fresh, {}, 5)
        self.assertTrue(result[0]["replied"])
        self.assertFalse(result[0]["needs_human"])


if __name__ == "__main__":
    unittest.main()
