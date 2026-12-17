import os
import unittest
from unittest import mock

import gemini_client


class ExtractJsonTests(unittest.TestCase):
    def test_fenced_json(self):
        text = '```json\n{"sentiment": "positive"}\n```'
        self.assertEqual(gemini_client.extract_json(text), {"sentiment": "positive"})

    def test_inline_json(self):
        self.assertEqual(
            gemini_client.extract_json('Here: {"ok": true}'),
            {"ok": True},
        )

    def test_invalid_json_returns_none(self):
        self.assertIsNone(gemini_client.extract_json("not json"))

    def test_missing_key_returns_none(self):
        with mock.patch.dict(os.environ, {"GEMINI_API_KEY": ""}):
            self.assertIsNone(gemini_client.generate_json("hello"))


if __name__ == "__main__":
    unittest.main()
