import json
import os
import pathlib
from datetime import datetime, timezone

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
DATA = ROOT / "frontend" / "data"


def read_json(path, default):
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def main():
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip("/")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    if not repo:
        raise SystemExit("GITHUB_REPOSITORY is required")

    script = read_json(OUT / "script.json", {})
    stories = read_json(OUT / "stories.json", [])
    youtube = read_json(OUT / "youtube.json", {})
    title = script.get("title") or "UK NOW Daily News"
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    base = f"https://github.com/{repo}/releases/download/latest"

    videos = [
        {
            "id": f"uk-now-{fmt}-{run_id}",
            "title": title,
            "format": fmt,
            "status": "pending",
            "created_at": created,
            "media_url": f"{base}/{filename}?v={run_id}",
            "youtube_url": (youtube.get(fmt) or {}).get("url", ""),
            "source_summary": "AI-generated draft; review sources and footage before publication.",
        }
        for fmt, filename in (
            ("landscape", "uk-now-landscape.mp4"),
            ("vertical", "uk-now-vertical.mp4"),
        )
    ]

    DATA.mkdir(parents=True, exist_ok=True)
    (DATA / "stories.json").write_text(
        json.dumps(stories, indent=2, ensure_ascii=False) + "\n"
    )
    (DATA / "videos.json").write_text(
        json.dumps(videos, indent=2, ensure_ascii=False) + "\n"
    )
    print(f"Wrote {len(stories)} stories and {len(videos)} videos for {repo}")


if __name__ == "__main__":
    main()
