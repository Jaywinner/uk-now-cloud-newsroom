import argparse

from upload_youtube import get_service, resolve_privacy


def publish_video(youtube, video_id, privacy):
    response = youtube.videos().list(part="status", id=video_id).execute()
    items = response.get("items") or []
    if not items:
        raise SystemExit(f"YouTube video not found: {video_id}")

    status = dict(items[0].get("status") or {})
    for key in ("uploadStatus", "failureReason", "rejectionReason"):
        status.pop(key, None)
    status["privacyStatus"] = privacy
    if privacy != "private":
        status.pop("publishAt", None)

    youtube.videos().update(
        part="status",
        body={"id": video_id, "status": status},
    ).execute()
    print(f"YouTube video {video_id} is now {privacy}")


def main():
    parser = argparse.ArgumentParser(description="Change a YouTube video's privacy")
    parser.add_argument("video_id")
    parser.add_argument(
        "--privacy",
        choices=("private", "unlisted", "public"),
        default="public",
    )
    args = parser.parse_args()
    publish_video(get_service(), args.video_id.strip(), resolve_privacy(args.privacy))


if __name__ == "__main__":
    main()
