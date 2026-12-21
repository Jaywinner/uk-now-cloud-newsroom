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


def edition_title(title, fmt, created, short_title=""):
    try:
        when = datetime.fromisoformat(created)
        stamp = f"{when.day} {when.strftime('%B %Y')}, {when.strftime('%H:%M')} UTC"
    except ValueError:
        stamp = created
    label = "Short" if fmt == "vertical" else "Landscape"
    headline = (short_title or title) if fmt == "vertical" else title
    return f"{headline} · {label} · {stamp}"


def canonical_url(value):
    raw = str(value or "").strip()
    if not raw:
        return ""
    from urllib.parse import urlparse
    parsed = urlparse(raw)
    host = parsed.netloc.lower().removeprefix("www.")
    path = parsed.path.rstrip("/")
    return f"{host}{path}".lower()


def story_key(story):
    return canonical_url(story.get("source_url") or story.get("url")) or " ".join(
        str(story.get("headline") or story.get("title") or "").lower().split()
    )


def published_story_rows(script, formats):
    produced = {fmt for fmt, _ in formats}
    rows = []
    if "landscape" in produced:
        rows.extend(script.get("stories") or [])
    if "vertical" in produced:
        clips = script.get("short_clips") or []
        rows.extend(clips or (script.get("stories") or []))
    return rows


def available_formats(root):
    formats = (
        ("landscape", "uk-now-landscape.mp4"),
        ("vertical", "uk-now-vertical.mp4"),
    )
    return [
        (fmt, filename)
        for fmt, filename in formats
        if (root / "remotion" / "out" / filename).exists()
    ]


def main():
    repo = os.environ.get("GITHUB_REPOSITORY", "").strip("/")
    run_id = os.environ.get("GITHUB_RUN_ID", "local")
    if not repo:
        raise SystemExit("GITHUB_REPOSITORY is required")

    script = read_json(OUT / "script.json", {})
    stories = read_json(OUT / "stories.json", [])
    youtube = read_json(OUT / "youtube.json", {})
    title = script.get("title") or "UK NOW Daily News"
    short_title = script.get("short_title") or ""
    created = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    base = f"https://github.com/{repo}/releases/download/latest"
    archive_base = f"https://github.com/{repo}/releases/download/archive"
    formats = available_formats(ROOT)
    if not formats:
        raise SystemExit("No rendered videos found")

    videos = []
    entries = []
    for fmt, filename in formats:
        yt = youtube.get(fmt) or {}
        common = {
            "id": f"uk-now-{fmt}-{run_id}",
            "title": edition_title(title, fmt, created, short_title=short_title),
            "format": fmt,
            "slot": os.environ.get("UKNOW_EDITION_HOUR", ""),
            "status": "pending",
            "created_at": created,
            "youtube_url": yt.get("url", ""),
            "youtube_id": yt.get("id", ""),
            "youtube_title": yt.get("title", ""),
            "youtube_privacy": yt.get("privacy", ""),
            "youtube_thumbnail_url": yt.get("thumbnail_url", ""),
            "youtube_playlist_url": yt.get("playlist_url", ""),
            "youtube_playlist_title": yt.get("playlist_title", ""),
            "youtube_series_playlist_url": yt.get("series_playlist_url", ""),
            "youtube_shorts_playlist_url": yt.get("shorts_playlist_url", ""),
            "youtube_captions": bool(yt.get("captions_uploaded")),
            "metadata_url": f"{archive_base}/uk-now-metadata-{run_id}.json",
            "source_summary": "AI-generated draft; review sources and footage before publication.",
        }
        videos.append({**common, "media_url": f"{base}/{filename}?v={run_id}"})
        entries.append(
            {
                **common,
                "media_url": f"{archive_base}/uk-now-{fmt}-{run_id}.mp4",
            }
        )

    DATA.mkdir(parents=True, exist_ok=True)
    produced = {fmt for fmt, _ in formats}
    current_path = DATA / "videos.json"
    current = read_json(current_path, [])
    if isinstance(current, list):
        current_ids = {video["id"] for video in videos}
        videos.extend(
            video
            for video in current
            if video.get("format") not in produced and video.get("id") not in current_ids
        )
    history_path = DATA / "video-history.json"
    history = read_json(history_path, [])
    if not isinstance(history, list):
        history = []
    new_ids = {entry["id"] for entry in entries}
    history = entries + [item for item in history if item.get("id") not in new_ids]
    history = history[:500]

    public_stories = [
        {
            "id": story.get("id", ""),
            "title": story.get("title", ""),
            "source": story.get("source", ""),
            "url": story.get("url", ""),
            "published_at": story.get("published_at", ""),
            "category": story.get("category", "UK News"),
        }
        for story in stories
    ]
    (DATA / "stories.json").write_text(
        json.dumps(public_stories, indent=2, ensure_ascii=False) + "\n"
    )
    (DATA / "videos.json").write_text(
        json.dumps(videos, indent=2, ensure_ascii=False) + "\n"
    )
    (DATA / "video-history.json").write_text(
        json.dumps(history, indent=2, ensure_ascii=False) + "\n"
    )

    covered_path = DATA / "covered-stories.json"
    covered = read_json(covered_path, [])
    if not isinstance(covered, list):
        covered = []
    existing = {item.get("key") for item in covered if isinstance(item, dict)}
    fresh = []
    for story in published_story_rows(script, formats):
        if not isinstance(story, dict):
            continue
        key = story_key(story)
        headline = " ".join(
            str(story.get("headline") or story.get("title") or "").split()
        )
        if not key or key in existing:
            continue
        existing.add(key)
        fresh.append(
            {
                "key": key,
                "url": canonical_url(story.get("source_url") or story.get("url")),
                "headline": headline,
                "run_id": run_id,
                "created_at": created,
            }
        )
    covered = fresh + covered
    covered = covered[:1200]
    covered_path.write_text(
        json.dumps(covered, indent=2, ensure_ascii=False) + "\n"
    )
    print(
        f"Wrote {len(public_stories)} stories, {len(videos)} videos "
        f"and {len(history)} history entries for {repo}"
    )


if __name__ == "__main__":
    main()
