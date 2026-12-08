import json
import os
import pathlib
import re
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
VIDEOS = pathlib.Path(
    os.environ.get("VIDEOS_PATH", str(ROOT / "frontend" / "data" / "videos.json"))
)


def main():
    title = os.environ.get("ISSUE_TITLE", "").strip()
    body = os.environ.get("ISSUE_BODY", "") or ""
    match = re.match(r"^(Approve|Reject)\s+(.+)$", title, re.I)
    if not match:
        raise SystemExit("Issue title must start with 'Approve ' or 'Reject '")

    decision = "approved" if match.group(1).lower() == "approve" else "rejected"
    video_id = match.group(2).strip()

    try:
        videos = json.loads(VIDEOS.read_text())
    except (FileNotFoundError, json.JSONDecodeError) as ex:
        raise SystemExit(f"Could not read {VIDEOS}: {ex}")

    video = next((item for item in videos if item.get("id") == video_id), None)
    if not video:
        raise SystemExit(f"Unknown video id: {video_id}")

    note_match = re.search(r"^\s*Note:\s*(.*)$", body, re.I | re.M)
    video["status"] = decision
    video["decided_at"] = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    video["decision_note"] = note_match.group(1).strip() if note_match else ""

    VIDEOS.write_text(json.dumps(videos, indent=2, ensure_ascii=False) + "\n")
    print(f"{video_id}: {decision}")


if __name__ == "__main__":
    main()
