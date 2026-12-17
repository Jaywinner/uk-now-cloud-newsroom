#!/usr/bin/env python3
"""Report whether today's production slot already has videos."""

import json
import os
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend" / "data"


def slot_published(videos, slot, today=None):
    if not slot:
        return False
    today = today or datetime.now(timezone.utc).date().isoformat()
    return any(
        isinstance(video, dict)
        and str(video.get("slot", "")) == str(slot)
        and str(video.get("created_at", "")).startswith(today)
        for video in videos
    )


def load_videos():
    videos = []
    for name in ("videos.json", "video-history.json"):
        try:
            data = json.loads((DATA / name).read_text())
        except (FileNotFoundError, json.JSONDecodeError):
            continue
        if isinstance(data, list):
            videos.extend(data)
    return videos


def main():
    skip = slot_published(load_videos(), os.environ.get("TARGET_SLOT", ""))
    print(f"skip={'true' if skip else 'false'}")


if __name__ == "__main__":
    main()
