import json
import os
import re
import textwrap
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
REMOTION_OUT = ROOT / "remotion" / "out"
GROWTH_BRIEF = ROOT / "frontend" / "data" / "growth-brief.json"
API_SCOPE = (
    os.environ.get("YOUTUBE_OAUTH_SCOPE") or "https://www.googleapis.com/auth/youtube"
).strip()
TOKEN_URI = "https://oauth2.googleapis.com/token"
CATEGORY_ID = "25"
FPS = 30
CHAPTER_MIN_SECONDS = 10
MAX_TAGS = 30
DEFAULT_LOCATION = "United Kingdom"
DEFAULT_SEARCH_TERMS = [
    "UK news",
    "UK news today",
    "UK headlines",
    "British news",
    "UK news explained",
    "UK politics",
    "UK economy",
    "UK sport",
]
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


def bool_value(value, default=True):
    text = str(value or "").strip().lower()
    if not text:
        return default
    return text not in {"0", "false", "no", "off"}


def env_bool(name, default=True):
    return bool_value(os.environ.get(name), default)


def load_growth_brief():
    try:
        data = json.loads(GROWTH_BRIEF.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def resolve_privacy(value, policy=None):
    policy = policy or {}
    candidate = str(value or policy.get("privacy_status") or "public").strip().lower()
    return candidate if candidate in {"private", "unlisted", "public"} else "public"


def resolve_location(value, policy=None):
    policy = policy or {}
    return str(value or policy.get("location") or DEFAULT_LOCATION).strip()


def unique_terms(*groups, limit=30):
    terms = []
    seen = set()
    for group in groups:
        for term in group or []:
            clean = " ".join(str(term or "").split()).strip(" ,.;:-")
            key = clean.lower()
            if clean and key not in seen:
                seen.add(key)
                terms.append(clean)
            if len(terms) >= limit:
                return terms
    return terms


def should_upload(now, interval_hours):
    if interval_hours <= 1:
        return True
    return now.hour % interval_hours == 0


DEFAULT_LANDSCAPE_HOURS = "6,18"
DEFAULT_SHORTS_HOURS = "6,12,18"


def parse_hours(value):
    raw = str(value or "").strip()
    if raw == "*":
        return None
    return {int(item) for item in raw.split(",") if item.strip().isdigit()}


def format_upload_hours(fmt):
    if fmt == "vertical":
        return env("YOUTUBE_SHORTS_UPLOAD_HOURS", DEFAULT_SHORTS_HOURS)
    return env(
        "YOUTUBE_LANDSCAPE_UPLOAD_HOURS",
        env("YOUTUBE_UPLOAD_HOURS", DEFAULT_LANDSCAPE_HOURS),
    )


def format_due(fmt, now, manual=False):
    if manual:
        return True
    edition_hour = env("UKNOW_EDITION_HOUR")
    if edition_hour.isdigit():
        now = now.replace(hour=int(edition_hour) % 24)
    hours = parse_hours(format_upload_hours(fmt))
    if hours:
        # A run that starts on time can finish after the hour boundary; keep it
        # inside the same upload window instead of silently skipping the video.
        return now.hour in hours or (now.hour - 1) in hours
    try:
        interval = int(env("YOUTUBE_UPLOAD_EVERY_HOURS", "2") or "2")
    except ValueError:
        interval = 2
    return should_upload(now, interval)


def format_enabled(name, fmt, default):
    suffix = "SHORTS" if fmt == "vertical" else "LANDSCAPE"
    specific = os.environ.get(f"YOUTUBE_{suffix}_{name}")
    if specific is not None:
        return bool_value(specific, default)
    global_name = f"YOUTUBE_{name}"
    if global_name in os.environ:
        return bool_value(os.environ.get(global_name), default)
    return default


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


def srt_timestamp(seconds):
    total_ms = max(0, int(round(float(seconds) * 1000)))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{millis:03d}"


def caption_cues(text):
    """Split narration into short, mobile-readable caption cues."""
    sentences = [
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", " ".join(str(text or "").split()))
        if part.strip()
    ]
    cues = []
    for sentence in sentences:
        lines = textwrap.wrap(sentence, width=42, break_long_words=False)
        for index in range(0, len(lines), 2):
            cue = "\n".join(lines[index : index + 2]).strip()
            if cue:
                cues.append(cue)
    return cues


def narration_parts(script):
    stories = script.get("stories") or []
    return [script.get("intro") or ""] + [
        story.get("narration") or "" for story in stories
    ] + [script.get("outro") or ""]


def build_captions(script, timings):
    """Build an SRT from the exact narration segment durations."""
    if not isinstance(timings, dict):
        return ""
    segments = timings.get("segments")
    if not isinstance(segments, list):
        return ""
    timing_texts = [str(segment.get("text") or "") for segment in segments]
    if all(timing_texts):
        parts = timing_texts
    else:
        parts = narration_parts(script)
        if len(segments) != len(parts):
            return ""
    entries = []
    cursor = 0.0
    number = 1
    for text, segment in zip(parts, segments):
        try:
            duration = float(segment.get("duration"))
        except (TypeError, ValueError):
            return ""
        if duration <= 0:
            return ""
        cues = caption_cues(text)
        if not cues:
            cursor += duration
            continue
        weights = [max(1, len(cue.replace("\n", " "))) for cue in cues]
        total_weight = sum(weights)
        cue_cursor = cursor
        for cue, weight in zip(cues, weights):
            cue_duration = duration * weight / total_weight
            entries.append(
                f"{number}\n{srt_timestamp(cue_cursor)} --> "
                f"{srt_timestamp(cue_cursor + cue_duration)}\n{cue}"
            )
            number += 1
            cue_cursor += cue_duration
        cursor += duration
    return "\n\n".join(entries) + ("\n" if entries else "")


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
            script.get("short_youtube_title")
            or script.get("youtube_title")
            or script.get("short_title")
            or top
            or script.get("title")
            or "UK NOW Daily News",
            lead_limit,
        )
        base = f"{lead}{suffix}"
    elif script.get("youtube_title"):
        suffix = f" | UK NOW | {edition_stamp(now)}"
        lead_limit = max(20, 100 - len(suffix) - 1)
        lead = shorten(script["youtube_title"], lead_limit)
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


def build_tags(script, stories, fmt, now, trend_terms=None, search_terms=None):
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
    tags.extend(search_terms or [])
    if fmt == "vertical":
        tags += ["Shorts", "YouTube Shorts", "UK news Shorts"]
    sport_text = " ".join(
        f"{story.get('headline') or ''} {story.get('title') or ''}"
        for story in stories
        if (story.get("category") or "").lower() == "sport"
    ).lower()
    if sport_text:
        tags += ["UK sport", "sport news"]
        if any(
            term in sport_text
            for term in ("football", "premier league", "arsenal", "united", "city", "villa")
        ):
            tags += ["football news", "Premier League"]
        if "cricket" in sport_text:
            tags += ["cricket news"]
        if "rugby" in sport_text:
            tags += ["rugby news"]
        if any(term in sport_text for term in ("f1", "formula one")):
            tags += ["F1 news"]
        if "boxing" in sport_text:
            tags += ["boxing news"]
    tags.extend(trend_terms or [])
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


def hashtags_for(fmt, stories=None, growth_hashtags=None):
    mandatory = ["#Shorts"] if fmt == "vertical" else []
    mandatory += ["#UKNews", "#UKNOW"]
    category_tags = []
    categories = {
        (story.get("category") or "").strip().replace(" ", "")
        for story in (stories or [])
        if (story.get("category") or "").strip()
    }
    for category in sorted(categories):
        if category.lower() not in {"uknews", "news"}:
            category_tags.append(f"#{category}")
            break
    tags = unique_terms(
        mandatory,
        growth_hashtags or [],
        category_tags,
        ["#BritishNews", "#News"],
        limit=10,
    )
    return " ".join(tags[:5])


def build_metadata(
    script,
    fmt,
    privacy,
    synthetic=True,
    title_override="",
    timings=None,
    now=None,
    trend_terms=None,
    location=DEFAULT_LOCATION,
    made_for_kids=False,
    embeddable=True,
    license_type="youtube",
    public_stats=True,
    publish_at="",
    search_terms=None,
    promotion=None,
    growth_hashtags=None,
    category_id=CATEGORY_ID,
    default_language="en-GB",
    default_audio_language="en-GB",
):
    now = now or datetime.now(timezone.utc)
    stories = script.get("short_clips") if fmt == "vertical" else script.get("stories")
    stories = stories or script.get("stories") or []
    promotion = promotion or {}
    search_terms = unique_terms(
        search_terms or [],
        script.get("search_terms") or [],
        DEFAULT_SEARCH_TERMS,
        limit=18,
    )
    title = build_title(script, fmt, now, title_override)
    chapters = build_chapters(script, timings) if fmt == "landscape" else []

    lines = []
    intro = (
        (script.get("short_intro") if fmt == "vertical" else script.get("intro")) or ""
    ).strip()
    hook = (script.get("short_hook") if fmt == "vertical" else script.get("hook")) or ""
    if hook and hook.lower() not in intro.lower():
        lines += [hook.strip(), ""]
    if intro:
        lines += [intro, ""]
    if fmt == "vertical":
        lines += ["Watch the full UK NOW briefing on the channel.", ""]
    lines += [
        f"UK NOW Daily News for {date_label(now)}. Top UK news, headlines and analysis.",
        f"Location: {location or DEFAULT_LOCATION}.",
        "",
    ]
    promo_intro = str(promotion.get("description_intro") or "").strip()
    if promo_intro:
        lines += [promo_intro, ""]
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

    comment_question = (script.get("comment_question") or "").strip()
    if comment_question:
        lines += [comment_question, ""]
    channel_cta = str(promotion.get("channel_cta") or "").strip()
    lines += [
        channel_cta
        or "Follow UK NOW for the daily UK briefings. Which story should we follow next? Tell us in the comments."
    ]
    channel_url = env("YOUTUBE_CHANNEL_URL") or str(promotion.get("channel_url") or "").strip()
    if channel_url:
        lines.append(channel_url)
    lines.append("")

    if search_terms:
        lines += [
            "More UK coverage: " + ", ".join(search_terms[:8]) + ".",
            "",
        ]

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

    hashtag_line = hashtags_for(fmt, stories, growth_hashtags)
    limit = 5000 - len(hashtag_line) - 2
    description = "\n".join(lines).strip()
    if len(description) > limit:
        description = description[:limit].rstrip()
    description = f"{description}\n\n{hashtag_line}"

    status = {
        "privacyStatus": privacy,
        "selfDeclaredMadeForKids": bool(made_for_kids),
        "containsSyntheticMedia": synthetic,
        "embeddable": bool(embeddable),
        "license": license_type if license_type in {"youtube", "creativeCommon"} else "youtube",
        "publicStatsViewable": bool(public_stats),
    }
    if publish_at:
        status["publishAt"] = publish_at

    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": build_tags(
                script,
                stories,
                fmt,
                now,
                trend_terms=trend_terms,
                search_terms=search_terms,
            ),
            "categoryId": category_id,
            "defaultLanguage": default_language,
            "defaultAudioLanguage": default_audio_language,
        },
        "status": status,
        "recordingDetails": {
            "recordingDate": now.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")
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


def upload_video(youtube, path, metadata, notify_subscribers=True):
    from googleapiclient.http import MediaFileUpload

    media = MediaFileUpload(str(path), mimetype="video/mp4", resumable=True)
    request = youtube.videos().insert(
        part="snippet,status,recordingDetails",
        body=metadata,
        media_body=media,
        notifySubscribers=notify_subscribers,
    )
    response = None
    while response is None:
        status, response = request.next_chunk()
        if status:
            print(f"  upload {int(status.progress() * 100)}%")
    return response


def thumbnail_path(fmt):
    for suffix in (".jpg", ".jpeg", ".png"):
        path = REMOTION_OUT / f"uk-now-thumbnail-{fmt}{suffix}"
        if path.exists():
            return path
    return None


def set_thumbnail(youtube, video_id, fmt):
    from googleapiclient.http import MediaFileUpload

    path = thumbnail_path(fmt)
    if not path:
        return "", f"missing thumbnail for {fmt}"
    mime = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    media = MediaFileUpload(str(path), mimetype=mime, resumable=False)
    response = youtube.thumbnails().set(videoId=video_id, media_body=media).execute()
    items = response.get("items") or []
    thumbnails = (items[0] if items else {}).get("thumbnails") or {}
    for key in ("maxres", "standard", "high", "medium", "default"):
        url = (thumbnails.get(key) or {}).get("url")
        if url:
            return url, ""
    return "", ""


def upload_captions(youtube, video_id, fmt, script, timings):
    from googleapiclient.http import MediaFileUpload

    srt = build_captions(script, timings)
    if not srt:
        return False, "no narration timings"
    path = REMOTION_OUT / f"uk-now-captions-{fmt}.srt"
    path.write_text(srt, encoding="utf-8")
    media = MediaFileUpload(str(path), mimetype="application/octet-stream", resumable=False)
    youtube.captions().insert(
        part="snippet",
        body={
            "snippet": {
                "videoId": video_id,
                "language": "en-GB",
                "name": "English (UK)",
                "isDraft": False,
            }
        },
        media_body=media,
    ).execute()
    return True, ""


def first_comment_text(script, fmt, promotion=None):
    stories = script.get("short_clips") if fmt == "vertical" else script.get("stories")
    stories = stories or script.get("stories") or []
    headline = ""
    if stories:
        headline = " ".join(
            (stories[0].get("headline") or stories[0].get("title") or "").split()
        )
    question = (script.get("comment_question") or "").strip()
    if not question:
        question = "Which story should UK NOW follow next? Tell us in the comments."
        if headline:
            question = f"What should UK NOW follow next after “{headline}”? Tell us below."
    promotion = promotion or {}
    cta = str(promotion.get("channel_cta") or promotion.get("pinned_comment") or "").strip()
    if not cta:
        cta = "Follow UK NOW for the daily UK briefings."
    return f"{question}\n\n{cta}"


def add_first_comment(youtube, video_id, script, fmt, promotion=None):
    youtube.commentThreads().insert(
        part="snippet",
        body={
            "snippet": {
                "videoId": video_id,
                "topLevelComment": {
                    "snippet": {"textOriginal": first_comment_text(script, fmt, promotion)}
                },
            }
        },
    ).execute()


def trending_news_terms(youtube, region="GB"):
    response = (
        youtube.videos()
        .list(
            part="snippet",
            chart="mostPopular",
            regionCode=region,
            videoCategoryId=CATEGORY_ID,
            maxResults=10,
        )
        .execute()
    )
    terms = []
    for item in response.get("items") or []:
        title = ((item.get("snippet") or {}).get("title") or "").strip()
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", title):
            if word.lower() not in STOPWORDS:
                terms.append(word)
    return limit_tags(terms)[:8]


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


def ensure_playlist(youtube, title, description, privacy):
    existing = find_playlist(youtube, title)
    if existing:
        return existing
    body = {
        "snippet": {"title": title, "description": description},
        "status": {"privacyStatus": privacy},
    }
    response = youtube.playlists().insert(part="snippet,status", body=body).execute()
    return response["id"]


def ensure_daily_playlist(youtube, now, privacy):
    return ensure_playlist(
        youtube, playlist_title(now), playlist_description(now), privacy
    )


def series_playlist_title():
    return env("YOUTUBE_SERIES_PLAYLIST_TITLE", "UK NOW | UK News Explained")


def series_playlist_description():
    return (
        "The full UK NOW news library: clear, calm explainers on the UK stories that matter. "
        "New briefings throughout the day. Follow UK NOW for the next UK briefing."
    )


def shorts_playlist_title():
    return env("YOUTUBE_SHORTS_PLAYLIST_TITLE", "UK NOW Shorts")


def shorts_playlist_description():
    return (
        "The fastest UK NOW headlines, in 60 seconds or less. "
        "New UK news Shorts throughout the day. Follow UK NOW for the next briefing."
    )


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

    growth_brief = load_growth_brief()
    upload_policy = growth_brief.get("upload_policy") or {}
    discovery = growth_brief.get("discovery") or {}
    promotion = growth_brief.get("promotion") or {}

    privacy = resolve_privacy(env("YOUTUBE_PRIVACY_STATUS"), upload_policy)
    synthetic = env_bool("YOUTUBE_SYNTHETIC_MEDIA", True)
    playlist_enabled = env_bool("YOUTUBE_PLAYLIST_ENABLED", True)
    playlist_privacy = (
        env("YOUTUBE_PLAYLIST_PRIVACY")
        or str(upload_policy.get("playlist_privacy") or "public")
    ).lower()
    if playlist_privacy not in {"private", "unlisted", "public"}:
        playlist_privacy = "public"
    shorts_playlist_enabled = env_bool("YOUTUBE_SHORTS_PLAYLIST_ENABLED", True)
    trends_enabled = env_bool("YOUTUBE_TRENDS_ENABLED", True)
    notify_subscribers = env_bool(
        "YOUTUBE_NOTIFY_SUBSCRIBERS", bool(upload_policy.get("notify_subscribers", True))
    )
    made_for_kids = env_bool(
        "YOUTUBE_MADE_FOR_KIDS", bool(upload_policy.get("made_for_kids", False))
    )
    embeddable = env_bool("YOUTUBE_EMBEDDABLE", bool(upload_policy.get("embeddable", True)))
    public_stats = env_bool(
        "YOUTUBE_PUBLIC_STATS", bool(upload_policy.get("public_stats", True))
    )
    location = resolve_location(env("YOUTUBE_LOCATION"), upload_policy)
    license_type = env("YOUTUBE_LICENSE") or str(upload_policy.get("license") or "youtube")
    category_id = str(upload_policy.get("category_id") or CATEGORY_ID)
    default_language = str(upload_policy.get("default_language") or "en-GB")
    default_audio_language = str(upload_policy.get("default_audio_language") or "en-GB")
    publish_at = env("YOUTUBE_PUBLISH_AT")
    trends_region = env("YOUTUBE_TRENDS_REGION", "GB")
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
        format_setting = env("YOUTUBE_UPLOAD_FORMATS") or ",".join(
            upload_policy.get("upload_formats") or ["landscape", "vertical"]
        )
        formats = [forced_format] if forced_format else [
            item.strip().lower()
            for item in format_setting.split(",")
            if item.strip()
        ]
    formats = list(dict.fromkeys(item for item in formats if item in {"landscape", "vertical"}))
    if not formats:
        print("YouTube upload skipped: no valid formats")
        return
    formats = [fmt for fmt in formats if format_due(fmt, now, manual)]
    if not formats:
        print(f"YouTube upload skipped: no format is due at UTC hour {now.hour}")
        return

    thumbnail_enabled = {
        fmt: format_enabled("THUMBNAIL_ENABLED", fmt, True) for fmt in formats
    }
    captions_enabled = {
        fmt: format_enabled("CAPTIONS_ENABLED", fmt, fmt != "vertical")
        for fmt in formats
    }
    comment_enabled = {
        fmt: format_enabled("COMMENT_ENABLED", fmt, fmt != "vertical")
        for fmt in formats
    }
    series_playlist_enabled = {
        fmt: format_enabled("SERIES_PLAYLIST_ENABLED", fmt, fmt != "vertical")
        for fmt in formats
    }
    update_description = {
        fmt: format_enabled(
            "UPDATE_DESCRIPTION_WITH_PLAYLIST", fmt, fmt != "vertical"
        )
        for fmt in formats
    }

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

    trend_terms = []
    if trends_enabled:
        try:
            trend_terms = trending_news_terms(youtube, trends_region)
            if trend_terms:
                print(f"YouTube trending UK news terms: {', '.join(trend_terms)}")
        except Exception as ex:
            print(f"::warning::YouTube trend lookup unavailable: {ex}")

    results = {}
    daily_playlist_id = None
    series_playlist_id = None
    shorts_playlist_id = None
    for fmt in formats:
        path = REMOTION_OUT / f"uk-now-{fmt}.mp4"
        if not path.exists():
            print(f"::warning::YouTube upload skipped: {path} is missing")
            continue
        timings = timings_by_format.get(fmt) if video_url else load_timings(fmt)
        if video_url and isinstance(sidecar, dict):
            sidecar_thumbnail = (sidecar.get("thumbnails") or {}).get(fmt)
            if sidecar_thumbnail:
                try:
                    download_video(
                        sidecar_thumbnail,
                        REMOTION_OUT / f"uk-now-thumbnail-{fmt}.jpg",
                    )
                except Exception as ex:
                    print(f"::warning::Archive thumbnail unavailable for {fmt}: {ex}")
        script_trends = [
            str(term).strip()
            for term in (script.get("trend_terms") or [])
            if str(term).strip()
        ]
        growth_search_terms = unique_terms(
            script.get("search_terms") or [],
            discovery.get("static_search_terms")
            or discovery.get("search_terms")
            or [],
            DEFAULT_SEARCH_TERMS,
            limit=18,
        )
        video_promotion = promotion or script.get("promotion") or {}
        metadata = build_metadata(
            script,
            fmt,
            privacy,
            synthetic,
            title_override,
            timings=timings,
            now=metadata_now,
            trend_terms=list(dict.fromkeys([*trend_terms, *script_trends])),
            location=location,
            made_for_kids=made_for_kids,
            embeddable=embeddable,
            license_type=license_type,
            public_stats=public_stats,
            publish_at=publish_at if privacy == "private" else "",
            search_terms=growth_search_terms,
            promotion=video_promotion,
            growth_hashtags=unique_terms(
                discovery.get("hashtags") or [],
                script.get("trend_hashtags") or [],
            ),
            category_id=category_id,
            default_language=default_language,
            default_audio_language=default_audio_language,
        )
        try:
            video = upload_video(
                youtube, path, metadata, notify_subscribers=notify_subscribers
            )
        except Exception as ex:
            message = str(ex)
            if "quotaExceeded" in message or "quota" in message.lower():
                print(f"::warning::YouTube quota exceeded; {fmt} was not uploaded")
            else:
                print(f"::warning::YouTube upload failed for {fmt}: {ex}")
            continue
        url = f"https://youtu.be/{video['id']}"
        result = {
            "id": video["id"],
            "url": url,
            "privacy": privacy,
            "title": metadata["snippet"]["title"],
        }
        if thumbnail_enabled[fmt]:
            try:
                thumbnail_url, thumbnail_error = set_thumbnail(youtube, video["id"], fmt)
                if thumbnail_url:
                    result["thumbnail_url"] = thumbnail_url
                elif thumbnail_error:
                    result["thumbnail_error"] = thumbnail_error
                    print(f"::warning::YouTube thumbnail skipped for {fmt}: {thumbnail_error}")
            except Exception as ex:
                result["thumbnail_error"] = str(ex)
                print(f"::warning::YouTube thumbnail failed for {fmt}: {ex}")
                if fmt == "vertical":
                    try:
                        fallback_url, _ = set_thumbnail(youtube, video["id"], "landscape")
                        if fallback_url:
                            result["thumbnail_url"] = fallback_url
                            result["thumbnail_fallback"] = "landscape"
                    except Exception as fallback_ex:
                        print(
                            f"::warning::YouTube landscape thumbnail fallback failed: "
                            f"{fallback_ex}"
                        )
        if captions_enabled[fmt]:
            try:
                uploaded, caption_error = upload_captions(
                    youtube, video["id"], fmt, script, timings
                )
                result["captions_uploaded"] = uploaded
                if caption_error:
                    result["captions_error"] = caption_error
            except Exception as ex:
                result["captions_error"] = str(ex)
                print(f"::warning::YouTube captions failed for {fmt}: {ex}")
        if comment_enabled[fmt]:
            try:
                add_first_comment(youtube, video["id"], script, fmt, video_promotion)
                result["first_comment"] = True
            except Exception as ex:
                result["comment_error"] = str(ex)
                print(f"::warning::YouTube first comment failed for {fmt}: {ex}")
        if playlist_enabled:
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
                result["playlist_error"] = str(ex)
                print(
                    f"::warning::YouTube daily playlist unavailable for {fmt}: {ex}. "
                    "Re-authorise with the .../auth/youtube scope to enable playlists."
                )
        if series_playlist_enabled[fmt]:
            try:
                if series_playlist_id is None:
                    series_playlist_id = ensure_playlist(
                        youtube,
                        series_playlist_title(),
                        series_playlist_description(),
                        playlist_privacy,
                    )
                added = add_video_to_playlist(youtube, series_playlist_id, video["id"])
                result.update(
                    {
                        "series_playlist_id": series_playlist_id,
                        "series_playlist_title": series_playlist_title(),
                        "series_playlist_url": f"https://www.youtube.com/playlist?list={series_playlist_id}",
                        "series_playlist_added": added,
                    }
                )
            except Exception as ex:
                result["series_playlist_error"] = str(ex)
                print(f"::warning::YouTube series playlist unavailable for {fmt}: {ex}")
        if fmt == "vertical" and shorts_playlist_enabled:
            try:
                if shorts_playlist_id is None:
                    shorts_playlist_id = ensure_playlist(
                        youtube,
                        shorts_playlist_title(),
                        shorts_playlist_description(),
                        playlist_privacy,
                    )
                added = add_video_to_playlist(youtube, shorts_playlist_id, video["id"])
                result.update(
                    {
                        "shorts_playlist_id": shorts_playlist_id,
                        "shorts_playlist_title": shorts_playlist_title(),
                        "shorts_playlist_url": f"https://www.youtube.com/playlist?list={shorts_playlist_id}",
                        "shorts_playlist_added": added,
                    }
                )
            except Exception as ex:
                result["shorts_playlist_error"] = str(ex)
                print(f"::warning::YouTube Shorts playlist unavailable for {fmt}: {ex}")
        if update_description[fmt] and result.get("playlist_url"):
            try:
                description = metadata["snippet"]["description"].rstrip()
                playlist_url = result["playlist_url"]
                if playlist_url not in description:
                    metadata["snippet"]["description"] = (
                        f"{description}\n\nDaily playlist: {playlist_url}"
                    )
                    youtube.videos().update(
                        part="snippet",
                        body={
                            "id": video["id"],
                            "snippet": metadata["snippet"],
                        },
                    ).execute()
                    result["description_updated"] = True
            except Exception as ex:
                result["description_error"] = str(ex)
                print(f"::warning::YouTube description update failed for {fmt}: {ex}")
        results[fmt] = result
        print(f"YouTube uploaded {fmt}: {url} ({privacy})")
        if result.get("playlist_url"):
            print(f"YouTube daily playlist: {result['playlist_url']}")
        if result.get("thumbnail_url"):
            print(f"YouTube thumbnail: {result['thumbnail_url']}")

    if results:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "youtube.json").write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results))


if __name__ == "__main__":
    main()
