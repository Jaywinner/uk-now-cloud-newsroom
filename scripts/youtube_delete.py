import sys

from upload_youtube import get_service


def main():
    if len(sys.argv) != 2 or not sys.argv[1].strip():
        raise SystemExit("usage: youtube_delete.py <video_id>")
    video_id = sys.argv[1].strip()
    youtube = get_service()
    youtube.videos().delete(id=video_id).execute()
    print(f"YouTube video deleted: {video_id}")


if __name__ == "__main__":
    main()
