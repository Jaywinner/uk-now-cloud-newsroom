import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
REMOTION_OUT = ROOT / "remotion" / "out"
API_SCOPE = "https://www.googleapis.com/auth/youtube"
TOKEN_URI = "https://oauth2.googleapis.com/token"
CATEGORY_ID = "25"
FPS = 30
CHAPTER_MIN_SECONDS = 10
MAX_TAGS = 30
DISCLAIMER = (
    "AI-assisted production. The script, narration and graphics are generated with AI "
    "assistance. Check the original sources before relying on any detail."
)
STOPWORDS = {
    "about",
    "after",
    "again",
    "against",
    "amid",
    "among",
    "before",
    "being",
    "between",
    "could",
    "from",
    "have",
    "into",
    "more",
    "over",
    "says",
    "story",
    "than",
    "that",
    "their",
    "there",
    "these",
    "they",
    "this",
    "under",
    "what",
    "when",
    "where",
    "which",
    "while",
    "with",
    "would",
}


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


def should_upload(now, interval_hours):
    if interval_hours <= 1:
        return True
    return now.hour % interval_hours == 0


def date_label(now):
    return f"{now.day} {now.strftime('%B %Y')}"


def edition_stamp(now):
    return f"{now.day} {now.strftime('%B %Y')}, {now.strftime('%H:%M')} UTC"


def shorten(text, limit):
    text = " ".join(str(text or "").split())
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0].rstrip(" .,:;—-")
    return f"{cut}…"


def format_timestamp(seconds):
    total = max(0, int(round(seconds)))
    hours, remainder = divmod(total, 3600)
    minutes, secs = divmod(remainder, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def build_chapters(script, timings):
    """Build YouTube chapters from the exact narration segment durations."""
    if not isinstance(timings, dict):
        return []
    segments = timings.get("segments")
    stories = script.get("stories") or []
    if not isinstance(segments, list) or len(segments) != len(stories) + 2:
        return []
    chapters = []
    frame = 0
    for index, segment in enumerate(segments):
        try:
            duration = float(segment.get("duration"))
        except (TypeError, ValueError):
            return []
        if duration <= 0:
            return []
        if index == 0:
            title = "Intro"
        elif index == len(segments) - 1:
            title = "Wrap-up"
        else:
            story_index = segment.get("index")
            if not isinstance(story_index, int) or not 0 <= story_index < len(stories):
                story_index = index - 1
            story = stories[story_index] if story_index < len(stories) else {}
            title = shorten(story.get("headline") or story.get("title") or f"Story {index}", 80)
        chapters.append(
            {
                "seconds": frame / FPS,
                "time": format_timestamp(frame / FPS),
                "title": title or f"Story {index}",
                "duration": duration,
            }
        )
        frame += max(1, round(duration * FPS))

    if len(chapters) < 3:
        return []
    for current, following in zip(chapters, chapters[1:]):
        if following["seconds"] - current["seconds"] < CHAPTER_MIN_SECONDS:
            return []
    if chapters[-1]["duration"] < CHAPTER_MIN_SECONDS:
        return []
    chapters[0]["time"] = "00:00"
    return chapters


def build_title(script, fmt, now, title_override=""):
    stories = script.get("short_clips") if fmt == "vertical" else script.get("stories")
    stories = stories or script.get("stories") or []
    top = ""
    for story in stories:
        top = " ".join((story.get("headline") or story.get("title") or "").split())
        if top:
            break
    if title_override:
        base = " ".join(title_override.split())
    elif fmt == "vertical":
        suffix = f" | {edition_stamp(now)} #Shorts"
        lead_limit = max(20, 100 - len(suffix) - 1)
        lead = shorten(
            script.get("short_title") or top or script.get("title") or "UK NOW Daily News",
            lead_limit,
        )
        base = f"{lead}{suffix}"
    else:
        prefix = "UK News Today: "
        suffix = f" | UK NOW | {edition_stamp(now)}"
        lead_limit = max(20, 100 - len(prefix) - len(suffix) - 1)
        lead = shorten(top or script.get("title") or "UK NOW Daily News", lead_limit)
        base = f"{prefix}{lead}{suffix}"

    if fmt == "vertical":
        suffix = " #Shorts"
        if suffix.lower() not in base.lower():
            base = f"{base[: 100 - len(suffix)].rstrip()}{suffix}"
        return base[:100].rstrip()
    return base[:100].rstrip()


def limit_tags(tags):
    result = []
    seen = set()
    total = 0
    for tag in tags:
        if len(result) >= MAX_TAGS:
            break
        tag = " ".join(str(tag or "").split())[:30]
        key = tag.lower()
        if not tag or key in seen:
            continue
        if total + len(tag) + 1 > 500:
            break
        result.append(tag)
        seen.add(key)
        total += len(tag) + 1
    return result


def build_tags(script, stories, fmt, now):
    tags = [
        "UK news",
        "UK news today",
        "UK headlines",
        "British news",
        "UK NOW",
        "daily news",
        "news",
        "United Kingdom news",
    ]
    if fmt == "vertical":
        tags += ["Shorts", "YouTube Shorts", "UK news Shorts"]
    for story in stories:
        source = (story.get("source_name") or "").strip()
        category = (story.get("category") or "").strip()
        if source:
            tags.append(source)
        if category:
            tags.append(f"UK {category}" if category.lower() != "uk news" else "UK news")
    for story in stories[:3]:
        headline = story.get("headline") or story.get("title") or ""
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", headline):
            if word.lower() not in STOPWORDS:
                tags.append(word)
    tags.append(date_label(now))
    return limit_tags(tags)


def hashtags_for(fmt):
    if fmt == "vertical":
        return "#Shorts #UKNews #UKNOW"
    return "#UKNews #UKNOW #DailyNews"


def build_metadata(script, fmt, privacy, synthetic=True, title_override="", timings=None, now=None):
    now = now or datetime.now(timezone.utc)
    stories = script.get("short_clips") if fmt == "vertical" else script.get("stories")
    stories = stories or script.get("stories") or []
    title = build_title(script, fmt, now, title_override)
    chapters = build_chapters(script, timings) if fmt == "landscape" else []

    lines = []
    intro = (
        (script.get("short_intro") if fmt == "vertical" else script.get("intro")) or ""
    ).strip()
    if intro:
        lines += [intro, ""]
    if fmt == "vertical":
        lines += ["Watch the full UK NOW briefing on the channel.", ""]
    lines += [
        f"UK NOW Daily News for {date_label(now)}. Top UK news, headlines and analysis.",
        "",
    ]
    if chapters:
        lines += ["Chapters:"] + [f"{chapter['time']} {chapter['title']}" for chapter in chapters]
        lines.append("")
    if stories:
        lines.append("In this edition:")
        for story in stories:
            headline = (story.get("headline") or story.get("title") or "").strip()
            source = (story.get("source_name") or "").strip()
            if not headline:
                continue
            lines.append(f"- {headline}" + (f" ({source})" if source else ""))
            why = (story.get("why_it_matters") or "").strip()
            if why:
                lines.append(f"  {why}")
            for point in (story.get("points") or [])[:2]:
                point = " ".join(str(point).split())
                if point:
                    lines.append(f"  - {point}")
        lines.append("")

    lines += ["Sources:"]
    for story in stories:
        url = (story.get("source_url") or "").strip()
        if url:
            lines.append(url)
    caveats = []
    for story in stories:
        caveat = (story.get("caveat") or "").strip()
        if caveat and caveat not in caveats:
            caveats.append(caveat)
    if caveats:
        lines += ["", "Editorial notes:"] + [f"- {note}" for note in caveats[:4]]
    lines += ["", DISCLAIMER]

    hashtag_line = hashtags_for(fmt)
    limit = 5000 - len(hashtag_line) - 2
    description = "\n".join(lines).strip()
    if len(description) > limit:
        description = description[:limit].rstrip()
    description = f"{description}\n\n{hashtag_line}"

    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": build_tags(script, stories, fmt, now),
            "categoryId": CATEGORY_ID,
            "defaultLanguage": "en-GB",
            "defaultAudioLanguage": "en-GB",
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": False,
            "containsSyntheticMedia": synthetic,
        },
    }


def get_service():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials(
        token=None,
        refresh_token=env("YOUTUBE_REFRESH_TOKEN"),
        token_uri=TOKEN_URI,
        client_id=env("YOUTUBE_CLIENT_ID"),
        client_secret=env("YOUTUBE_CLIENT_SECRET"),
        scopes=[API_SCOPE],
    )
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def upload_video(youtube, path, metadata):
    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(str(path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(
        part="snippet,status",
        body=metadata,
        media_body=media,
        notifySubscribers=False,
    )
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  upload {int(status.progress() * 100)}%")
    return response


def playlist_title(now):
    return f"UK NOW Daily | {date_label(now)}"


def playlist_description(now):
    return (
        f"Every UK NOW news edition published on {date_label(now)}. "
        "The playlist includes the full landscape bulletin and the vertical Short. "
        f"{DISCLAIMER}"
    )


def find_playlist(youtube, title):
    request = youtube.playlists().list(part="snippet", mine=True, maxResults=50)
    while request:
        response = request.execute()
        for item in response.get("items") or []:
            if (item.get("snippet") or {}).get("title") == title:
                return item.get("id")
        request = youtube.playlists().list_next(request, response)
    return None


def ensure_daily_playlist(youtube, now, privacy):
    title = playlist_title(now)
    existing = find_playlist(youtube, title)
    if existing:
        return existing
    body = {
        "snippet": {"title": title, "description": playlist_description(now)},
        "status": {"privacyStatus": privacy},
    }
    response = youtube.playlists().insert(part="snippet,status", body=body).execute()
    return response["id"]


def add_video_to_playlist(youtube, playlist_id, video_id):
    existing = (
        youtube.playlistItems()
        .list(part="id", playlistId=playlist_id, videoId=video_id, maxResults=1)
        .execute()
    )
    if existing.get("items"):
        return False
    body = {
        "snippet": {
            "playlistId": playlist_id,
            "resourceId": {"kind": "youtube#video", "videoId": video_id},
        }
    }
    youtube.playlistItems().insert(part="snippet", body=body).execute()
    return True


def load_timings(fmt):
    path = ROOT / "remotion" / "public" / f"narration-timings-{fmt}.json"
    try:
        return json.loads(path.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def metadata_url_for(video_url):
    match = re.search(r"/uk-now-(?:landscape|vertical)-(\d+)\.mp4(?:\?|$)", video_url or "")
    if not match:
        return ""
    base = video_url.split("?", 1)[0].rsplit("/", 1)[0]
    return f"{base}/uk-now-metadata-{match.group(1)}.json"


def download_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "UKNOWNewsroomBot/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.load(response)


def parse_datetime(value):
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def download_video(url, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "UKNOWNewsroomBot/1.0"})
    with urllib.request.urlopen(request, timeout=120) as response, target.open("wb") as handle:
        while True:
            block = response.read(1024 * 1024)
            if not block:
                break
            handle.write(block)
    print(f"Downloaded {url} -> {target}")


def main():
    client_id = env("YOUTUBE_CLIENT_ID")
    client_secret = env("YOUTUBE_CLIENT_SECRET")
    refresh_token = env("YOUTUBE_REFRESH_TOKEN")
    if not (client_id and client_secret and refresh_token):
        print(
            "YouTube upload skipped: set YOUTUBE_CLIENT_ID, "
            "YOUTUBE_CLIENT_SECRET and YOUTUBE_REFRESH_TOKEN"
        )
        return

    now = datetime.now(timezone.utc)
    manual = os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch"
    hours_raw = env("YOUTUBE_UPLOAD_HOURS", "6,18")
    if hours_raw == "*":
        hours = set()
    else:
        hours = {int(item) for item in hours_raw.split(",") if item.strip().isdigit()}
    if hours:
        if not manual and now.hour not in hours:
            print(f"YouTube upload skipped: UTC hour {now.hour} is not in {sorted(hours)}")
            return
    else:
        try:
            interval = int(env("YOUTUBE_UPLOAD_EVERY_HOURS", "2") or "2")
        except ValueError:
            interval = 2
        if not manual and not should_upload(now, interval):
            print(f"YouTube upload skipped: UTC hour {now.hour} is not divisible by {interval}")
            return

    privacy = env("YOUTUBE_PRIVACY_STATUS", "private").lower()
    if privacy not in {"private", "unlisted", "public"}:
        privacy = "private"
    synthetic = env("YOUTUBE_SYNTHETIC_MEDIA", "true").lower() not in {"0", "false", "no"}
    playlist_enabled = env("YOUTUBE_PLAYLIST_ENABLED", "true").lower() not in {"0", "false", "no"}
    playlist_privacy = env("YOUTUBE_PLAYLIST_PRIVACY", "public").lower()
    if playlist_privacy not in {"private", "unlisted", "public"}:
        playlist_privacy = "public"
    title_override = env("YOUTUBE_TITLE")
    video_url = env("YOUTUBE_VIDEO_URL")
    forced_format = env("YOUTUBE_FORMAT").lower()
    if forced_format not in {"landscape", "vertical"}:
        forced_format = ""

    if video_url:
        target_format = forced_format or "landscape"
        path = REMOTION_OUT / f"uk-now-{target_format}.mp4"
        try:
            download_video(video_url, path)
        except Exception as ex:
            print(f"::warning::YouTube upload skipped: cannot download {video_url} ({ex})")
            return
        formats = [target_format]
    else:
        formats = [forced_format] if forced_format else [
            item.strip().lower()
            for item in env("YOUTUBE_UPLOAD_FORMATS", "landscape,vertical").split(",")
            if item.strip()
        ]
    formats = list(dict.fromkeys(item for item in formats if item in {"landscape", "vertical"}))
    if not formats:
        print("YouTube upload skipped: no valid formats")
        return

    sidecar = {}
    if video_url:
        metadata_url = env("YOUTUBE_METADATA_URL") or metadata_url_for(video_url)
        if metadata_url:
            try:
                sidecar = download_json(metadata_url)
                print(f"Loaded archive metadata: {metadata_url}")
            except Exception as ex:
                print(f"::warning::Archive metadata unavailable: {metadata_url} ({ex})")
        else:
            print("::warning::No archive metadata sidecar; using current script and no chapters")

    timings_by_format = sidecar.get("timings") if isinstance(sidecar, dict) else {}
    if not isinstance(timings_by_format, dict):
        timings_by_format = {}
    edition_now = parse_datetime(sidecar.get("created_at")) if isinstance(sidecar, dict) else None
    metadata_now = edition_now or now
    playlist_now = edition_now or now

    try:
        if isinstance(sidecar, dict) and isinstance(sidecar.get("script"), dict):
            script = sidecar["script"]
        else:
            script = json.loads((OUT / "script.json").read_text())
    except (FileNotFoundError, json.JSONDecodeError) as ex:
        if video_url:
            script = {"title": title_override or "UK NOW", "stories": [], "short_clips": []}
        else:
            print(f"YouTube upload skipped: cannot read script.json ({ex})")
            return

    try:
        youtube = get_service()
    except Exception as ex:
        print(f"::warning::YouTube authentication failed: {ex}")
        return

    results = {}
    daily_playlist_id = None
    playlist_error = None
    for fmt in formats:
        path = REMOTION_OUT / f"uk-now-{fmt}.mp4"
        if not path.exists():
            print(f"::warning::YouTube upload skipped: {path} is missing")
            continue
        timings = timings_by_format.get(fmt) if video_url else load_timings(fmt)
        metadata = build_metadata(
            script,
            fmt,
            privacy,
            synthetic,
            title_override,
            timings=timings,
            now=metadata_now,
        )
        try:
            video = upload_video(youtube, path, metadata)
        except Exception as ex:
            message = str(ex)
            if "quotaExceeded" in message or "quota" in message.lower():
                print(f"::warning::YouTube quota exceeded; {fmt} was not uploaded")
            else:
                print(f"::warning::YouTube upload failed for {fmt}: {ex}")
            continue
        url = f"https://youtu.be/{video['id']}"
        result = {"id": video["id"], "url": url, "privacy": privacy}
        if playlist_enabled and not playlist_error:
            try:
                if daily_playlist_id is None:
                    daily_playlist_id = ensure_daily_playlist(
                        youtube, playlist_now, playlist_privacy
                    )
                added = add_video_to_playlist(youtube, daily_playlist_id, video["id"])
                result.update(
                    {
                        "playlist_id": daily_playlist_id,
                        "playlist_title": playlist_title(playlist_now),
                        "playlist_url": f"https://www.youtube.com/playlist?list={daily_playlist_id}",
                        "playlist_added": added,
                    }
                )
            except Exception as ex:
                playlist_error = str(ex)
                result["playlist_error"] = playlist_error
                print(
                    f"::warning::YouTube playlist unavailable for {fmt}: {ex}. "
                    "Re-authorise with the .../auth/youtube scope to enable daily playlists."
                )
        results[fmt] = result
        print(f"YouTube uploaded {fmt}: {url} ({privacy})")
        if result.get("playlist_url"):
            print(f"YouTube playlist: {result['playlist_url']}")

    if results:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "youtube.json").write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results))


if __name__ == "__main__":
    main()
