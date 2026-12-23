#!/usr/bin/env python3
"""Report whether today's production slot already has videos."""

import json
import os
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend" / "data"


def slot_published(videos, slot, today=None, formats=None):
    if not slot:
        return False
    today = today or datetime.now(timezone.utc).date().isoformat()
    matched = [
        video
        for video in videos
        if isinstance(video, dict)
        and str(video.get("slot", "")) == str(slot)
        and str(video.get("created_at", "")).startswith(today)
    ]
    if formats:
        present = {str(video.get("format", "")) for video in matched}
        return all(fmt in present for fmt in formats)
    return bool(matched)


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
    formats = {
        item.strip()
        for item in os.environ.get("REQUIRED_FORMATS", "").split(",")
        if item.strip()
    }
    skip = slot_published(
        load_videos(),
        os.environ.get("TARGET_SLOT", ""),
        formats=formats or None,
    )
    print(f"skip={'true' if skip else 'false'}")


if __name__ == "__main__":
    main()
