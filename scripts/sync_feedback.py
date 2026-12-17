import json
import os
import pathlib
import re
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
TARGET = ROOT / "frontend" / "data" / "feedback.json"
MAX_ITEMS = 20


def env(name):
    return (os.environ.get(name) or "").strip()


def fetch_json(url, token=""):
    headers = {"Accept": "application/json", "User-Agent": "UKNOWNewsroomBot/1.0"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.loads(response.read().decode("utf-8"))


def render_feedback():
    base = (env("UKNOW_DASHBOARD_URL") or env("RENDER_EXTERNAL_URL")).rstrip("/")
    token = env("UKNOW_ADMIN_TOKEN") or env("ADMIN_TOKEN")
    if not base or not token:
        return []
    try:
        payload = fetch_json(f"{base}/api/decisions", token)
    except (urllib.error.URLError, TimeoutError, ValueError) as ex:
        print(f"Render feedback unavailable: {ex}")
        return []
    items = []
    for video_id, decision in (payload.get("decisions") or {}).items():
        if decision.get("status") != "rejected":
            continue
        reason = str(decision.get("decision_note") or "").strip()
        if reason:
            items.append(
                {
                    "video_id": video_id,
                    "reason": reason[:1000],
                    "decided_at": decision.get("decided_at", ""),
                    "source": "render",
                }
            )
    return items


def github_feedback():
    repo = env("GITHUB_REPOSITORY")
    token = env("GITHUB_TOKEN")
    if not repo or not token:
        return []
    try:
        issues = fetch_json(
            f"https://api.github.com/repos/{repo}/issues?state=all&per_page=100",
            token,
        )
    except (urllib.error.URLError, TimeoutError, ValueError) as ex:
        print(f"GitHub feedback unavailable: {ex}")
        return []
    items = []
    for issue in issues:
        if "pull_request" in issue:
            continue
        body = issue.get("body") or ""
        if "Decision: rejected" not in body:
            continue
        match = re.search(r"Note:\s*(.+)", body, re.S)
        reason = re.sub(r"\s+", " ", match.group(1)).strip() if match else ""
        if reason:
            items.append(
                {
                    "video_id": issue.get("title", ""),
                    "reason": reason[:1000],
                    "decided_at": issue.get("created_at", ""),
                    "source": "github",
                }
            )
    return items


def main():
    combined = render_feedback() + github_feedback()
    seen = set()
    unique = []
    for item in sorted(combined, key=lambda row: row.get("decided_at", ""), reverse=True):
        key = (item["video_id"], item["reason"].lower())
        if key in seen:
            continue
        seen.add(key)
        unique.append(item)
    unique = unique[:MAX_ITEMS]
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(json.dumps(unique, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {len(unique)} rejection reasons to {TARGET.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
