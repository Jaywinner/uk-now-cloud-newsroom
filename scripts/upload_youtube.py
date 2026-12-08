import json
import os
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "output"
REMOTION_OUT = ROOT / "remotion" / "out"
API_SCOPE = "https://www.googleapis.com/auth/youtube.upload"
TOKEN_URI = "https://oauth2.googleapis.com/token"
CATEGORY_ID = "25"
DISCLAIMER = (
    "AI-assisted production. The script, narration and graphics are generated with AI "
    "assistance. Check the original sources before relying on any detail."
)


def env(name, default=""):
    return (os.environ.get(name) or default).strip()


def should_upload(now, interval_hours):
    if interval_hours <= 1:
        return True
    return now.hour % interval_hours == 0


def build_metadata(script, fmt, privacy, synthetic=True, title_override=""):
    stories = script.get("short_clips") if fmt == "vertical" else script.get("stories")
    stories = stories or script.get("stories") or []
    base_title = title_override or script.get("title") or "UK NOW Daily News"
    suffix = " #Shorts" if fmt == "vertical" and "#Shorts" not in base_title else ""
    title = f"{base_title}{suffix}"[:100]

    lines = []
    intro = (script.get("intro") or "").strip()
    if intro:
        lines += [intro, ""]
    for story in stories:
        headline = (story.get("headline") or story.get("title") or "").strip()
        if headline:
            lines.append(f"- {headline}")
    lines += ["", "Sources:"]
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
    if fmt == "vertical":
        lines += ["", "#Shorts"]
    description = "\n".join(lines).strip()[:5000]

    tags = ["UK news", "UK NOW", "news", "daily news"]
    for story in stories:
        source = (story.get("source_name") or "").strip()
        if source and source not in tags:
            tags.append(source)

    return {
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags[:15],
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

    try:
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
    for fmt in formats:
        path = REMOTION_OUT / f"uk-now-{fmt}.mp4"
        if not path.exists():
            print(f"::warning::YouTube upload skipped: {path} is missing")
            continue
        metadata = build_metadata(script, fmt, privacy, synthetic, title_override)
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
        results[fmt] = {"id": video["id"], "url": url, "privacy": privacy}
        print(f"YouTube uploaded {fmt}: {url} ({privacy})")

    if results:
        OUT.mkdir(parents=True, exist_ok=True)
        (OUT / "youtube.json").write_text(json.dumps(results, indent=2) + "\n")
        print(json.dumps(results))


if __name__ == "__main__":
    main()
