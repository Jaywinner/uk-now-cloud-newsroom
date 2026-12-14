import os

from google_auth_oauthlib.flow import InstalledAppFlow

DEFAULT_SCOPES = [
    "https://www.googleapis.com/auth/youtube",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
_scope_env = os.environ.get("YOUTUBE_OAUTH_SCOPE", "").strip()
SCOPES = (
    [scope for scope in _scope_env.replace(",", " ").split() if scope]
    if _scope_env
    else DEFAULT_SCOPES
)


def main():
    client_id = os.environ.get("YOUTUBE_CLIENT_ID", "").strip() or input(
        "YouTube OAuth client ID: "
    ).strip()
    client_secret = os.environ.get("YOUTUBE_CLIENT_SECRET", "").strip() or input(
        "YouTube OAuth client secret: "
    ).strip()
    if not client_id or not client_secret:
        raise SystemExit("Both the client ID and client secret are required")

    config = {
        "installed": {
            "client_id": client_id,
            "client_secret": client_secret,
            "auth_uri": "https://accounts.google.com/o/oauth2/auth",
            "token_uri": "https://oauth2.googleapis.com/token",
            "redirect_uris": ["http://localhost"],
        }
    }
    flow = InstalledAppFlow.from_client_config(config, SCOPES)
    credentials = flow.run_local_server(port=0, access_type="offline", prompt="consent")
    if not credentials.refresh_token:
        raise SystemExit("Google did not return a refresh token; re-run with prompt=consent")

    print("\nAdd these GitHub repository secrets:")
    print(f"YOUTUBE_CLIENT_ID={client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={client_secret}")
    print(f"YOUTUBE_REFRESH_TOKEN={credentials.refresh_token}")
    print("\nRequested scopes: " + ", ".join(SCOPES))
    print("\nKeep the refresh token private. Re-run this helper if it expires.")


if __name__ == "__main__":
    main()
