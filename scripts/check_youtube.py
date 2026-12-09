import json
import os
import subprocess
import tempfile
from pathlib import Path

import google.oauth2.credentials
import googleapiclient.discovery
import googleapiclient.http

TOKEN_URI = "https://oauth2.googleapis.com/token"
SCOPE = "https://www.googleapis.com/auth/youtube"


def env(name):
    return (os.environ.get(name) or "").strip()


def get_service():
    credentials = google.oauth2.credentials.Credentials(
        token=None,
        refresh_token=env("YOUTUBE_REFRESH_TOKEN"),
        token_uri=TOKEN_URI,
        client_id=env("YOUTUBE_CLIENT_ID"),
        client_secret=env("YOUTUBE_CLIENT_SECRET"),
        scopes=[SCOPE],
    )
    return googleapiclient.discovery.build(
        "youtube", "v3", credentials=credentials, cache_discovery=False
    )


def main():
    missing = [
        name
        for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
        if not env(name)
    ]
    if missing:
        print(f"::error::Missing YouTube secrets: {', '.join(missing)}")
        return 1

    try:
        youtube = get_service()
    except Exception as ex:
        print(f"::error::YouTube authentication failed: {ex}")
        return 1

    try:
        channel = youtube.channels().list(part="snippet", mine=True).execute()
        items = channel.get("items") or []
        title = (items[0].get("snippet") or {}).get("title") if items else ""
        print(f"Authenticated YouTube channel: {title or '(none returned)'}")
    except Exception as ex:
        print(f"Channel lookup skipped (the token may not include channel-read access): {ex}")

    with tempfile.TemporaryDirectory() as tmp:
        video = Path(tmp) / "uk-now-youtube-check.mp4"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loglevel",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=c=0x050b2e:s=1280x720:d=2",
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=44100:cl=stereo",
                "-shortest",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                str(video),
            ],
            check=True,
        )
        body = {
            "snippet": {
                "title": "UK NOW upload check",
                "description": "Private upload check for the UK NOW newsroom.",
                "categoryId": "25",
                "defaultLanguage": "en-GB",
            },
            "status": {
                "privacyStatus": "private",
                "selfDeclaredMadeForKids": False,
                "containsSyntheticMedia": True,
            },
        }
        request = youtube.videos().insert(
            part="snippet,status",
            body=body,
            media_body=googleapiclient.http.MediaFileUpload(
                str(video), mimetype="video/mp4", resumable=True
            ),
        )
        response = None
        while response is None:
            status, response = request.next_chunk()
            if status:
                print(f"Upload progress: {int(status.progress() * 100)}%")
        print(f"Uploaded test video: https://youtu.be/{response['id']} (private)")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
