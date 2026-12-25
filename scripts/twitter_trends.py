"""X/Twitter trends discovery for UK NOW.

Uses the official X API v2 trends endpoint when ``TWITTER_BEARER_TOKEN`` is
configured. If no token is available, it falls back to the public Trends24 UK
page so the editorial pipeline still gets a current X signal. The returned
shape matches ``scripts/trends.py`` so both sources can be merged without
changing the ranking code.
"""

import html
import json
import os
import re
import urllib.request
from datetime import datetime, timezone

try:
    from trends import ENTERTAINMENT_MARKERS, NEWS_MARKERS, UK_MARKERS
except ImportError:  # when imported as scripts.twitter_trends
    from scripts.trends import ENTERTAINMENT_MARKERS, NEWS_MARKERS, UK_MARKERS

X_TRENDS_URL = "https://api.twitter.com/2/trends/by/woeid/{woeid}"
UK_WOEID = "23424975"
TRENDS24_URL = "https://trends24.in/united-kingdom/"
USER_AGENT = "Mozilla/5.0 (compatible; UKNOWNewsroomBot/1.0; +https://github.com/)"

# Seasonal greetings dominate X trends but do not describe a news story.
X_GENERIC_TERMS = {
    "christmas",
    "christmas day",
    "merry christmas",
    "merry xmas",
    "merry crimbo",
    "happy christmas",
    "happy holidays",
    "xmas",
    "santa",
    "wishing",
    "boxing day",
    "new year",
    "new years eve",
    "easter",
}


def clean(value):
    return " ".join(str(value or "").split()).strip()


def parse_count(value):
    text = clean(value).lower().replace(",", "")
    match = re.match(r"([\d.]+)\s*([kmb]?)", text)
    if not match:
        return 0
    number = float(match.group(1))
    multiplier = {"": 1, "k": 1_000, "m": 1_000_000, "b": 1_000_000_000}[
        match.group(2)
    ]
    return int(number * multiplier)


def is_x_news_trend(term):
    value = clean(term).lstrip("#").strip()
    if len(value) < 3 or value.lower() in X_GENERIC_TERMS:
        return False
    return not bool(ENTERTAINMENT_MARKERS.search(value))


def is_x_news_topic(term):
    """Whether an X topic is safe to search for UK news coverage."""
    value = clean(term).lstrip("#").strip()
    if not is_x_news_trend(value):
        return False
    return bool(NEWS_MARKERS.search(value) or UK_MARKERS.search(value))


def _trend_row(term, tweet_count=0, now=None, source="X Trends UK"):
    term = clean(term).lstrip("#").strip()
    if not term or not is_x_news_trend(term):
        return None
    now = now or datetime.now(timezone.utc)
    count = max(0, int(tweet_count or 0))
    return {
        "term": term,
        "traffic": f"{count:,}" if count else "",
        "traffic_value": count,
        "published_at": now.isoformat(),
        "news": [],
        "kind": "x_trend",
        "source": source,
    }


def parse_twitter_api(payload, limit=30, now=None):
    rows = []
    for item in (payload or {}).get("data", []) or []:
        row = _trend_row(
            item.get("trend_name"),
            item.get("tweet_count") or 0,
            now=now,
            source="X Trends UK",
        )
        if row:
            rows.append(row)
    rows.sort(key=lambda item: (-item["traffic_value"], item["term"].lower()))
    return rows[:limit]


def parse_trends24(page, limit=30, now=None):
    blocks = re.findall(r"<ol[^>]*class=[\"']?trend-card__list[\"']?[^>]*>(.*?)</ol>", page, re.S)
    if not blocks:
        return []
    rows = []
    seen = set()
    for match in re.finditer(
        r"<li[^>]*>\s*<span[^>]*class=[\"']?trend-name[\"']?[^>]*>\s*"
        r"<a[^>]*class=[\"']?trend-link[\"']?[^>]*>(.*?)</a>"
        r"(?:\s*<span[^>]*class=[\"']?tweet-count[\"']?[^>]*data-count=[\"']?([\d.]*)[\"']?[^>]*>(.*?)</span>)?",
        blocks[0],
        re.S,
    ):
        term = html.unescape(re.sub(r"<[^>]+>", "", match.group(1)))
        count = parse_count(match.group(2) or match.group(3) or "")
        row = _trend_row(
            term,
            count,
            now=now,
            source="X Trends UK via Trends24",
        )
        if not row or row["term"].lower() in seen:
            continue
        seen.add(row["term"].lower())
        rows.append(row)
    rows.sort(key=lambda item: (-item["traffic_value"], item["term"].lower()))
    return rows[:limit]


def fetch_twitter_trends(limit=30, woeid=None, bearer=None, now=None):
    token = (bearer or os.environ.get("TWITTER_BEARER_TOKEN") or os.environ.get("X_BEARER_TOKEN") or "").strip()
    if token:
        woeid = woeid or os.environ.get("TWITTER_TRENDS_WOEID") or UK_WOEID
        request = urllib.request.Request(
            X_TRENDS_URL.format(woeid=woeid),
            headers={
                "Authorization": f"Bearer {token}",
                "User-Agent": USER_AGENT,
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
            rows = parse_twitter_api(payload, limit=limit, now=now)
            print(f"X trends: {len(rows)} UK topics via official API")
            return rows
        except Exception as ex:
            print("X trends API unavailable:", type(ex).__name__)
    else:
        print("X trends: no TWITTER_BEARER_TOKEN; using public Trends24 fallback")
    request = urllib.request.Request(TRENDS24_URL, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            page = response.read().decode("utf-8", errors="replace")
        rows = parse_trends24(page, limit=limit, now=now)
        print(f"X trends: {len(rows)} UK topics via public fallback")
        return rows
    except Exception as ex:
        print("X trends fallback unavailable:", type(ex).__name__)
        return []
