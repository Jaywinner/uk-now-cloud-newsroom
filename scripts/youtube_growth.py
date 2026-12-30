"""Daily YouTube growth analyst for UK NOW.

The agent reads channel and video performance, compares the recent cohort with
the previous window, scores what is working, writes a machine-readable editorial
brief for the production pipeline, and publishes a small performance panel for
the dashboard. It intentionally has no LLM call: the analysis must stay
repeatable and cheap enough to run every day.
"""

import json
import os
import pathlib
import re
from datetime import datetime, timedelta, timezone

try:
    from trends import build_trend_brief, fetch_trends
    from twitter_trends import fetch_twitter_trends
except ImportError:  # when imported as scripts.youtube_growth
    from scripts.trends import build_trend_brief, fetch_trends
    from scripts.twitter_trends import fetch_twitter_trends

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "frontend" / "data"
OUT = ROOT / "output"
TOKEN_URI = "https://oauth2.googleapis.com/token"
YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube"
ANALYTICS_SCOPE = "https://www.googleapis.com/auth/yt-analytics.readonly"

MONETISATION = {
    "subscribers": 1000,
    "watch_hours_12m": 4000,
    "shorts_views_90d": 10_000_000,
}

MIN_COHORT_VIDEOS = 5
MIN_COHORT_AVERAGE_VIEWS = 100
MIN_TOPIC_VIDEOS = 3
MIN_TOPIC_AVERAGE_VIEWS = 100

TOPIC_RULES = {
    "Sport": re.compile(
        r"\b(football|premier league|arsenal|chelsea|liverpool|man utd|manchester united|"
        r"man city|tottenham|aston villa|everton|newcastle|cricket|ashes|rugby|six nations|"
        r"f1|formula one|boxing|darts|tennis|wimbledon|golf|sport|match|relegation|title)\b",
        re.I,
    ),
    "Politics": re.compile(
        r"\b(parliament|government|minister|mp|election|labour|conservative|westminster|"
        r"politics|policy|council|burnham|starmer|farage)\b",
        re.I,
    ),
    "Economy": re.compile(
        r"\b(inflation|econom|bank of england|interest rate|jobs|housing|cost of living|"
        r"pound|budget|tax|wages|mortgage|energy bills)\b",
        re.I,
    ),
    "Health": re.compile(
        r"\b(nhs|health|hospital|doctor|medicine|mental health|ambulance|care)\b", re.I
    ),
    "Weather": re.compile(
        r"\b(weather|storm|rain|snow|flood|met office|temperature|heatwave|wind)\b", re.I
    ),
    "Technology": re.compile(
        r"\b(tech|artificial intelligence|\bai\b|software|cyber|google|apple|microsoft|"
        r"data|online|instagram|whatsapp)\b",
        re.I,
    ),
}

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

TOPIC_SEARCH_TERMS = {
    "Sport": [
        "UK sport",
        "Premier League",
        "football news",
        "cricket news",
        "rugby news",
        "F1 news",
    ],
    "Politics": ["UK politics", "Westminster", "UK government"],
    "Economy": ["UK economy", "cost of living", "inflation", "Bank of England"],
    "Health": ["NHS news", "UK health"],
    "Weather": ["UK weather", "Met Office"],
    "Technology": ["UK technology", "AI news"],
}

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


def read_json(path, default):
    try:
        return json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path, payload):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def parse_duration(value):
    match = re.fullmatch(
        r"P(?:(?P<days>\d+)D)?(?:T(?:(?P<hours>\d+)H)?(?:(?P<minutes>\d+)M)?"
        r"(?:(?P<seconds>\d+)S)?)?",
        str(value or ""),
    )
    if not match:
        return 0
    parts = {key: int(value or 0) for key, value in match.groupdict().items()}
    return (
        parts["days"] * 86400
        + parts["hours"] * 3600
        + parts["minutes"] * 60
        + parts["seconds"]
    )


def classify_format(duration_seconds):
    return "short" if 0 < duration_seconds <= 180 else "landscape"


def engagement_rate(views, likes, comments):
    views = max(0, int(views or 0))
    if not views:
        return 0.0
    return round((int(likes or 0) + int(comments or 0)) / views, 4)


def video_score(video):
    views = max(0, int(video.get("views") or 0))
    rate = engagement_rate(
        views, video.get("likes", 0), video.get("comments", 0)
    )
    reach = max(0.0, float(views)) ** 0.55
    return round(reach * (1.0 + min(rate, 0.25) * 6.0), 2)


def performance_score(video):
    metrics = video_metrics(video, "analytics_28d")
    reach = max(0.0, float(metrics["comparison_views"])) ** 0.55
    return round(
        reach * (1.0 + min(metrics["engagement_rate"], 0.25) * 6.0), 2
    )


def infer_topic(title):
    text = str(title or "")
    for topic, pattern in TOPIC_RULES.items():
        if pattern.search(text):
            return topic
    return "Other"


def top_topics(videos, limit=5):
    grouped = {}
    for video in videos:
        topic = video.get("topic") or infer_topic(video.get("title"))
        row = grouped.setdefault(topic, {"topic": topic, "videos": 0, "views": 0})
        row["videos"] += 1
        row["views"] += max(0, int(video.get("views") or 0))
    rows = sorted(
        grouped.values(),
        key=lambda item: (item["views"], item["videos"]),
        reverse=True,
    )
    return rows[:limit]


def subscriber_growth_scorecard(videos, min_videos=3, min_views=100):
    """Rank topics and formats by subscriber conversion, not just reach."""
    by_topic = {}
    by_format = {}
    for video in videos:
        metrics = video_metrics(video, "analytics_7d")
        if "views" not in (video.get("analytics_7d") or {}):
            continue
        topic = video.get("topic") or infer_topic(video.get("title"))
        fmt = video.get("format") or classify_format(video.get("duration_seconds", 0))
        for target, key in ((by_topic, topic), (by_format, fmt)):
            row = target.setdefault(
                key,
                {"name": key, "videos": 0, "views": 0, "subscribers_gained": 0},
            )
            row["videos"] += 1
            row["views"] += metrics["comparison_views"]
            row["subscribers_gained"] += metrics["subscribers_gained"]
    def ranked(rows):
        values = []
        for row in rows.values():
            row["conversion_per_1k"] = round(
                row["subscribers_gained"] / max(1, row["views"]) * 1000, 2
            )
            row["sample_sufficient"] = (
                row["videos"] >= min_videos and row["views"] >= min_views
            )
            values.append(row)
        values.sort(
            key=lambda row: (
                row["sample_sufficient"],
                row["conversion_per_1k"],
                row["subscribers_gained"],
                row["views"],
            ),
            reverse=True,
        )
        return values

    topics = ranked(by_topic)
    formats = ranked(by_format)
    best_topic = next(
        (
            row
            for row in topics
            if row["sample_sufficient"]
            and row["name"] != "Other"
            and row["subscribers_gained"] > 0
        ),
        None,
    )
    best_format = next(
        (
            row
            for row in formats
            if row["sample_sufficient"] and row["subscribers_gained"] > 0
        ),
        None,
    )
    total_gained = sum(row["subscribers_gained"] for row in by_topic.values())
    return {
        "total_subscribers_gained": total_gained,
        "by_topic": topics,
        "by_format": formats,
        "best_topic": best_topic,
        "best_format": best_format,
        "sample_sufficient": bool(best_topic or best_format),
    }


def format_mix(videos):
    mix = {"short": 0, "landscape": 0}
    for video in videos:
        fmt = video.get("format") or classify_format(video.get("duration_seconds", 0))
        if fmt in mix:
            mix[fmt] += 1
    return mix


def parse_published_at(video):
    raw = video.get("published_at") or video.get("publishedAt") or ""
    if not raw:
        return None
    try:
        parsed = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def video_age_days(video, now=None):
    published = parse_published_at(video)
    if not published:
        return None
    now = now or datetime.now(timezone.utc)
    return max(0.0, (now - published).total_seconds() / 86400)


def median(values):
    clean = sorted(float(value) for value in values if value is not None)
    if not clean:
        return 0.0
    middle = len(clean) // 2
    if len(clean) % 2:
        return clean[middle]
    return (clean[middle - 1] + clean[middle]) / 2


def recent_videos(videos, now=None, days=14):
    now = now or datetime.now(timezone.utc)
    rows = []
    for video in videos:
        age = video_age_days(video, now)
        if age is not None and age <= days:
            rows.append(video)
    return rows


EXCLUDED_TITLE_PATTERNS = ("upload check",)


def is_test_video(video):
    title = str(video.get("title") or "").lower()
    return any(pattern in title for pattern in EXCLUDED_TITLE_PATTERNS)


def analysable_videos(videos):
    return [video for video in videos if not is_test_video(video)]


def video_metrics(video, analytics_key="analytics_7d"):
    analytics = video.get(analytics_key) or {}
    views = max(0, int(video.get("views") or 0))
    likes = max(0, int(video.get("likes") or 0))
    comments = max(0, int(video.get("comments") or 0))
    analytics_views = (
        max(0, int(analytics.get("views") or 0)) if "views" in analytics else None
    )
    return {
        "views": views,
        "likes": likes,
        "comments": comments,
        "engagement_rate": engagement_rate(views, likes, comments),
        "analytics_views": analytics_views if analytics_views is not None else 0,
        "comparison_views": analytics_views if analytics_views is not None else views,
        "watch_minutes": round(float(analytics.get("estimatedMinutesWatched") or 0), 1),
        "average_view_duration": round(float(analytics.get("averageViewDuration") or 0), 1),
        "average_view_percentage": round(
            float(analytics.get("averageViewPercentage") or 0), 1
        ),
        "subscribers_gained": max(0, int(analytics.get("subscribersGained") or 0)),
        "subscribers_lost": max(0, int(analytics.get("subscribersLost") or 0)),
        "subscriber_conversion_per_1k": round(
            (
                max(0, int(analytics.get("subscribersGained") or 0))
                / max(1, analytics_views if analytics_views is not None else views)
            )
            * 1000,
            2,
        ),
    }


def performance_baseline(videos):
    rows = [video_metrics(video, "analytics_28d") for video in videos]
    return {
        "views": median([row["comparison_views"] for row in rows]),
        "retention": median(
            [row["average_view_percentage"] for row in rows if row["average_view_percentage"]]
        ),
        "engagement": median([row["engagement_rate"] for row in rows]),
    }


def video_diagnosis(video, baseline):
    metrics = video_metrics(video, "analytics_28d")
    views = metrics["comparison_views"]
    retention = metrics["average_view_percentage"]
    engagement = metrics["engagement_rate"]
    fmt = video.get("format") or classify_format(video.get("duration_seconds", 0))
    duration = int(video.get("duration_seconds") or 0)
    why = []
    try_next = []
    if retention and baseline["retention"]:
        if retention >= baseline["retention"] * 1.15:
            why.append(
                f"retention held at {retention:.0f}% against a {baseline['retention']:.0f}% median"
            )
        elif retention <= baseline["retention"] * 0.85:
            why.append(
                f"retention fell to {retention:.0f}% against a {baseline['retention']:.0f}% median"
            )
            try_next.append("cut the slow setup and pay off the opening promise sooner")
    if engagement and baseline["engagement"]:
        if engagement >= baseline["engagement"] * 1.25:
            why.append(
                f"engagement was {engagement * 100:.1f}% against a {baseline['engagement'] * 100:.1f}% median"
            )
        elif engagement <= baseline["engagement"] * 0.65:
            why.append("viewers watched but did not like, comment or share")
            try_next.append("end with one specific, easy-to-answer question")
    if views and baseline["views"]:
        if views >= baseline["views"] * 1.5:
            why.append(f"views reached {views:.0f}, well above the {baseline['views']:.0f} median")
        elif views <= baseline["views"] * 0.5:
            why.append(f"views reached {views:.0f}, below the {baseline['views']:.0f} median")
    if not views:
        why.append("no meaningful views were recorded in the analytics window")
        try_next.append("check the title, thumbnail and first two seconds before changing the format")
    if fmt == "short" and duration > 60:
        try_next.append("tighten the Short to under 60 seconds")
    if fmt == "landscape" and duration > 540:
        try_next.append("cut the landscape bulletin below nine minutes")
    if not why:
        why.append("performance was close to the channel median")
    return {
        "why": why[:3],
        "try": list(dict.fromkeys(try_next))[:3],
        "metrics": {
            "views": views,
            "retention": retention,
            "engagement_rate": engagement,
            "average_view_duration": metrics["average_view_duration"],
            "watch_minutes": metrics["watch_minutes"],
            "subscribers_gained": metrics["subscribers_gained"],
            "subscriber_conversion_per_1k": metrics["subscriber_conversion_per_1k"],
        },
    }


def build_performance_lessons(best, weak):
    lessons = []
    for row in best[:2]:
        diagnosis = row.get("diagnosis") or {}
        if diagnosis.get("why"):
            lessons.append(
                f"“{str(row.get('title') or 'A video')[:90]}” worked because "
                f"{diagnosis['why'][0]}."
            )
    for row in weak[:2]:
        diagnosis = row.get("diagnosis") or {}
        if diagnosis.get("why"):
            lessons.append(
                f"“{str(row.get('title') or 'A video')[:90]}” underperformed because "
                f"{diagnosis['why'][0]}."
            )
    return list(dict.fromkeys(lessons))[:4]


def build_video_scorecard(videos, now=None, days=28, limit=20):
    now = now or datetime.now(timezone.utc)
    videos = analysable_videos(videos)
    cohort = recent_videos(videos, now, days=days)
    if not cohort:
        cohort = videos[:limit]
    if not cohort:
        return []
    baseline_views = median(
        [video_metrics(video)["comparison_views"] for video in cohort]
    )
    retention_values = [
        video_metrics(video)["average_view_percentage"]
        for video in cohort
        if video_metrics(video)["average_view_percentage"]
    ]
    baseline_retention = median(retention_values) if retention_values else 0.0
    rows = []
    for video in cohort[:limit]:
        metrics = video_metrics(video)
        age = video_age_days(video, now)
        views = metrics["comparison_views"]
        retention = metrics["average_view_percentage"]
        if views >= max(1.0, baseline_views * 1.5) or (
            retention and baseline_retention and retention >= baseline_retention * 1.15
        ):
            grade = "strong"
        elif views <= baseline_views * 0.5 and (
            not retention or not baseline_retention or retention <= baseline_retention * 0.85
        ):
            grade = "weak"
        else:
            grade = "steady"
        rows.append(
            {
                "id": video.get("id", ""),
                "title": video.get("title", ""),
                "published_at": video.get("published_at", ""),
                "age_days": round(age, 1) if age is not None else None,
                "format": video.get("format") or classify_format(video.get("duration_seconds", 0)),
                "topic": video.get("topic") or infer_topic(video.get("title")),
                "grade": grade,
                "views_per_day": round(metrics["views"] / max(age or 1.0, 1.0), 1),
                **metrics,
            }
        )
    return rows


def build_cohort_summary(videos, now=None, days=14):
    now = now or datetime.now(timezone.utc)
    videos = analysable_videos(videos)
    recent = recent_videos(videos, now, days=days)
    previous = [
        video
        for video in videos
        if (video_age_days(video, now) or 0) > days
        and (video_age_days(video, now) or 0) <= days * 2
    ]
    recent_views = [video_metrics(video)["comparison_views"] for video in recent]
    previous_views = [video_metrics(video)["comparison_views"] for video in previous]
    recent_average = round(sum(recent_views) / len(recent_views), 1) if recent_views else 0
    previous_average = (
        round(sum(previous_views) / len(previous_views), 1) if previous_views else 0
    )
    if previous_average and recent_average > previous_average * 1.1:
        trend = "up"
    elif previous_average and recent_average < previous_average * 0.9:
        trend = "down"
    else:
        trend = "flat"

    def group_by(key):
        grouped = {}
        for video in recent:
            value = key(video)
            row = grouped.setdefault(
                value,
                {"name": value, "videos": 0, "views": 0, "engagement": 0.0, "retention": 0.0},
            )
            metrics = video_metrics(video)
            row["videos"] += 1
            row["views"] += metrics["comparison_views"]
            row["engagement"] += metrics["engagement_rate"]
            row["retention"] += metrics["average_view_percentage"]
        rows = []
        for row in grouped.values():
            row["average_views"] = round(row["views"] / row["videos"], 1)
            row["average_engagement"] = round(row["engagement"] / row["videos"], 4)
            row["average_retention"] = round(row["retention"] / row["videos"], 1)
            rows.append(row)
        return sorted(rows, key=lambda item: (item["average_views"], item["videos"]), reverse=True)

    def title_pattern(title):
        text = str(title or "")
        patterns = []
        if "?" in text:
            patterns.append("question")
        if re.search(r"\d", text):
            patterns.append("number")
        if len(text) <= 60:
            patterns.append("short_title")
        if ":" in text:
            patterns.append("colon")
        return patterns

    title_rows = {}
    for video in recent:
        for pattern in title_pattern(video.get("title")):
            row = title_rows.setdefault(pattern, {"pattern": pattern, "videos": 0, "views": 0})
            row["videos"] += 1
            row["views"] += video_metrics(video)["comparison_views"]
    title_patterns = [
        {
            "pattern": row["pattern"],
            "videos": row["videos"],
            "average_views": round(row["views"] / row["videos"], 1),
        }
        for row in title_rows.values()
        if row["videos"] >= 2 and row["videos"] < len(recent)
    ]
    title_patterns.sort(key=lambda item: item["average_views"], reverse=True)

    analytics_rows = [video_metrics(video) for video in recent]
    retention_values = [
        row["average_view_percentage"]
        for row in analytics_rows
        if row["average_view_percentage"]
    ]
    compared = recent + previous
    with_analytics = sum(
        1 for video in compared if "views" in (video.get("analytics_7d") or {})
    )
    if compared and with_analytics == len(compared):
        basis = "first_7_days"
    elif with_analytics:
        basis = "mixed"
    else:
        basis = "lifetime"
    sample_sufficient = (
        len(recent) >= MIN_COHORT_VIDEOS
        and recent_average >= MIN_COHORT_AVERAGE_VIEWS
    )
    if (
        sample_sufficient
        and basis == "first_7_days"
        and len(recent) >= 10
        and recent_average >= 500
    ):
        confidence = "high"
    elif sample_sufficient and basis == "first_7_days":
        confidence = "medium"
    else:
        confidence = "low"
    return {
        "window_days": days,
        "videos": len(recent),
        "basis": basis,
        "sample_sufficient": sample_sufficient,
        "confidence": confidence,
        "average_views": recent_average,
        "median_views": round(median(recent_views), 1),
        "previous_videos": len(previous),
        "previous_average_views": previous_average,
        "trend": trend,
        "average_retention": round(median(retention_values), 1) if retention_values else 0.0,
        "subscribers_gained": sum(row["subscribers_gained"] for row in analytics_rows),
        "subscribers_lost": sum(row["subscribers_lost"] for row in analytics_rows),
        "top_topics": group_by(
            lambda video: video.get("topic") or infer_topic(video.get("title"))
        ),
        "formats": group_by(
            lambda video: video.get("format")
            or classify_format(video.get("duration_seconds", 0))
        ),
        "title_patterns": title_patterns,
    }


def normalise_term(term):
    term = " ".join(str(term or "").split()).strip(" ,.;:-")
    if not term or len(term) > 30:
        return ""
    return term


def title_keywords(videos, limit=10):
    counts = {}
    for video in videos[:8]:
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{3,}", str(video.get("title") or "")):
            key = word.lower()
            if key in STOPWORDS:
                continue
            counts[word] = counts.get(word, 0) + 1
    ranked = sorted(counts, key=lambda word: (-counts[word], word.lower()))
    return ranked[:limit]


def rankable_search_terms(topics, videos, limit=18):
    """Build a compact, repeatable keyword set from topics and winning titles."""
    terms = []
    seen = set()

    def add(term):
        clean = normalise_term(term)
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            terms.append(clean)

    for term in DEFAULT_SEARCH_TERMS:
        add(term)
    for row in topics:
        for term in TOPIC_SEARCH_TERMS.get(row.get("topic"), []):
            add(term)
    for term in title_keywords(videos):
        add(term)
    return terms[:limit]


def build_upload_policy():
    return {
        "privacy_status": "public",
        "notify_subscribers": True,
        "location": "United Kingdom",
        "category_id": "25",
        "default_language": "en-GB",
        "default_audio_language": "en-GB",
        "made_for_kids": False,
        "embeddable": True,
        "license": "youtube",
        "public_stats": True,
        "playlist_privacy": "public",
        "upload_formats": ["landscape", "vertical"],
    }


def build_discovery(topics, videos, trend_brief=None):
    trend_brief = trend_brief or {}
    trend_terms = [
        str(term).strip()
        for term in (trend_brief.get("recommended_search_terms") or [])
        if str(term).strip()
    ]
    static_search_terms = rankable_search_terms(topics, videos)
    search_terms = list(
        dict.fromkeys([*trend_terms, *static_search_terms])
    )[:18]
    hashtags = ["#UKNews", "#UKNOW", "#BritishNews"]
    for row in topics[:3]:
        topic = str(row.get("topic") or "").replace(" ", "")
        if topic and topic != "Other":
            hashtags.append(f"#{topic}")
    return {
        "search_terms": search_terms,
        "static_search_terms": static_search_terms,
        "trend_hashtags": list(trend_brief.get("recommended_hashtags") or [])[:5],
        "hashtags": list(dict.fromkeys(hashtags))[:5],
        "description_line": (
            "UK NOW covers "
            + ", ".join(search_terms[:4])
            + " and the stories behind them, with clear context and original narration."
        ),
        "title_guidance": (
            "Put the strongest rankable search term or current GB trend in the first 40 "
            "characters of the landscape and Short titles, then add the consequence. "
            "Only use a trend when it accurately describes the story. Never keyword-stuff."
        ),
    }


def build_promotion():
    return {
        "channel_cta": "Subscribe to UK NOW for the daily UK briefing.",
        "subscriber_reason": (
            "One clear UK briefing every day, with the context that makes the headline make sense."
        ),
        "short_cta": "Follow UK NOW for the daily UK briefings.",
        "description_intro": (
            "UK NOW explains the UK stories that matter, with clear context and original narration."
        ),
        "pinned_comment": (
            "Which story should UK NOW follow next? Subscribe for the next UK news briefing."
        ),
        "playlist_cta": "Watch every UK NOW edition in the daily playlist.",
        "channel_url": env("YOUTUBE_CHANNEL_URL"),
    }


def monetisation_progress(subscribers, watch_hours, shorts_views_90d):
    subs = max(0, int(subscribers or 0))
    watch = max(0.0, float(watch_hours or 0))
    shorts = max(0, int(shorts_views_90d or 0))

    def path(subs_target, watch_target=0, shorts_target=0):
        parts = [min(1.0, subs / subs_target if subs_target else 0.0)]
        if watch_target:
            parts.append(min(1.0, watch / watch_target))
        if shorts_target:
            parts.append(min(1.0, shorts / shorts_target))
        return round(min(parts), 4)

    watch_path = {
        "label": "1,000 subscribers + 4,000 public watch hours (12 months)",
        "progress": path(MONETISATION["subscribers"], watch_target=MONETISATION["watch_hours_12m"]),
        "gap": {
            "subscribers": max(0, MONETISATION["subscribers"] - subs),
            "watch_hours": round(max(0.0, MONETISATION["watch_hours_12m"] - watch), 1),
        },
    }
    shorts_path = {
        "label": "1,000 subscribers + 10M qualified Shorts views (90 days)",
        "progress": path(
            MONETISATION["subscribers"], shorts_target=MONETISATION["shorts_views_90d"]
        ),
        "gap": {
            "subscribers": max(0, MONETISATION["subscribers"] - subs),
            "shorts_views": max(0, MONETISATION["shorts_views_90d"] - shorts),
        },
    }
    best = max(
        (("watch_hours", watch_path), ("shorts_views", shorts_path)),
        key=lambda item: item[1]["progress"],
    )
    return {
        "subscribers": subs,
        "watch_hours_12m": round(watch, 1),
        "shorts_views_90d": shorts,
        "thresholds": dict(MONETISATION),
        "paths": {"watch_hours": watch_path, "shorts_views": shorts_path},
        "best_path": best[0],
        "progress": best[1]["progress"],
        "eligible": bool(
            subs >= MONETISATION["subscribers"]
            and (
                watch >= MONETISATION["watch_hours_12m"]
                or shorts >= MONETISATION["shorts_views_90d"]
            )
        ),
    }


def build_recommendations(
    progress, videos, top, analytics_available=True, cohort=None, subscriber_growth=None
):
    recommendations = []
    cohort = cohort or {}
    shorts = [video for video in videos if (video.get("format") or "landscape") == "short"]
    comments_per_1k = 0.0
    if videos:
        views = sum(max(1, int(video.get("views") or 0)) for video in videos)
        comments = sum(int(video.get("comments") or 0) for video in videos)
        comments_per_1k = round(comments / views * 1000, 2)

    known_topics = [row for row in top or [] if row.get("topic") != "Other"]
    if known_topics:
        best_topic = known_topics[0]
        recommendations.append(
            f"Most-viewed recent topic: {best_topic['topic']} ({best_topic['views']} views). "
            "Keep a broad UK news mix and lead with the strongest story, whatever the topic."
        )
    else:
        recommendations.append(
            "Keep a broad UK news mix across politics, economy, health, local, technology, "
            "weather and sport. Sport is one category, not the default lead."
        )
    if shorts:
        recommendations.append(
            "Use Shorts as the discovery engine: lead with a 2-second true stake, then an "
            "open loop and a 45-55 second payoff. Do not make the Short a trailer for the long video."
        )
    if comments_per_1k < 2:
        recommendations.append(
            "Comments are under-used. End every Short with one binary prediction question "
            "and pin the same question in the first comment."
        )
    subscriber_growth = subscriber_growth or {}
    best_topic = subscriber_growth.get("best_topic") or {}
    best_format = subscriber_growth.get("best_format") or {}
    if not subscriber_growth.get("total_subscribers_gained"):
        recommendations.append(
            "Views are not turning into subscribers in the measured sample. Every video "
            "needs one concrete reason to follow, delivered after the payoff, plus one ask; "
            "do not add repeated begging or a second competing call to action."
        )
    elif subscriber_growth.get("sample_sufficient") and best_topic:
        recommendations.append(
            f"Subscriber conversion is strongest on {best_topic['name']}: "
            f"{best_topic['conversion_per_1k']:.2f} subscribers per 1,000 views across "
            f"{best_topic['videos']} videos. Use it as the lead only when it is genuinely "
            "the strongest story, and place one subscription ask after the payoff."
        )
    if subscriber_growth.get("sample_sufficient") and best_format:
        recommendations.append(
            f"Subscriber conversion is strongest in {best_format['name']} "
            f"({best_format['conversion_per_1k']:.2f} per 1,000 views). Use that format "
            "as the discovery engine and point it to the daily briefing."
        )
    if progress["paths"]["watch_hours"]["progress"] < progress["paths"]["shorts_views"]["progress"]:
        recommendations.append(
            "The fastest YPP path is currently Shorts views. Post at least one Short daily "
            "from the strongest story, whatever the topic, and reuse the best long-form "
            "story as a 3-part Short series."
        )
    else:
        recommendations.append(
            "The fastest YPP path is currently watch hours. Tighten the landscape bulletin "
            "to 7-9 minutes, put the strongest UK news story first and cut slow intros."
        )
    if cohort.get("videos", 0) >= 3:
        basis = (
            "first-7-day views"
            if cohort.get("basis") == "first_7_days"
            else "views"
        )
        if cohort.get("confidence") == "low":
            recommendations.append(
                f"Recent data is not reliable enough to change strategy: {cohort['videos']} "
                f"videos average {cohort['average_views']:.0f} {basis}. Keep the UK-news-first "
                f"default and test one variable at a time until the 14-day cohort has at least "
                f"{MIN_COHORT_VIDEOS} videos, {MIN_COHORT_AVERAGE_VIEWS} average views and "
                "first-7-day analytics for both windows."
            )
        else:
            recent = (
                f"Recent {cohort['window_days']}-day cohort: {cohort['videos']} videos average "
                f"{cohort['average_views']:.0f} {basis}"
            )
            if cohort.get("previous_average_views"):
                recent += (
                    f" vs {cohort['previous_average_views']:.0f} in the previous window "
                    f"({cohort['trend']})."
                )
            else:
                recent += "."
            recommendations.append(recent)
            topics = [
                row for row in cohort.get("top_topics") or [] if row.get("name") != "Other"
            ]
            if (
                topics
                and topics[0].get("videos", 0) >= MIN_TOPIC_VIDEOS
                and topics[0].get("average_views", 0) >= MIN_TOPIC_AVERAGE_VIEWS
            ):
                recommendations.append(
                    f"Recent topic winner: {topics[0]['name']} averages "
                    f"{topics[0]['average_views']:.0f} views across "
                    f"{topics[0]['videos']} videos. Give it a regular slot."
                )
            weak = [
                row
                for row in topics
                if row.get("videos", 0) >= MIN_TOPIC_VIDEOS
                and row.get("average_views", 0) < cohort.get("average_views", 0) * 0.6
            ]
            if weak:
                recommendations.append(
                    f"Recent weak topic: {weak[-1]['name']} averages "
                    f"{weak[-1]['average_views']:.0f} views. Change the angle or deprioritise it."
                )
            formats = cohort.get("formats") or []
            if (
                len(formats) >= 2
                and formats[0].get("videos", 0) >= MIN_TOPIC_VIDEOS
                and formats[0].get("average_views", 0) >= MIN_TOPIC_AVERAGE_VIEWS
            ):
                recommendations.append(
                    f"Recent format winner: {formats[0]['name']} averages "
                    f"{formats[0]['average_views']:.0f} views. Use it as the discovery format."
                )
            patterns = cohort.get("title_patterns") or []
            if (
                patterns
                and patterns[0].get("videos", 0) >= MIN_TOPIC_VIDEOS
                and patterns[0].get("average_views", 0) >= MIN_TOPIC_AVERAGE_VIEWS
            ):
                recommendations.append(
                    f"Recent title pattern: {patterns[0]['pattern']} averages "
                    f"{patterns[0]['average_views']:.0f} views across "
                    f"{patterns[0]['videos']} videos."
                )
            if cohort.get("average_retention"):
                recommendations.append(
                    f"Recent median retention is {cohort['average_retention']:.1f}%. "
                    "If long-video retention is below 35%, cut the intro and tighten the first story."
                )
    if not analytics_available:
        recommendations.append(
            "Re-authorise YouTube with the yt-analytics.readonly scope so the agent can read "
            "watch time, retention and traffic sources. The Data API alone cannot prove watch hours."
        )
    recommendations.append(
        "Thumbnail rule: 2-4 words, one yellow keyword, one red badge. For Shorts use the "
        "person, place, team or stakes word, not the channel name."
    )
    recommendations.append(
        "Title rule: front-load the person/place/team and the consequence in the first 40 "
        "characters; use a question only when the video answers it."
    )
    return recommendations


def build_growth_brief(
    channel,
    videos,
    analytics,
    now=None,
    status="ok",
    error="",
    video_analytics=None,
    video_performance=None,
    traffic_sources=None,
    trend_brief=None,
):
    trend_brief = trend_brief or {}
    now = now or datetime.now(timezone.utc)
    analytics = analytics or {}
    videos = analysable_videos(videos)
    if video_analytics:
        for video in videos:
            video["analytics_7d"] = video_analytics.get(video.get("id"), {})
    if video_performance:
        for video in videos:
            video["analytics_28d"] = video_performance.get(video.get("id"), {})
    subscribers = int(channel.get("subscribers") or 0)
    progress = monetisation_progress(
        subscribers,
        analytics.get("watch_hours_12m"),
        analytics.get("shorts_views_90d"),
    )
    topics = top_topics(videos)
    ranked = sorted(videos, key=performance_score, reverse=True)
    baseline = performance_baseline(recent_videos(videos, now, days=28) or videos)
    best_videos = []
    weakest_videos = []
    best_count = max(1, min(5, len(ranked) - 1)) if ranked else 0
    for video in ranked[:best_count]:
        row = dict(video)
        row["diagnosis"] = video_diagnosis(row, baseline)
        best_videos.append(row)
    best_ids = {row.get("id") for row in best_videos if row.get("id")}
    weak_pool = [video for video in ranked if video.get("id") not in best_ids]
    if not weak_pool and ranked:
        weak_pool = ranked[-1:]
    for video in list(reversed(weak_pool[-3:])):
        row = dict(video)
        row["diagnosis"] = video_diagnosis(row, baseline)
        weakest_videos.append(row)
    performance_lessons = build_performance_lessons(best_videos, weakest_videos)
    cohort = build_cohort_summary(videos, now)
    recent = recent_videos(videos, now, days=cohort["window_days"])
    recent_topics = top_topics(recent) if cohort["confidence"] != "low" else topics
    ranked_recent = sorted(recent, key=video_score, reverse=True)
    subscriber_growth = subscriber_growth_scorecard(videos)
    recommendations = build_recommendations(
        progress,
        videos,
        topics,
        analytics_available=bool(analytics.get("available")),
        cohort=cohort,
        subscriber_growth=subscriber_growth,
    )
    priority = ["UK News"]
    for row in recent_topics:
        topic = row["topic"]
        if topic in {"Other", "Sport", "UK News"} or topic in priority:
            continue
        priority.append(topic)
        if len(priority) >= 4:
            break
    best_subscriber_topic = (subscriber_growth.get("best_topic") or {}).get("name")
    if (
        best_subscriber_topic
        and best_subscriber_topic not in {"Other", "Sport", "UK News"}
        and best_subscriber_topic not in priority
    ):
        priority.insert(1, best_subscriber_topic)
    for topic in ("Sport", "Politics", "Economy", "Health", "Local"):
        if len(priority) >= 5:
            break
        if topic not in priority:
            priority.append(topic)
    discovery = build_discovery(recent_topics, ranked_recent or ranked, trend_brief)
    top_recent = [
        row for row in cohort.get("top_topics") or [] if row.get("name") != "Other"
    ]
    editorial_brief = {
        "focus": (
            "UK-news-first with subscriber growth as the primary goal, sport as one part "
            "of the mix and a strong comment prompt"
        ),
        "priority_topics": priority[:5],
        "search_terms": discovery["search_terms"][:10],
        "trend_queries": [
            query.get("term")
            for query in (
                trend_brief.get("news_queries")
                or trend_brief.get("queries")
                or []
            )
            if query.get("term")
        ][:12],
        "trend_news": [
            {
                "term": query.get("term", ""),
                "title": (query.get("news") or [{}])[0].get("title", ""),
                "source": (query.get("news") or [{}])[0].get("source", ""),
                "url": (query.get("news") or [{}])[0].get("url", ""),
            }
            for query in (trend_brief.get("news_queries") or [])[:8]
        ],
        "trend_search_terms": list(trend_brief.get("recommended_search_terms") or [])[:12],
        "trend_guidance": trend_brief.get("guidance", ""),
        "recent_trend": cohort.get("trend", "flat"),
        "recent_confidence": cohort.get("confidence", "low"),
        "recent_sample_sufficient": cohort.get("sample_sufficient", False),
        "recent_top_topic": (
            top_recent[0]["name"] if cohort["confidence"] != "low" and top_recent else ""
        ),
        "lead_angle": (
            "Lead with the strongest UK news story. Sport is one category: use it when it "
            "is genuinely the biggest story, and never force a sport angle onto unrelated news."
        ),
        "hook_formula": (
            "4-8 word true stake, then an open loop. Example shape: 'NHS waiting lists just "
            "hit another record.' No greeting, no 'today', no fake shock."
        ),
        "thumbnail_formula": (
            "2-4 words, one yellow keyword, one red badge, high contrast. Put the person, "
            "place, team or consequence in the last word."
        ),
        "comment_question": (
            "Ask one binary priority or prediction question: 'Should this be the first fix?' "
            "or 'Would this change your vote?'. Avoid 'What do you think?'."
        ),
        "title_formula": (
            "Front-load the person, place or team and the stakes in the first 40 characters; "
            "keep the curiosity gap honest and pay it off in the video."
        ),
        "avoid": [
            "Generic 'UK news today' openings",
            "Clickbait the video cannot pay off",
            "Invented quotes, conflict or statistics",
            "Slow channel idents before the hook",
            "Sport-only framing of unrelated news",
        ],
        "performance_lessons": performance_lessons,
        "subscriber_strategy": {
            "primary_goal": "subscriber growth",
            "reason": (
                "One clear UK briefing every day, with the context that makes the "
                "headline make sense."
            ),
            "cta": "Subscribe to UK NOW for the daily UK briefing.",
            "short_cta": "Follow UK NOW for the daily UK briefings.",
            "rule": (
                "Earn the subscription after the payoff: give one concrete reason to "
                "follow, make one ask, and do not repeat the request throughout the video."
            ),
            "content_rule": (
                "Prefer a lead with a clear next step or unresolved consequence when it "
                "is genuinely the strongest story; it gives viewers a reason to return."
            ),
            "best_topic": best_subscriber_topic or "",
            "best_format": (subscriber_growth.get("best_format") or {}).get("name", ""),
            "sample_sufficient": subscriber_growth.get("sample_sufficient", False),
        },
    }
    return {
        "generated_at": now.isoformat(),
        "status": status,
        "error": error,
        "channel": channel,
        "monetisation": progress,
        "performance": {
            "videos_checked": len(videos),
            "best_videos": best_videos,
            "weakest_videos": weakest_videos,
            "performance_lessons": performance_lessons,
            "traffic_sources": traffic_sources or [],
            "format_mix": format_mix(videos),
            "average_views": round(
                sum(int(video.get("views") or 0) for video in videos) / len(videos), 1
            )
            if videos
            else 0,
            "recent_cohort": cohort,
            "video_scorecard": build_video_scorecard(videos, now),
        },
        "insights": {
            "top_topics": topics,
            "subscriber_growth": subscriber_growth,
            "analytics_available": bool(analytics.get("available")),
            "analytics_error": analytics.get("error", ""),
        },
        "subscriber_growth": subscriber_growth,
        "recommendations": recommendations,
        "editorial_brief": editorial_brief,
        "upload_policy": build_upload_policy(),
        "discovery": discovery,
        "promotion": build_promotion(),
        "trend_brief": trend_brief,
    }


def get_youtube():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials(
        token=None,
        refresh_token=env("YOUTUBE_REFRESH_TOKEN"),
        token_uri=TOKEN_URI,
        client_id=env("YOUTUBE_CLIENT_ID"),
        client_secret=env("YOUTUBE_CLIENT_SECRET"),
        scopes=[YOUTUBE_SCOPE],
    )
    return build("youtube", "v3", credentials=credentials, cache_discovery=False)


def get_analytics():
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    credentials = Credentials(
        token=None,
        refresh_token=env("YOUTUBE_REFRESH_TOKEN"),
        token_uri=TOKEN_URI,
        client_id=env("YOUTUBE_CLIENT_ID"),
        client_secret=env("YOUTUBE_CLIENT_SECRET"),
        scopes=[ANALYTICS_SCOPE],
    )
    return build("youtubeAnalytics", "v2", credentials=credentials, cache_discovery=False)


def fetch_channel(youtube):
    response = (
        youtube.channels()
        .list(part="snippet,statistics,contentDetails", mine=True)
        .execute()
    )
    items = response.get("items") or []
    if not items:
        return {}, []
    item = items[0]
    snippet = item.get("snippet") or {}
    stats = item.get("statistics") or {}
    uploads = ((item.get("contentDetails") or {}).get("relatedPlaylists") or {}).get(
        "uploads", ""
    )
    channel = {
        "id": item.get("id", ""),
        "title": snippet.get("title", ""),
        "subscribers": int(stats.get("subscriberCount") or 0),
        "views": int(stats.get("viewCount") or 0),
        "videos": int(stats.get("videoCount") or 0),
        "uploads_playlist": uploads,
    }
    return channel, fetch_videos(youtube, uploads)


def fetch_videos(youtube, uploads_playlist, limit=50):
    if not uploads_playlist:
        return []
    video_ids = []
    request = youtube.playlistItems().list(
        part="contentDetails", playlistId=uploads_playlist, maxResults=50
    )
    while request and len(video_ids) < limit:
        response = request.execute()
        for item in response.get("items") or []:
            video_id = (item.get("contentDetails") or {}).get("videoId")
            if video_id and video_id not in video_ids:
                video_ids.append(video_id)
        request = youtube.playlistItems().list_next(request, response)
    if not video_ids:
        return []
    response = (
        youtube.videos()
        .list(
            part="snippet,statistics,contentDetails",
            id=",".join(video_ids[:limit]),
            maxResults=limit,
        )
        .execute()
    )
    videos = []
    for item in response.get("items") or []:
        snippet = item.get("snippet") or {}
        stats = item.get("statistics") or {}
        details = item.get("contentDetails") or {}
        duration = parse_duration(details.get("duration"))
        title = snippet.get("title", "")
        videos.append(
            {
                "id": item.get("id", ""),
                "title": title,
                "published_at": snippet.get("publishedAt", ""),
                "views": int(stats.get("viewCount") or 0),
                "likes": int(stats.get("likeCount") or 0),
                "comments": int(stats.get("commentCount") or 0),
                "duration_seconds": duration,
                "format": classify_format(duration),
                "topic": infer_topic(title),
                "url": f"https://youtu.be/{item.get('id', '')}",
            }
        )
    return videos


def analytics_rows(analytics, **kwargs):
    response = analytics.reports().query(ids="channel==MINE", **kwargs).execute()
    headers = [header.get("name") for header in response.get("columnHeaders") or []]
    return [dict(zip(headers, row)) for row in response.get("rows") or []]


def fetch_analytics(analytics):
    today = datetime.now(timezone.utc).date()
    start_365 = (today - timedelta(days=365)).isoformat()
    start_90 = (today - timedelta(days=90)).isoformat()
    end = today.isoformat()
    result = {"available": False, "watch_hours_12m": None, "shorts_views_90d": None}
    try:
        totals = analytics_rows(
            analytics,
            startDate=start_365,
            endDate=end,
            metrics=(
                "views,estimatedMinutesWatched,averageViewDuration,"
                "averageViewPercentage,subscribersGained,subscribersLost"
            ),
        )
        if totals:
            row = totals[0]
            minutes = float(row.get("estimatedMinutesWatched") or 0)
            result.update(
                {
                    "available": True,
                    "views_12m": int(row.get("views") or 0),
                    "watch_hours_12m": round(minutes / 60, 1),
                    "average_view_duration": float(row.get("averageViewDuration") or 0),
                    "average_view_percentage": float(row.get("averageViewPercentage") or 0),
                    "subscribers_gained": int(row.get("subscribersGained") or 0),
                    "subscribers_lost": int(row.get("subscribersLost") or 0),
                }
            )
    except Exception as ex:
        result["error"] = str(ex)
        return result
    try:
        shorts = analytics_rows(
            analytics,
            startDate=start_90,
            endDate=end,
            metrics="views",
            dimensions="creatorContentType",
        )
        result["shorts_views_90d"] = sum(
            int(row.get("views") or 0)
            for row in shorts
            if str(row.get("creatorContentType", "")).upper() == "SHORTS"
        )
    except Exception as ex:
        result["shorts_error"] = str(ex)
    return result


def fetch_video_analytics(analytics, videos, now=None, limit=30, window_days=7):
    """Best-effort first-window analytics for the most recent videos."""
    now = now or datetime.now(timezone.utc)
    result = {}
    for video in videos:
        if len(result) >= limit:
            break
        video_id = video.get("id")
        published = parse_published_at(video)
        if not video_id or not published:
            continue
        age = max(0.0, (now - published).total_seconds() / 86400)
        if age < 0.5:
            continue
        end = min(now, published + timedelta(days=window_days))
        if end <= published:
            continue
        try:
            rows = analytics_rows(
                analytics,
                startDate=published.date().isoformat(),
                endDate=end.date().isoformat(),
                metrics=(
                    "views,estimatedMinutesWatched,averageViewDuration,"
                    "averageViewPercentage,subscribersGained,subscribersLost,"
                    "likes,comments,shares"
                ),
                filters=f"video=={video_id}",
            )
        except Exception as ex:
            result[video_id] = {"error": str(ex), "window_days": round(min(age, window_days), 1)}
            continue
        if not rows:
            continue
        row = rows[0]
        result[video_id] = {
            "window_days": round(min(age, window_days), 1),
            "views": int(row.get("views") or 0),
            "estimatedMinutesWatched": float(row.get("estimatedMinutesWatched") or 0),
            "averageViewDuration": float(row.get("averageViewDuration") or 0),
            "averageViewPercentage": float(row.get("averageViewPercentage") or 0),
            "subscribersGained": int(row.get("subscribersGained") or 0),
            "subscribersLost": int(row.get("subscribersLost") or 0),
            "likes": int(row.get("likes") or 0),
            "comments": int(row.get("comments") or 0),
            "shares": int(row.get("shares") or 0),
        }
    return result


def fetch_video_performance(analytics, days=28, limit=50):
    """Lifetime-to-window analytics for the most-viewed videos."""
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=days)).isoformat()
    try:
        rows = analytics_rows(
            analytics,
            startDate=start,
            endDate=today.isoformat(),
            metrics=(
                "views,estimatedMinutesWatched,averageViewDuration,"
                "averageViewPercentage,likes,comments,shares,"
                "subscribersGained,subscribersLost"
            ),
            dimensions="video",
            sort="-views",
            maxResults=limit,
        )
    except Exception as ex:
        print(f"::warning::Video performance analytics unavailable: {ex}")
        return {}
    result = {}
    for row in rows:
        video_id = str(row.get("video") or "")
        if not video_id:
            continue
        result[video_id] = {
            "window_days": days,
            "views": int(row.get("views") or 0),
            "estimatedMinutesWatched": float(row.get("estimatedMinutesWatched") or 0),
            "averageViewDuration": float(row.get("averageViewDuration") or 0),
            "averageViewPercentage": float(row.get("averageViewPercentage") or 0),
            "likes": int(row.get("likes") or 0),
            "comments": int(row.get("comments") or 0),
            "shares": int(row.get("shares") or 0),
            "subscribersGained": int(row.get("subscribersGained") or 0),
            "subscribersLost": int(row.get("subscribersLost") or 0),
        }
    return result


def fetch_traffic_sources(analytics, days=28):
    today = datetime.now(timezone.utc).date()
    start = (today - timedelta(days=days)).isoformat()
    try:
        rows = analytics_rows(
            analytics,
            startDate=start,
            endDate=today.isoformat(),
            metrics="views,estimatedMinutesWatched",
            dimensions="insightTrafficSourceType",
            sort="-views",
        )
    except Exception as ex:
        print(f"::warning::Traffic-source analytics unavailable: {ex}")
        return []
    return [
        {
            "source": str(row.get("insightTrafficSourceType") or "UNKNOWN"),
            "views": int(row.get("views") or 0),
            "watch_minutes": round(float(row.get("estimatedMinutesWatched") or 0), 1),
        }
        for row in rows
    ]


def baseline_brief(status, error="", trend_brief=None):
    return build_growth_brief(
        {"subscribers": 0, "views": 0, "videos": 0},
        [],
        {"available": False, "error": error},
        status=status,
        error=error,
        trend_brief=trend_brief,
    )


def main():
    trends = fetch_trends(limit=20)
    x_trends = fetch_twitter_trends(limit=50)
    trend_brief = build_trend_brief(trends, x_trends=x_trends)
    print(
        f"Trends: {len(trends)} Google queries, {len(x_trends)} X topics, "
        f"{len(trend_brief.get('recommended_search_terms') or [])} recommended terms"
    )
    missing = [
        name
        for name in ("YOUTUBE_CLIENT_ID", "YOUTUBE_CLIENT_SECRET", "YOUTUBE_REFRESH_TOKEN")
        if not env(name)
    ]
    if missing:
        print(f"::warning::YouTube growth agent skipped: missing {', '.join(missing)}")
        if not (DATA / "youtube-performance.json").exists():
            brief = baseline_brief("no_credentials", trend_brief=trend_brief)
            write_json(DATA / "youtube-performance.json", brief)
            write_json(DATA / "growth-brief.json", brief)
        return 0

    try:
        youtube = get_youtube()
        channel, videos = fetch_channel(youtube)
    except Exception as ex:
        print(f"::warning::YouTube growth agent could not read the channel: {ex}")
        brief = baseline_brief("error", str(ex), trend_brief=trend_brief)
        write_json(DATA / "youtube-performance.json", brief)
        write_json(DATA / "growth-brief.json", brief)
        return 0

    analytics = {"available": False, "watch_hours_12m": None, "shorts_views_90d": None}
    analytics_service = None
    try:
        analytics_service = get_analytics()
        analytics = fetch_analytics(analytics_service)
    except Exception as ex:
        analytics["error"] = str(ex)
        print(f"::warning::YouTube Analytics unavailable: {ex}")

    video_analytics = {}
    video_performance = {}
    traffic_sources = []
    if analytics_service:
        try:
            video_analytics = fetch_video_analytics(analytics_service, videos)
        except Exception as ex:
            print(f"::warning::Per-video analytics unavailable: {ex}")
        try:
            video_performance = fetch_video_performance(analytics_service)
        except Exception as ex:
            print(f"::warning::Video performance analytics unavailable: {ex}")
        try:
            traffic_sources = fetch_traffic_sources(analytics_service)
        except Exception as ex:
            print(f"::warning::Traffic-source analytics unavailable: {ex}")

    brief = build_growth_brief(
        channel,
        videos,
        analytics,
        video_analytics=video_analytics,
        video_performance=video_performance,
        traffic_sources=traffic_sources,
        trend_brief=trend_brief,
    )
    write_json(DATA / "youtube-performance.json", brief)
    write_json(DATA / "growth-brief.json", brief)
    OUT.mkdir(exist_ok=True)
    write_json(OUT / "growth-brief.json", brief)
    print(
        json.dumps(
            {
                "status": brief["status"],
                "subscribers": brief["channel"].get("subscribers", 0),
                "monetisation_progress": brief["monetisation"]["progress"],
                "best_path": brief["monetisation"]["best_path"],
                "videos_checked": brief["performance"]["videos_checked"],
                "recent_cohort": brief["performance"]["recent_cohort"]["videos"],
                "recent_trend": brief["performance"]["recent_cohort"]["trend"],
                "video_analytics": len(video_analytics),
                "analytics": brief["insights"]["analytics_available"],
                "trends": len(trends),
                "trend_terms": len(trend_brief.get("recommended_search_terms") or []),
            }
        )
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
