import json
import os
import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "apply_approval.py"


class ApplyApprovalTest(unittest.TestCase):
    def run_script(self, title, body, videos):
        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "videos.json"
            path.write_text(json.dumps(videos))
            env = {
                **os.environ,
                "ISSUE_TITLE": title,
                "ISSUE_BODY": body,
                "VIDEOS_PATH": str(path),
            }
            result = subprocess.run(
                ["python3", str(SCRIPT)], env=env, capture_output=True, text=True
            )
            return result, json.loads(path.read_text())

    def test_approve(self):
        result, videos = self.run_script(
            "Approve vid-1",
            "Decision: approved\nVideo: vid-1\n\nNote: looks good",
            [{"id": "vid-1", "status": "pending"}],
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(videos[0]["status"], "approved")
        self.assertEqual(videos[0]["decision_note"], "looks good")

    def test_reject(self):
        result, videos = self.run_script(
            "Reject vid-1",
            "Note: wrong clip",
            [{"id": "vid-1", "status": "pending"}],
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(videos[0]["status"], "rejected")

    def test_unknown_id_is_rejected(self):
        result, videos = self.run_script(
            "Approve nope", "", [{"id": "vid-1", "status": "pending"}]
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(videos[0]["status"], "pending")


if __name__ == "__main__":
    unittest.main()
