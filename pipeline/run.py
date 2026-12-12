import os
import json
import re
import time
import hashlib
import pathlib
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import parse_qs, quote_plus, urljoin, urlparse
from zoneinfo import ZoneInfo

import feedparser
import requests

API = os.environ.get("UKNOW_API_URL", "").rstrip("/")
TOKEN = os.environ.get("UKNOW_ADMIN_TOKEN", "")
GEMINI = os.environ.get("GEMINI_API_KEY", "")
USE_RSS_IMAGES = os.environ.get("USE_RSS_IMAGES", "").strip().lower() in {"1", "true", "yes"}
OUT = pathlib.Path("output")
OUT.mkdir(exist_ok=True)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
USER_AGENT = "UKNOWNewsroomBot/1.0 (+https://github.com/)"
GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-GB&gl=GB&ceid=GB:en"
BING_NEWS_RSS = "https://www.bing.com/news/search?q={query}&format=rss&mkt=en-GB&setlang=en-gb"
FEEDS = [
    ("BBC News", "https://feeds.bbci.co.uk/news/uk/rss.xml"),
    ("Sky News", "https://feeds.skynews.com/feeds/rss/uk.xml"),
    ("GOV.UK", "https://www.gov.uk/search/news-and-communications.atom"),
    ("The Independent", "https://www.independent.co.uk/news/uk/rss"),
    ("ONS", "https://www.ons.gov.uk/releasecalendar?rss&highlight=true&limit=10&page=1&release-type=type-published&sort=date-newest"),
    ("Met Office", "https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/UK"),
]
UK_TZ = ZoneInfo("Europe/London")


def uk_today(now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(UK_TZ).date()


def published_uk_date(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            value = datetime(*parsed[:6], tzinfo=timezone.utc)
            return value.astimezone(UK_TZ).date()
        except (TypeError, ValueError, OverflowError):
            pass
    raw = entry.get("published") or entry.get("updated") or ""
    if not raw:
        return None
    try:
        value = parsedate_to_datetime(raw)
    except (TypeError, ValueError):
        try:
            value = datetime.fromisoformat(str(raw).replace("Z", "+00:00"))
        except ValueError:
            return None
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(UK_TZ).date()


def is_published_today(entry, today=None):
    return published_uk_date(entry) == (today or uk_today())


def clean(value):
    text = unescape(value or "")
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", text)).strip()


CATEGORY_RULES = [
    ("Politics", re.compile(r"\b(parliament|government|minister|mp|election|labour|conservative|westminster|policy|bill|commons|lords|downing street)\b", re.I)),
    ("Economy", re.compile(r"\b(inflation|econom|bank of england|interest rate|jobs|employment|housing|cost of living|pound|budget|tax|wages|mortgage)\b", re.I)),
    ("Health", re.compile(r"\b(nhs|health|hospital|doctor|medicine|mental health|ambulance|care)\b", re.I)),
    ("Weather", re.compile(r"\b(weather|storm|rain|snow|flood|met office|temperature|heatwave|wind)\b", re.I)),
    ("Technology", re.compile(r"\b(tech|artificial intelligence|\bai\b|software|cyber|google|apple|microsoft|data|online)\b", re.I)),
    ("Local", re.compile(r"\b(manchester|birmingham|leeds|liverpool|glasgow|cardiff|belfast|london|scotland|wales|northern ireland|city|county|council)\b", re.I)),
]


def category_for(story):
    text = f"{story.get('title', '')} {story.get('summary', '')}"
    for name, pattern in CATEGORY_RULES:
        if pattern.search(text):
            return name
    return "UK News"


def entry_image(entry, base):
    def usable(url, kind=""):
        if not url:
            return ""
        if kind and not str(kind).startswith("image/"):
            return ""
        return urljoin(base, url)

    for media in entry.get("media_content", []) or []:
        if str(media.get("medium", "image")).lower() not in ("", "image"):
            continue
        url = usable(media.get("url"), media.get("type", ""))
        if url:
            return url
    for thumb in entry.get("media_thumbnail", []) or []:
        url = usable(thumb.get("url"))
        if url:
            return url
    for enclosure in entry.get("enclosures", []) or []:
        if not str(enclosure.get("type", "")).startswith("image/"):
            continue
        url = usable(enclosure.get("href"))
        if url:
            return url
    for link in entry.get("links", []) or []:
        if link.get("rel") == "enclosure" and str(link.get("type", "")).startswith("image/"):
            url = usable(link.get("href"))
            if url:
                return url
    html = "".join((content.get("value", "") or "") for content in entry.get("content", []) or [])
    html += entry.get("summary", "") or ""
    match = re.search(r'<img[^>]+src=["\']([^"\']+)', html, re.I)
    return urljoin(base, match.group(1)) if match else ""


def collect():
    rows = []
    seen = set()
    for source, url in FEEDS:
        try:
            response = requests.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            for entry in feed.entries[:15]:
                link = entry.get("link", "")
                title = clean(entry.get("title", ""))
                if not title or not link or link in seen:
                    continue
                seen.add(link)
                published = entry.get("published", entry.get("updated", ""))
                summary = clean(entry.get("summary", ""))[:700]
                sid = hashlib.sha256(link.encode()).hexdigest()[:24]
                row = {
                    "id": sid,
                    "title": title,
                    "source": source,
                    "url": link,
                    "summary": summary,
                    "published_at": published,
                    "image": entry_image(entry, link) if USE_RSS_IMAGES else "",
                }
                row["category"] = category_for(row)
                rows.append(row)
        except Exception as ex:
            print("Feed error", source, ex)
    return rows


def direct_article_link(link):
    if "bing.com/news/apiclick.aspx" in link:
        target = parse_qs(urlparse(link).query).get("url", [""])[0]
        return target or link
    return link


def collect_query(query):
    query = (query or "").strip()
    if not query:
        return []
    today = uk_today()
    rows = []
    seen = set()
    for feed_url in (
        BING_NEWS_RSS.format(query=quote_plus(query)),
        GOOGLE_NEWS_RSS.format(query=quote_plus(query)),
    ):
        skipped = 0
        try:
            response = requests.get(feed_url, timeout=25, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            for entry in feed.entries[:20]:
                link = direct_article_link(entry.get("link", ""))
                title = clean(entry.get("title", ""))
                if not title or not link or link in seen:
                    continue
                if not is_published_today(entry, today):
                    skipped += 1
                    continue
                seen.add(link)
                source = entry.get("source") or {}
                source_name = clean(source.get("title", "")) if isinstance(source, dict) else ""
                if not source_name:
                    source_name = urlparse(link).netloc.removeprefix("www.") or "Research source"
                row = {
                    "id": hashlib.sha256(link.encode()).hexdigest()[:24],
                    "title": title,
                    "source": source_name,
                    "url": link,
                    "summary": clean(entry.get("summary", ""))[:700],
                    "published_at": entry.get("published", entry.get("updated", "")),
                    "image": "",
                }
                row["category"] = category_for(row)
                rows.append(row)
            print(
                f"Research feed {urlparse(feed_url).netloc}: kept {len(rows)} for {today}, "
                f"skipped {skipped} older or undated"
            )
        except Exception as ex:
            print("Research feed error", ex)
        if rows:
            break
    return rows


def meta_value(page, names):
    for name in names:
        escaped = re.escape(name)
        patterns = (
            rf'<meta[^>]+(?:property|name)=["\']{escaped}["\'][^>]*content=["\']([^"\']*)',
            rf'<meta[^>]+content=["\']([^"\']*)["\'][^>]*(?:property|name)=["\']{escaped}["\']',
        )
        for pattern in patterns:
            match = re.search(pattern, page, re.I)
            if match:
                return clean(match.group(1))
    return ""


def collect_article(url, title="", supplied_summary=""):
    if not url:
        raise RuntimeError("A research article URL is required")
    page = ""
    final_url = url
    try:
        response = requests.get(
            url,
            timeout=25,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"},
            allow_redirects=True,
        )
        response.raise_for_status()
        final_url = response.url
        page = response.text[:2_000_000]
    except Exception as ex:
        print("Research article fetch failed:", ex)
        if not title:
            raise RuntimeError("Could not fetch the research article") from ex

    title_match = re.search(r"<title[^>]*>([\s\S]*?)</title>", page, re.I)
    page_title = (
        meta_value(page, ("og:title", "twitter:title"))
        or clean(title_match.group(1) if title_match else "")
    )
    generic = not page_title or page_title.lower() in {"google news", "news"}
    if title and (generic or "news.google.com" in urlparse(final_url).netloc):
        headline = title
    else:
        headline = page_title or title
    if not headline:
        raise RuntimeError("The research article did not expose a usable headline")
    summary = (
        meta_value(page, ("og:description", "description", "twitter:description"))
        or supplied_summary
        or ""
    )[:700]
    source = meta_value(page, ("og:site_name", "application-name"))
    if not source:
        source = urlparse(final_url).netloc.removeprefix("www.") or "Research source"
    row = {
        "id": hashlib.sha256(final_url.encode()).hexdigest()[:24],
        "title": headline,
        "source": source,
        "url": final_url,
        "summary": summary,
        "published_at": meta_value(
            page, ("article:published_time", "date", "pubdate", "datePublished")
        ),
        "image": "",
    }
    row["category"] = category_for(row)
    return row


def collect_research(query="", url="", title="", summary=""):
    if url:
        return [collect_article(url, title, summary)]
    return collect_query(query)


def save_stories(stories):
    (OUT / "stories.json").write_text(json.dumps(stories, indent=2, ensure_ascii=False))
    if not API:
        return
    if not TOKEN:
        raise RuntimeError("UKNOW_ADMIN_TOKEN is required when UKNOW_API_URL is set")
    response = requests.post(
        API + "/api/stories/ingest",
        headers={**HEADERS, "Content-Type": "application/json"},
        json={"stories": stories},
        timeout=60,
    )
    response.raise_for_status()


def strip_fences(text):
    text = (text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9]*\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def as_text(value):
    return value.strip() if isinstance(value, str) else ""


def trim_words(text, limit, ellipsis="…"):
    words = str(text or "").split()
    if len(words) <= limit:
        return " ".join(words)
    return " ".join(words[:limit]).rstrip(" ,;:") + ellipsis


def first_sentences(text, max_words, ellipsis="…"):
    text = clean(text)
    if not text:
        return ""
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]
    selected = []
    count = 0
    for sentence in sentences:
        words = sentence.split()
        if selected and count + len(words) > max_words:
            break
        if not selected and len(words) > max_words:
            return trim_words(sentence, max_words, ellipsis)
        selected.append(sentence)
        count += len(words)
    return " ".join(selected).strip()


def fallback_narration(story, short=False):
    title = clean(story.get("title") or story.get("headline") or "")
    source = clean(story.get("source") or story.get("source_name") or "")
    detail = first_sentences(story.get("summary"), 45 if short else 90, ellipsis=".")
    if detail and detail.lower().rstrip(".") == title.lower().rstrip("."):
        detail = ""
    lead = f"{source} reports: " if source else ""
    if detail:
        text = f"{lead}{detail}"
        return text if short else f"{text} The original report has the full details."
    if title:
        if short:
            return f"{lead}{title}. The original report has more detail."
        return f"{lead}{title}. The original report has the full details; we are checking the latest information."
    return "The original report has more detail."


def short_intro_line(first, count, research=False, specific=False):
    hook = (first.get("headline") or "UK NOW Daily News").rstrip(".!?")
    number = {1: "One", 2: "Two", 3: "Three"}.get(count, str(count))
    label = "story" if count == 1 else "stories"
    if specific:
        return f"One research story in under a minute. {hook}."
    if research:
        return f"{number} research {label} in under a minute. First: {hook}."
    return f"{number} {label} in under a minute. First: {hook}."


def thumbnail_text_for(script, stories=None):
    raw = (
        script.get("thumbnail_text")
        or script.get("short_title")
        or ((stories or [{}])[0].get("headline") if stories else "")
        or script.get("title")
        or "UK NOW"
    )
    raw = re.sub(r"^(research briefing|uk news today|uk now)\s*[:\-]\s*", "", raw, flags=re.I)
    words = re.findall(r"[A-Za-z0-9£$%'’\-]+", raw)
    return " ".join(words[:5])[:42].strip()


def hook_for(story):
    headline = (story.get("headline") or story.get("title") or "UK NOW Daily News").strip()
    return headline.rstrip(".!?") + "."


def compact_short_row(story):
    summary = story.get("summary") or story.get("narration", "")
    return {
        **story,
        "narration": fallback_narration(
            {
                "headline": story.get("headline"),
                "summary": summary,
                "source_name": story.get("source_name"),
            },
            short=True,
        ),
        "points": (story.get("points") or [])[:1],
        "why_it_matters": story.get("why_it_matters", ""),
    }


def normalise_script(script, stories, research=False, specific=False):
    if not isinstance(script, dict):
        raise RuntimeError("Gemini did not return a JSON object")

    by_url = {s["url"]: s.get("source") for s in stories if s.get("url")}
    by_headline = {s["title"].strip().lower(): s.get("source") for s in stories if s.get("title")}
    by_url_image = {s["url"]: s.get("image", "") for s in stories if s.get("url")}
    by_headline_image = {
        s["title"].strip().lower(): s.get("image", "") for s in stories if s.get("title")
    }
    by_url_summary = {s["url"]: s.get("summary", "") for s in stories if s.get("url")}
    by_headline_summary = {
        s["title"].strip().lower(): s.get("summary", "") for s in stories if s.get("title")
    }

    def normalise_story(raw):
        if not isinstance(raw, dict):
            return None
        headline = as_text(raw.get("headline") or raw.get("title"))
        narration = as_text(raw.get("narration"))
        if not headline or not narration:
            return None
        url = as_text(raw.get("source_url"))
        name = (
            as_text(raw.get("source_name"))
            or by_url.get(url)
            or by_headline.get(headline.lower())
            or ""
        )
        summary = (
            as_text(raw.get("summary"))
            or by_url_summary.get(url)
            or by_headline_summary.get(headline.lower())
            or ""
        )
        raw_points = raw.get("points")
        if isinstance(raw_points, str):
            raw_points = [raw_points]
        points = [as_text(item) for item in (raw_points or []) if as_text(item)][:3]
        return {
            "headline": headline,
            "narration": narration,
            "source_name": name,
            "source_url": url,
            "caveat": as_text(raw.get("caveat")),
            "summary": summary,
            "category": as_text(raw.get("category"))
            or category_for({"title": headline, "summary": summary}),
            "points": points,
            "why_it_matters": as_text(raw.get("why_it_matters") or raw.get("why")),
            "image_url": ""
            if not USE_RSS_IMAGES
            else (
                as_text(raw.get("image_url"))
                or by_url_image.get(url)
                or by_headline_image.get(headline.lower())
                or ""
            ),
        }

    story_rows = [s for s in (normalise_story(x) for x in script.get("stories", []) or []) if s]
    if not story_rows:
        raise RuntimeError("Gemini returned no usable stories")

    clip_rows = [s for s in (normalise_story(x) for x in script.get("short_clips", []) or []) if s]
    if clip_rows:
        clip_rows = [
            {**row, "narration": first_sentences(row["narration"], 55, ellipsis=".")}
            for row in clip_rows
        ]
    else:
        clip_rows = [compact_short_row(row) for row in story_rows[:3]]

    first = story_rows[0] if story_rows else {"headline": "UK NOW Daily News"}
    hook = as_text(script.get("hook")) or hook_for(first)
    short_hook = as_text(script.get("short_hook"))
    intro = as_text(script.get("intro")) or (
        "A focused research briefing." if research else "The latest UK headlines."
    )
    if hook and hook.lower() not in intro.lower():
        intro = f"{hook} {intro}"
    short_intro = as_text(script.get("short_intro")) or short_intro_line(
        first, len(clip_rows), research=research, specific=specific
    )
    if short_hook and short_hook.lower() not in short_intro.lower():
        short_intro = f"{short_hook} {short_intro}"
    return {
        "title": as_text(script.get("title"))
        or (f"Research briefing: {first['headline']}" if research else "UK NOW Daily News"),
        "intro": intro,
        "hook": hook,
        "youtube_title": as_text(script.get("youtube_title"))[:90],
        "thumbnail_text": thumbnail_text_for(script, story_rows),
        "stories": story_rows,
        "outro": as_text(script.get("outro"))
        or (
            "That is your research briefing. Check the original sources before sharing."
            if research
            else "That is your UK NOW briefing."
        ),
        "short_title": as_text(script.get("short_title")) or first["headline"],
        "short_intro": short_intro,
        "short_hook": short_hook or as_text(script.get("hook")),
        "short_outro": as_text(script.get("short_outro"))
        or (
            "Follow UK NOW for more research briefings."
            if research
            else "Follow UK NOW for tomorrow's briefing."
        ),
        "short_clips": clip_rows[:1] if specific else clip_rows[:3],
    }


def fallback_script(stories, focus="", research=False, specific=False):
    limit = 1 if specific else 3 if research else 10
    selected = stories[:limit]
    sources = ", ".join(dict.fromkeys(s["source"] for s in selected if s.get("source")))

    def story_row(story, short=False):
        source = story.get("source", "")
        return {
            "headline": story["title"],
            "narration": fallback_narration(story, short=short),
            "source_name": source,
            "source_url": story.get("url", ""),
            "caveat": "Headline-based draft; verify the original source before publication.",
            "summary": story.get("summary", ""),
            "category": story.get("category") or category_for(story),
            "points": [],
            "why_it_matters": "",
            "image_url": story.get("image", "") if USE_RSS_IMAGES else "",
        }

    short_rows = [story_row(s, short=True) for s in selected[:3]]
    top = short_rows[0]["headline"] if short_rows else "UK NOW Daily News"
    hook = hook_for(short_rows[0]) if short_rows else "The latest UK news, explained."
    short_hook = hook
    short_intro = (
        short_intro_line(
            short_rows[0],
            len(short_rows),
            research=research,
            specific=specific,
        )
        if short_rows
        else f"Three stories in under a minute. First: {top}."
    )
    intro = (
        f"A focused research briefing from {sources}." if research and sources
        else "A focused research briefing." if research
        else f"The latest UK headlines from {sources}." if sources
        else "The latest UK headlines."
    )
    return {
        "title": f"Research briefing: {top}" if research else "UK NOW Daily News",
        "intro": f"{hook} {intro}",
        "hook": hook,
        "youtube_title": "",
        "thumbnail_text": thumbnail_text_for({"thumbnail_text": top}),
        "stories": [story_row(s) for s in selected],
        "outro": (
            "That is your research briefing. Check the original sources before sharing."
            if research
            else "That is your UK NOW briefing. Check the original sources before sharing."
        ),
        "short_title": top,
        "short_intro": f"{short_hook} {short_intro}",
        "short_hook": short_hook,
        "short_outro": (
            "Follow UK NOW for more research briefings."
            if research
            else "Follow UK NOW for tomorrow's briefing."
        ),
        "short_clips": short_rows,
    }


def gemini_models():
    if not GEMINI:
        return []
    try:
        response = requests.get(
            "https://generativelanguage.googleapis.com/v1beta/models",
            params={"key": GEMINI},
            timeout=30,
        )
        response.raise_for_status()
        names = []
        for item in response.json().get("models", []):
            methods = (
                item.get("supportedGenerationMethods")
                or item.get("supported_generation_methods")
                or []
            )
            name = str(item.get("name", "")).removeprefix("models/")
            if not name or "generateContent" not in methods:
                continue
            if any(word in name.lower() for word in ("tts", "embedding", "image", "veo", "aqa")):
                continue
            names.append(name)
        names.sort(
            key=lambda name: (
                0
                if "flash" in name and "lite" not in name
                else 1
                if "pro" in name
                else 2
                if "flash" in name
                else 3,
                0 if "preview" not in name else 1,
                name,
            )
        )
        return names
    except Exception as ex:
        print("Gemini model list unavailable:", type(ex).__name__)
        return []


def load_feedback():
    path = pathlib.Path("frontend/data/feedback.json")
    try:
        items = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    reasons = []
    for item in items if isinstance(items, list) else []:
        reason = str((item or {}).get("reason", "")).strip()
        if reason:
            reasons.append(reason)
    return reasons[:20]


def gemini_script(stories, focus="", research=False, specific=False):
    if not GEMINI:
        return fallback_script(stories, focus, research=research, specific=specific)
    selected = stories[:1] if specific else stories[:3] if research else stories[:12]
    feedback = load_feedback()
    feedback_block = ""
    if feedback:
        feedback_block = (
            "\nRecent editorial rejection feedback. Do not repeat these mistakes:\n"
            + "\n".join(f"- {reason}" for reason in feedback)
            + "\n"
        )
    clip_count = 1 if specific else min(3, len(selected))
    if research:
        format_block = f"""Create an original focused research explainer video from the supplied research notes.
Use exactly {len(selected)} stor{'ies' if len(selected) != 1 else 'y'}. Each story needs 160-220 words of narration explaining what the research says, the method or context, what is still uncertain, and why it matters. Write a 20-30 second intro and a 15-20 second outro. Focus: {focus or 'the supplied research story'}.
The video should feel like a calm research briefing, not a news bulletin. Attribute every claim to the supplied source and distinguish findings, forecasts, allegations and opinion."""
    else:
        format_block = """Create an original 8-10 minute landscape news bulletin with 8 stories. Each story needs 110-135 words of narration explaining what happened, the context and why it matters. Write a 30-40 second intro and a 20-30 second outro. Focus: """ + (focus or "top UK developments") + "."
    prompt = f"""You are the editorial research assistant for UK NOW, a UK news explainer channel.
Use ONLY the supplied RSS titles and summaries as research notes. Do not invent facts, quotes, statistics, dates or context.
If a summary is insufficient, say so and avoid making a factual claim beyond the headline.
Write original British English copy. Do not quote or closely paraphrase the supplied summaries, and do not reproduce article text.
{format_block}
Write for a calm, warm human newsreader, not a press release. Use short, clear sentences, mostly 10-20 words, with one idea per sentence and gentle transitions. Leave room to breathe. Do not open every story with "According to..." or repeat the source name mechanically; attribute naturally once. Avoid urgency, exclamation marks, rhetorical questions, dramatic adjectives and long lists of numbers. Use British English and pronunciation-friendly phrasing; write names and organisations in full on first use where an abbreviation could be misread.
For each story include points (2-3 short factual bullets, max 18 words each) and why_it_matters (one calm sentence, max 30 words).
Also create a 45-65 second vertical Short for YouTube Shorts. The first two seconds must earn attention without misleading the viewer.
short_title: max 55 characters, accurate and specific, no clickbait, no emojis, no "you won't believe".
hook: one spoken sentence, 6-10 words, for the first 3 seconds. Lead with the most consequential fact or concrete stakes. No greeting, no slow welcome, no generic "today".
short_hook: one spoken sentence, 4-7 words, for the first 2 seconds of the Short. Make the viewer need the answer without misleading them.
youtube_title: max 90 characters, front-load the strongest UK search keyword and a curiosity gap. Accurate, specific, no clickbait, no emojis, no all-caps. Do not repeat "UK NOW".
thumbnail_text: 2-5 words, max 32 characters, concrete and high-contrast for mobile. No misleading claim, no emojis.
short_intro: 12-20 words (5-7 seconds), open with the strongest fact and promise what comes next. Do not open with a slow welcome or channel ident.
short_clips: {clip_count} vertical summar{'y' if clip_count == 1 else 'ies'} of 12-16 seconds each (30-40 words). Each needs headline, narration, points (1 short factual detail, max 14 words), why_it_matters (max 18 words), source_url, source_name and category.
short_outro: 8-14 words (3-5 seconds), ask viewers to follow for more research briefings or say which finding matters most. No false urgency. If possible, loop back to the opening hook.
Editorial standards:
- Attribute every factual claim to its source.
- Distinguish confirmed facts, allegations, forecasts and developing reports.
- Never invent quotes, reactions, eyewitnesses or statistics.
- Do not describe an accused person as guilty before conviction.
- Do not imply UK NOW has footage or images from the source.
- Avoid sensational or misleading headlines.
{feedback_block}
Return ONLY valid JSON with keys title, intro, hook, youtube_title, thumbnail_text, stories (array of objects with headline, narration, source_name, source_url, caveat, category, points, why_it_matters), outro, short_title, short_hook, short_intro, short_outro, short_clips (array of {clip_count} objects with headline, narration, source_name, source_url, category, points, why_it_matters).
Each story must include its source URL and one of these categories: Politics, Economy, Local, Health, Weather, Technology, UK News.
INPUT:
{json.dumps(selected, ensure_ascii=False)}"""
    configured = os.environ.get("GEMINI_MODEL", "").strip()
    discovered = gemini_models()
    if discovered:
        print("Gemini text models:", ", ".join(discovered))
    models = []
    for name in (
        configured,
        *discovered,
        "gemini-flash-latest",
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
    ):
        if name and name not in models:
            models.append(name)
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }

    last_error = None
    for model in models:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI}"
        for attempt in range(3):
            try:
                response = requests.post(url, json=payload, timeout=90)
            except requests.RequestException as ex:
                last_error = f"{model}: {ex}"
                time.sleep(2**attempt)
                continue
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = f"{model}: Gemini HTTP {response.status_code}"
                time.sleep(2**attempt)
                continue
            if response.status_code == 404:
                last_error = f"{model}: model not found"
                break
            try:
                response.raise_for_status()
            except requests.HTTPError as ex:
                last_error = f"{model}: {ex}"
                break
            data = response.json()
            try:
                text = data["candidates"][0]["content"]["parts"][0]["text"]
            except (KeyError, IndexError) as ex:
                raise RuntimeError(f"Unexpected Gemini response: {data}") from ex
            try:
                script = json.loads(strip_fences(text))
            except json.JSONDecodeError as ex:
                raise RuntimeError(f"Gemini returned invalid JSON: {ex}") from ex
            return normalise_script(script, stories, research=research, specific=specific)

    raise RuntimeError(f"Gemini request failed for all models: {last_error}")


def build_vertical(script):
    clips = (script.get("short_clips") or [])[:3]
    top = clips[0]["headline"] if clips else script.get("title", "UK NOW Daily News")
    return {
        "title": script["title"],
        "short_title": script.get("short_title") or top,
        "intro": script.get("short_intro") or f"Three stories in under a minute. First: {top}.",
        "hook": script.get("short_hook") or script.get("hook") or top,
        "youtube_title": script.get("youtube_title") or "",
        "thumbnail_text": script.get("thumbnail_text") or thumbnail_text_for(script, clips),
        "stories": clips,
        "outro": script.get("short_outro") or "Follow UK NOW for tomorrow's briefing.",
    }


def narration_segments(script):
    segments = [{"kind": "intro", "index": None, "text": script.get("intro", "")}]
    segments += [
        {"kind": "story", "index": index, "text": story.get("narration", "")}
        for index, story in enumerate(script.get("stories", []))
    ]
    segments.append({"kind": "outro", "index": None, "text": script.get("outro", "")})
    return [segment for segment in segments if segment["text"].strip()]


def narration_text(script):
    parts = [segment["text"] for segment in narration_segments(script)]
    return " ".join(parts).strip() + "\n"


def image_ok(url):
    if not url:
        return ""
    candidates = []
    if "ichef.bbci.co.uk" in url:
        upgraded = re.sub(r"(/standard/)\d+/", r"\g<1>1280/", url)
        if upgraded != url:
            candidates.append(upgraded)
    candidates.append(url)

    for candidate in candidates:
        try:
            response = requests.head(
                candidate, timeout=6, headers={"User-Agent": USER_AGENT}, allow_redirects=True
            )
            if response.status_code in (403, 405):
                response.close()
                response = requests.get(
                    candidate, timeout=6, headers={"User-Agent": USER_AGENT}, stream=True
                )
            content_type = response.headers.get("content-type", "").lower()
            looks_like_image = content_type.startswith("image/") or re.search(
                r"\.(jpe?g|png|webp|gif|avif)(\?|$)", candidate, re.I
            )
            ok = response.status_code == 200 and bool(looks_like_image)
            response.close()
            if ok:
                return candidate
        except Exception as ex:
            print("Image check failed", candidate, ex)
    return ""


def validate_images(script):
    stories = script.get("stories", []) + script.get("short_clips", [])
    if not USE_RSS_IMAGES:
        for story in stories:
            story["image_url"] = ""
        return
    cache = {}
    for story in stories:
        url = story.get("image_url", "")
        if url not in cache:
            cache[url] = image_ok(url)
        story["image_url"] = cache[url]


def main():
    focus = os.environ.get("UKNOW_FOCUS", "")
    research_url = os.environ.get("UKNOW_RESEARCH_URL", "").strip()
    research_query = os.environ.get("UKNOW_RESEARCH_QUERY", "").strip()
    research_title = os.environ.get("UKNOW_RESEARCH_TITLE", "").strip()
    research_summary = os.environ.get("UKNOW_RESEARCH_SUMMARY", "").strip()
    research = bool(research_url or research_query)
    specific = bool(research_url)

    if research:
        stories = collect_research(research_query, research_url, research_title, research_summary)
        print(
            "Research mode:",
            "specific article" if specific else f"query={research_query!r}",
            "stories=", len(stories),
        )
    else:
        stories = collect()

    if not stories:
        if research_query:
            raise RuntimeError(
                f"No stories published today in the UK for {research_query!r}. "
                "Try a broader topic or paste a current article URL."
            )
        raise RuntimeError("No stories collected")
    save_stories(stories)

    try:
        script = gemini_script(stories, focus, research=research, specific=specific)
    except Exception as ex:
        print("Gemini script unavailable; using fallback:", ex)
        script = fallback_script(stories, focus, research=research, specific=specific)
    validate_images(script)
    vertical = build_vertical(script)

    (OUT / "script.json").write_text(json.dumps(script, indent=2, ensure_ascii=False))
    (OUT / "landscape-props.json").write_text(
        json.dumps({"format": "landscape", "script": script}, ensure_ascii=False)
    )
    (OUT / "vertical-props.json").write_text(
        json.dumps({"format": "vertical", "script": vertical}, ensure_ascii=False)
    )
    (OUT / "narration-landscape.txt").write_text(narration_text(script), encoding="utf-8")
    (OUT / "narration-vertical.txt").write_text(narration_text(vertical), encoding="utf-8")
    (OUT / "narration-segments-landscape.json").write_text(
        json.dumps(narration_segments(script), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (OUT / "narration-segments-vertical.json").write_text(
        json.dumps(narration_segments(vertical), indent=2, ensure_ascii=False), encoding="utf-8"
    )

    print(
        json.dumps(
            {
                "mode": "research" if research else "daily",
                "stories": len(stories),
                "title": script["title"],
                "landscape_stories": len(script["stories"]),
                "vertical_stories": len(vertical["stories"]),
                "status": "script_ready",
            }
        )
    )


if __name__ == "__main__":
    main()
