import os
import json
import re
import sys
import time
import hashlib
import pathlib
from datetime import date, datetime, timedelta, timezone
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
VERTICAL_TEMPLATE = "uk-now-vertical-v1"
VERTICAL_OUTRO = "Follow UK NOW for the daily UK briefings."
VERTICAL_RESEARCH_OUTRO = "Follow UK NOW for the daily research briefings."
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
USER_AGENT = "UKNOWNewsroomBot/1.0 (+https://github.com/)"
ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from trends import (  # noqa: E402
    build_trend_brief,
    fetch_trends,
    is_news_trend,
    is_uk_relevant,
    match_stories,
    recommended_hashtags,
)
from twitter_trends import (  # noqa: E402
    fetch_twitter_trends,
    is_x_news_topic,
    is_x_news_trend,
)

GOOGLE_NEWS_RSS = "https://news.google.com/rss/search?q={query}&hl=en-GB&gl=GB&ceid=GB:en"
BING_NEWS_RSS = "https://www.bing.com/news/search?q={query}&format=rss&mkt=en-GB&setlang=en-gb"
FEEDS = [
    ("BBC News", "https://feeds.bbci.co.uk/news/uk/rss.xml"),
    ("Sky News", "https://feeds.skynews.com/feeds/rss/uk.xml"),
    ("BBC Sport", "https://feeds.bbci.co.uk/sport/rss.xml"),
    ("Sky Sports", "https://www.skysports.com/rss/12040"),
    ("GOV.UK", "https://www.gov.uk/search/news-and-communications.atom"),
    ("The Independent", "https://www.independent.co.uk/news/uk/rss"),
    ("ONS", "https://www.ons.gov.uk/releasecalendar?rss&highlight=true&limit=10&page=1&release-type=type-published&sort=date-newest"),
    ("Met Office", "https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/UK"),
]
SPORT_SOURCES = {"BBC Sport", "Sky Sports"}
SPORT_PATTERN = re.compile(
    r"\b(football|premier league|championship|arsenal|aston villa|bournemouth|brentford|"
    r"brighton|chelsea|crystal palace|everton|fulham|liverpool|man city|manchester city|"
    r"man utd|manchester united|newcastle|nottingham forest|tottenham|spurs|west ham|wolves|"
    r"cricket|test match|ashes|rugby|six nations|f1|formula one|boxing|darts|tennis|"
    r"wimbledon|golf|ryder cup|olympic|paralympic|sport|match report|kick-off|hat-trick|"
    r"relegation|title race|sports personality)\b",
    re.I,
)
SPORT_ENTITIES = (
    "arsenal",
    "aston villa",
    "chelsea",
    "liverpool",
    "man city",
    "manchester city",
    "man utd",
    "manchester united",
    "tottenham",
    "england",
    "premier league",
    "champions league",
    "cricket",
    "rugby",
    "f1",
    "boxing",
    "darts",
)
UK_SPORT_ENTITIES = (
    "arsenal",
    "aston villa",
    "bournemouth",
    "brentford",
    "brighton",
    "burnley",
    "chelsea",
    "crystal palace",
    "everton",
    "fulham",
    "ipswich",
    "leeds",
    "leicester",
    "liverpool",
    "man city",
    "manchester city",
    "man utd",
    "manchester united",
    "newcastle",
    "nottingham forest",
    "sheffield",
    "southampton",
    "sunderland",
    "tottenham",
    "west ham",
    "wolves",
    "england",
    "scotland",
    "wales",
    "northern ireland",
    "premier league",
    "championship",
    "fa cup",
    "carabao cup",
    "six nations",
    "ashes",
    "county championship",
    "scottish premiership",
    "welsh rugby",
)
FOREIGN_HOST_SUFFIXES = (
    ".id",
    ".pk",
    ".in",
    ".ng",
    ".ke",
    ".za",
    ".au",
    ".nz",
    ".ca",
    ".us",
    ".ie",
    ".fr",
    ".de",
    ".es",
    ".it",
    ".nl",
    ".tr",
    ".ru",
    ".cn",
    ".jp",
    ".kr",
    ".br",
    ".mx",
    ".ar",
    ".sa",
    ".ae",
    ".qa",
    ".kw",
)
FOREIGN_SOURCE_NAMES = (
    "hollywood reporter",
    "variety",
    "deadline",
    "billboard",
    "rolling stone",
    "page six",
    "tmz",
    "entertainment weekly",
)
FOREIGN_HOSTS = (
    "hollywoodreporter.com",
    "variety.com",
    "deadline.com",
    "billboard.com",
    "rollingstone.com",
    "pagesix.com",
    "tmz.com",
    "ew.com",
)
FOREIGN_PATH_MARKERS = (
    "/world/",
    "/asia/",
    "/africa/",
    "/americas/",
    "/middle-east/",
    "/europe/",
    "/us/",
    "/canada/",
    "/australia/",
)


def is_foreign_story(story):
    source = str(story.get("source") or story.get("source_name") or "").lower()
    if any(name in source for name in FOREIGN_SOURCE_NAMES):
        return True
    parsed = urlparse(str(story.get("url") or story.get("source_url") or ""))
    host = parsed.netloc.lower().removeprefix("www.")
    if any(host == blocked or host.endswith(f".{blocked}") for blocked in FOREIGN_HOSTS):
        return True
    path = parsed.path.lower()
    return any(marker in path for marker in FOREIGN_PATH_MARKERS)


ENGAGEMENT_TERMS = re.compile(
    r"\b(relegation|title|record|fury|warning|warns|survival|crisis|ban|fight|wins|beats|"
    r"hat-trick|crash|row|split|quit|resign|inflation|nhs|storm|strike|shortage|surge|"
    r"collapse|emergency|scandal|probe|investigation|exclusive|first|last|who|why|how)\b",
    re.I,
)
GROWTH_BRIEF_PATH = pathlib.Path("frontend/data/growth-brief.json")
COVERED_STORIES_PATH = pathlib.Path("frontend/data/covered-stories.json")
UK_TZ = ZoneInfo("Europe/London")
GOOGLE_BATCHEXECUTE = "https://news.google.com/_/DotsSplashUi/data/batchexecute"
GOOGLE_NEWS_CTX = [
    ["X", "X", ["X", "X"], None, None, 1, 1, "US:en", None, 1, None, None, None, None, None, 0, 1],
    "X",
    "X",
    1,
    [1, 1, 1],
    1,
    1,
    None,
    0,
    0,
    None,
    0,
]
_RESOLVED_GOOGLE_URLS = {}


def uk_today(now=None):
    now = now or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    return now.astimezone(UK_TZ).date()


def parse_date_value(value):
    text = str(value or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        return None
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def research_date_range(from_value="", to_value=""):
    start = parse_date_value(from_value)
    end = parse_date_value(to_value)
    if str(from_value or "").strip() and not start:
        raise RuntimeError("The start date must use YYYY-MM-DD")
    if str(to_value or "").strip() and not end:
        raise RuntimeError("The end date must use YYYY-MM-DD")
    start = start or uk_today()
    end = end or start
    if end < start:
        raise RuntimeError("The end date must be on or after the start date")
    return start, end


def in_date_range(value, start, end):
    day = value if isinstance(value, date) else parse_date_value(value)
    return bool(day and start <= day <= end)


def published_uk_date(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            value = datetime(*parsed[:6], tzinfo=timezone.utc)
            return value.astimezone(UK_TZ).date()
        except (TypeError, ValueError, OverflowError):
            pass
    raw = (
        entry.get("published")
        or entry.get("updated")
        or entry.get("published_at")
        or ""
    )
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


def published_utc(entry):
    parsed = entry.get("published_parsed") or entry.get("updated_parsed")
    if parsed:
        try:
            return datetime(*parsed[:6], tzinfo=timezone.utc)
        except (TypeError, ValueError, OverflowError):
            pass
    raw = (
        entry.get("published")
        or entry.get("updated")
        or entry.get("published_at")
        or ""
    )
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
    return value.astimezone(timezone.utc)


def is_published_today(entry, today=None):
    return published_uk_date(entry) == (today or uk_today())


def clean(value):
    text = unescape(value or "")
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", text)).strip()


CATEGORY_RULES = [
    ("Sport", SPORT_PATTERN),
    ("Politics", re.compile(r"\b(parliament|government|minister|mp|election|labour|conservative|westminster|policy|bill|commons|lords|downing street)\b", re.I)),
    ("Economy", re.compile(r"\b(inflation|econom|bank of england|interest rate|jobs|employment|housing|cost of living|pound|budget|tax|wages|mortgage)\b", re.I)),
    ("Health", re.compile(r"\b(nhs|health|hospital|doctor|medicine|mental health|ambulance|care)\b", re.I)),
    ("Weather", re.compile(r"\b(weather|storm|rain|snow|flood|met office|temperature|heatwave|wind)\b", re.I)),
    ("Technology", re.compile(r"\b(tech|artificial intelligence|\bai\b|software|cyber|google|apple|microsoft|data|online)\b", re.I)),
    ("Local", re.compile(r"\b(manchester|birmingham|leeds|liverpool|glasgow|cardiff|belfast|london|scotland|wales|northern ireland|city|county|council)\b", re.I)),
]


def category_for(story):
    if story.get("source") in SPORT_SOURCES:
        return "Sport"
    text = f"{story.get('title', '')} {story.get('summary', '')}"
    for name, pattern in CATEGORY_RULES:
        if pattern.search(text):
            return name
    return "UK News"


PAGE_IMAGE_CACHE = {}


def page_image(url):
    if not url:
        return ""
    if url in PAGE_IMAGE_CACHE:
        return PAGE_IMAGE_CACHE[url]
    image = ""
    try:
        response = requests.get(
            url,
            headers={
                "User-Agent": (
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) "
                    "Chrome/124.0 Safari/537.36"
                )
            },
            timeout=12,
        )
        if response.status_code == 200:
            html = response.text
            for pattern in (
                r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)',
                r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']',
                r'<meta[^>]+name=["\']twitter:image["\'][^>]+content=["\']([^"\']+)',
            ):
                match = re.search(pattern, html, re.I)
                if match:
                    image = urljoin(url, unescape(match.group(1)))
                    break
    except Exception:
        image = ""
    PAGE_IMAGE_CACHE[url] = image
    return image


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


def collect_trend_stories(trends, limit=8):
    """Add today's articles attached to UK-relevant Google Trends searches."""
    rows = []
    seen = set()
    for trend in trends:
        if not is_uk_relevant(trend) or not is_news_trend(trend):
            continue
        for item in (trend.get("news") or [])[:2]:
            url = str(item.get("url") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            if is_foreign_story({"source": item.get("source"), "url": url}):
                continue
            try:
                row = collect_article(
                    url,
                    title=str(item.get("title") or ""),
                    supplied_summary=str(item.get("snippet") or ""),
                )
            except Exception as ex:
                print("Trend article skipped:", type(ex).__name__)
                continue
            if not is_published_today(row):
                continue
            row["source"] = str(item.get("source") or row.get("source") or "Google Trends")
            row["trend_term"] = str(trend.get("term") or "")
            row["trend_traffic"] = str(trend.get("traffic") or "")
            row["trend_score"] = 6
            row["category"] = category_for(row)
            rows.append(row)
            if len(rows) >= limit:
                return rows
    return rows


def collect_x_trend_stories(x_trends, limit=4, max_terms=8):
    """Find today's UK news for X topics that have real news coverage."""
    rows = []
    seen = set()
    today = uk_today()
    queried = 0
    for trend in x_trends or []:
        term = str(trend.get("term") or "").strip()
        if not term or not is_x_news_topic(term):
            continue
        if queried >= max_terms:
            break
        queried += 1
        try:
            results = collect_query(term, today.isoformat(), today.isoformat())
        except Exception as ex:
            print("X trend news search skipped:", type(ex).__name__)
            continue
        for candidate in results[:3]:
            url = str(candidate.get("url") or "").strip()
            if not url or url in seen or is_foreign_story(candidate):
                continue
            evidence = {
                "term": term,
                "news": [
                    {
                        "title": candidate.get("title") or "",
                        "source": candidate.get("source") or "",
                    }
                ],
            }
            if not is_uk_relevant(evidence) or not is_news_trend(evidence):
                continue
            if not match_stories(
                [candidate], [{"term": term, "kind": "x_trend", "news": []}]
            ):
                continue
            seen.add(url)
            candidate["trend_terms"] = [term]
            candidate["trend_term"] = term
            candidate["trend_score"] = 10
            candidate["category"] = category_for(candidate)
            rows.append(candidate)
            break
        if len(rows) >= limit:
            break
    return rows


def annotate_trend_matches(stories, trends):
    by_id = {
        match["story_id"]: match
        for match in match_stories(stories, trends)
        if match.get("story_id")
    }
    for story in stories:
        match = by_id.get(str(story.get("id") or ""))
        if not match:
            continue
        story["trend_terms"] = list(match.get("trend_terms") or [])
        story["trend_score"] = max(
            float(story.get("trend_score") or 0), float(match.get("score") or 0)
        )
    return stories


def load_growth_brief():
    try:
        data = json.loads(GROWTH_BRIEF_PATH.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


COVERAGE_STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "after", "over", "into",
    "about", "says", "said", "will", "has", "have", "was", "were", "are", "its",
    "his", "her", "their", "our", "your", "you", "not", "but", "new", "news",
    "uk", "now", "live", "latest", "update", "updates", "today", "amid", "than",
}


def canonical_story_url(value):
    raw = str(value or "").strip()
    if not raw:
        return ""
    try:
        parsed = urlparse(raw)
    except ValueError:
        return raw.lower()
    host = parsed.netloc.lower().removeprefix("www.")
    path = re.sub(r"/+$", "", parsed.path)
    return f"{host}{path}".lower()


def story_title_tokens(value):
    return {
        word
        for word in re.findall(r"[a-z0-9]+", str(value or "").lower())
        if len(word) > 2 and word not in COVERAGE_STOPWORDS
    }


def load_covered_stories(path=None):
    path = path or COVERED_STORIES_PATH
    try:
        rows = json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return []
    if not isinstance(rows, list):
        return []
    covered = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        url = canonical_story_url(row.get("url") or row.get("source_url"))
        headline = clean(row.get("headline") or row.get("title"))
        if url or headline:
            covered.append({"url": url, "headline": headline})
    return covered


def coverage_index(covered):
    urls = {
        canonical_story_url(row.get("url") or row.get("source_url"))
        for row in covered
        if row.get("url") or row.get("source_url")
    }
    titles = [story_title_tokens(row.get("headline") or row.get("title")) for row in covered]
    return urls, [tokens for tokens in titles if tokens]


def story_is_covered(story, covered_index):
    urls, covered_titles = covered_index
    url = canonical_story_url(story.get("url") or story.get("source_url"))
    if url and url in urls:
        return True
    tokens = story_title_tokens(story.get("title") or story.get("headline"))
    if len(tokens) < 3:
        return False
    for previous in covered_titles:
        overlap = len(tokens & previous)
        if not overlap:
            continue
        if overlap / min(len(tokens), len(previous)) >= 0.8:
            return True
        if overlap / len(tokens | previous) >= 0.65:
            return True
    return False


def same_story(left, right):
    left_url = canonical_story_url(left.get("url") or left.get("source_url"))
    right_url = canonical_story_url(right.get("url") or right.get("source_url"))
    if left_url and left_url == right_url:
        return True
    left_tokens = story_title_tokens(left.get("title") or left.get("headline"))
    right_tokens = story_title_tokens(right.get("title") or right.get("headline"))
    if not left_tokens or not right_tokens:
        return False
    overlap = len(left_tokens & right_tokens)
    return overlap / min(len(left_tokens), len(right_tokens)) >= 0.8


def dedupe_stories(stories):
    unique = []
    for story in stories:
        if any(same_story(story, existing) for existing in unique):
            continue
        unique.append(story)
    return unique


def filter_covered_stories(stories, covered):
    index = coverage_index(covered)
    fresh = []
    skipped = []
    for story in stories:
        if story_is_covered(story, index):
            skipped.append(story.get("title") or story.get("headline") or "")
        else:
            fresh.append(story)
    return fresh, skipped


def story_engagement_score(story, trend_terms=(), growth_brief=None, now=None):
    text = f"{story.get('title', '')} {story.get('summary', '')}".lower()
    category = story.get("category") or category_for(story)
    score = 0.0
    if category == "Sport":
        if any(entity in text for entity in UK_SPORT_ENTITIES):
            score += 2
        else:
            score -= 8
    else:
        score += 3
    source_url = str(story.get("url") or story.get("source_url") or "").lower()
    host = urlparse(source_url).netloc
    if any(host.endswith(suffix) for suffix in FOREIGN_HOST_SUFFIXES):
        score -= 6
    if ENGAGEMENT_TERMS.search(text):
        score += 2
    lowered_trends = [str(term).lower() for term in trend_terms if str(term).strip()]
    score += 5 * sum(1 for term in lowered_trends if term in text)
    score += min(6.0, float(story.get("trend_score") or 0))
    published = published_utc(story)
    if published:
        reference = now or datetime.now(timezone.utc)
        age_hours = max(0.0, (reference - published).total_seconds() / 3600)
        score += max(0.0, 8.0 - age_hours / 3.0)
    if story.get("source") in {"BBC News", "BBC Sport", "Sky News", "Sky Sports"}:
        score += 1
    brief = growth_brief or {}
    priority_topics = [
        str(item).lower() for item in brief.get("editorial_brief", {}).get("priority_topics", [])
    ]
    if category.lower() in priority_topics:
        score += 4
    return round(score, 2)


def rank_stories(stories, trend_terms=(), growth_brief=None):
    now = datetime.now(timezone.utc)
    indexed = list(enumerate(stories))
    indexed.sort(
        key=lambda item: (
            -story_engagement_score(
                item[1], trend_terms=trend_terms, growth_brief=growth_brief, now=now
            ),
            item[0],
        )
    )
    ranked = []
    for _, story in indexed:
        story["engagement_score"] = story_engagement_score(
            story, trend_terms=trend_terms, growth_brief=growth_brief, now=now
        )
        ranked.append(story)
    return ranked


def sport_key(story):
    text = str(story.get("title") or story.get("headline") or "").lower()
    for entity in SPORT_ENTITIES:
        if entity in text:
            return entity
    return "sport"


def editorial_mix(stories, limit=12):
    """Keep a UK-news-first mix with sport as one category, not the default lead."""
    selected = []
    selected_ids = set()
    sport_keys = set()
    max_sports = min(2, max(1, limit // 4))
    sport_count = 0
    for story in stories:
        if len(selected) >= limit:
            break
        if (story.get("category") or category_for(story)) == "Sport":
            if sport_count >= max_sports:
                continue
            key = sport_key(story)
            if key in sport_keys:
                continue
            sport_keys.add(key)
            sport_count += 1
        selected.append(story)
        selected_ids.add(id(story))
    for story in stories:
        if len(selected) >= limit:
            break
        if id(story) not in selected_ids:
            selected.append(story)
            selected_ids.add(id(story))
    if selected and (selected[0].get("category") or category_for(selected[0])) == "Sport":
        non_sport = [
            story
            for story in selected[1:]
            if (story.get("category") or category_for(story)) != "Sport"
        ]
        if non_sport:
            sport_score = float(selected[0].get("engagement_score") or 0)
            news_score = float(non_sport[0].get("engagement_score") or 0)
            if news_score >= sport_score or sport_score < news_score * 1.5:
                selected.insert(0, selected.pop(selected.index(non_sport[0])))
    return selected


def direct_article_link(link):
    if "bing.com/news/apiclick.aspx" in link:
        target = parse_qs(urlparse(link).query).get("url", [""])[0]
        return target or link
    return link


def resolve_google_news_url(url):
    """Resolve a Google News RSS link to the publisher URL when Google provides one."""
    if "news.google.com" not in urlparse(url).netloc:
        return url
    if url in _RESOLVED_GOOGLE_URLS:
        return _RESOLVED_GOOGLE_URLS[url]
    article_id = urlparse(url).path.rstrip("/").split("/")[-1]
    if not article_id:
        return url
    try:
        page = requests.get(
            f"https://news.google.com/rss/articles/{article_id}?hl=en-GB&gl=GB&ceid=GB:en",
            timeout=15,
            headers={"User-Agent": USER_AGENT},
        )
        page.raise_for_status()
        signature = re.search(r'data-n-a-sg="([^"]+)"', page.text)
        timestamp = re.search(r'data-n-a-ts="([^"]+)"', page.text)
        if not signature or not timestamp:
            return url
        inner = [
            "garturlreq",
            GOOGLE_NEWS_CTX,
            article_id,
            int(timestamp.group(1)),
            signature.group(1),
        ]
        payload = [[["Fbv4je", json.dumps(inner, separators=(",", ":")), None, "0"]]]
        response = requests.post(
            GOOGLE_BATCHEXECUTE,
            data={"f.req": json.dumps(payload, separators=(",", ":"))},
            headers={
                "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
                "User-Agent": USER_AGENT,
            },
            timeout=15,
        )
        response.raise_for_status()
        match = re.search(r'garturlres\\?"\s*,\s*\\?"([^"\\]+)', response.text)
        resolved = match.group(1).replace("\\/", "/") if match else url
        if urlparse(resolved).scheme in {"http", "https"}:
            _RESOLVED_GOOGLE_URLS[url] = resolved
            return resolved
    except Exception as ex:
        print("Google News link resolution failed:", type(ex).__name__)
    return url


def published_from_page(page):
    for name in (
        "article:published_time",
        "og:published_time",
        "datePublished",
        "dateCreated",
        "publish-date",
        "pubdate",
        "date",
        "uploadDate",
        "article:modified_time",
        "og:updated_time",
    ):
        value = meta_value(page, (name,))
        if value:
            return value
    for script in re.findall(
        r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>([\s\S]*?)</script>',
        page,
        re.I,
    ):
        for name in ("datePublished", "dateCreated", "uploadDate", "dateModified"):
            match = re.search(rf'"{name}"\s*:\s*"([^"]+)"', script, re.I)
            if match:
                return clean(match.group(1))
    time_match = re.search(r'<time[^>]+datetime=["\']([^"\']+)', page, re.I)
    return clean(time_match.group(1)) if time_match else ""


def collect_query(query, from_date="", to_date=""):
    query = (query or "").strip()
    if not query:
        return []
    start, end = research_date_range(from_date, to_date)
    seen = set()
    for template in (BING_NEWS_RSS, GOOGLE_NEWS_RSS):
        dated_query = query
        if template == GOOGLE_NEWS_RSS and (start, end) != (uk_today(), uk_today()):
            dated_query = f"{query} after:{start.isoformat()} before:{(end + timedelta(days=1)).isoformat()}"
        feed_url = template.format(query=quote_plus(dated_query))
        if template == BING_NEWS_RSS:
            feed_url += '&qft=sortbydate%3d"1"'
        skipped = 0
        candidates = []
        try:
            response = requests.get(feed_url, timeout=25, headers={"User-Agent": USER_AGENT})
            response.raise_for_status()
            feed = feedparser.parse(response.content)
            for entry in feed.entries[:40]:
                link = direct_article_link(entry.get("link", ""))
                title = clean(entry.get("title", ""))
                if not title or not link or link in seen:
                    continue
                if not in_date_range(published_uk_date(entry), start, end):
                    skipped += 1
                    continue
                seen.add(link)
                candidates.append((link, title, entry))
        except Exception as ex:
            print("Research feed error", ex)
            continue
        verified = []
        for link, title, entry in candidates[:16]:
            try:
                row = collect_article(
                    link,
                    title=title,
                    supplied_summary=clean(entry.get("summary", ""))[:700],
                )
            except Exception as ex:
                print("Research article verification failed:", type(ex).__name__)
                continue
            published_day = parse_date_value(row.get("published_date"))
            if not in_date_range(published_day, start, end):
                continue
            row["published_date"] = published_day.isoformat()
            row["date_verified"] = True
            row["category"] = category_for(row)
            verified.append(row)
            if len(verified) >= 12:
                break
        print(
            f"Research feed {urlparse(feed_url).netloc}: verified {len(verified)} "
            f"for {start.isoformat()}..{end.isoformat()}, skipped {skipped} by RSS date"
        )
        if verified:
            return verified
    return []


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
    final_url = resolve_google_news_url(url)
    if "news.google.com" in urlparse(final_url).netloc:
        raise RuntimeError("Could not resolve that Google News link to the publisher")
    try:
        response = requests.get(
            final_url,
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
    published = published_from_page(page)
    published_date = published_uk_date({"published_at": published}) if published else None
    row = {
        "id": hashlib.sha256(final_url.encode()).hexdigest()[:24],
        "title": headline,
        "source": source,
        "url": final_url,
        "summary": summary,
        "published_at": published,
        "published_date": published_date.isoformat() if published_date else "",
        "date_verified": bool(published_date),
        "image": "",
    }
    row["category"] = category_for(row)
    return row


def collect_selected_research(selected, from_date="", to_date=""):
    start, end = research_date_range(from_date, to_date)
    stories = []
    seen = set()
    for item in (selected or [])[:12]:
        if not isinstance(item, dict):
            continue
        url = str(item.get("url") or "").strip()
        if not url or url in seen:
            continue
        seen.add(url)
        try:
            row = collect_article(
                url,
                title=str(item.get("title") or "").strip(),
                supplied_summary=str(item.get("summary") or "").strip(),
            )
        except Exception as ex:
            print("Selected research fetch failed:", type(ex).__name__)
            continue
        published_day = parse_date_value(row.get("published_date"))
        if not in_date_range(published_day, start, end):
            print("Selected research dropped outside date range:", row.get("title", "")[:80])
            continue
        row["published_date"] = published_day.isoformat()
        row["date_verified"] = True
        row["category"] = category_for(row)
        stories.append(row)
    return stories


def collect_research(query="", url="", title="", summary="", from_date="", to_date=""):
    if url:
        row = collect_article(url, title, summary)
        if from_date or to_date:
            start, end = research_date_range(from_date, to_date)
            published_day = parse_date_value(row.get("published_date"))
            if not in_date_range(published_day, start, end):
                raise RuntimeError(
                    f"The article is not dated between {start.isoformat()} and "
                    f"{end.isoformat()} in the UK"
                )
        row["category"] = category_for(row)
        return [row]
    return collect_query(query, from_date=from_date, to_date=to_date)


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


HOOK_INTERJECTIONS = {
    "awkward", "ouch", "yikes", "wow", "really", "seriously", "honestly",
    "yep", "nope", "right", "well", "okay", "fine", "tough", "brutal",
    "embarrassing", "bizarre", "wild", "mad", "blimey", "crikey", "yikes",
}


def strip_hook_interjections(value):
    sentences = [part.strip() for part in re.split(r"(?<=[.!?])\s+", str(value or "").strip()) if part.strip()]
    while sentences and re.sub(r"[^a-z]", "", sentences[-1].lower()) in HOOK_INTERJECTIONS:
        sentences.pop()
    return " ".join(sentences)


def hook_for(story):
    headline = (story.get("headline") or story.get("title") or "UK NOW Daily News").strip()
    return headline.rstrip(".!?") + "."


def compact_short_row(story):
    summary = story.get("summary") or story.get("narration", "")
    headline = story.get("headline") or story.get("title") or ""
    source_name = story.get("source_name") or story.get("source") or ""
    return {
        **story,
        "headline": headline,
        "source_name": source_name,
        "source_url": story.get("source_url") or story.get("url") or "",
        "narration": fallback_narration(
            {
                "headline": headline,
                "summary": summary,
                "source_name": source_name,
            },
            short=True,
        ),
        "points": (story.get("points") or [])[:1],
        "why_it_matters": story.get("why_it_matters", ""),
        "engagement_score": float(story.get("engagement_score") or 0),
    }


def subscriber_outro(text, research=False):
    outro = as_text(text)
    if "subscribe" in outro.lower():
        return outro
    cta = (
        "Subscribe to UK NOW for the daily research briefing."
        if research
        else "Subscribe to UK NOW for the daily UK briefing."
    )
    return f"{outro.rstrip()} {cta}".strip() if outro else cta


def normalise_script(script, stories, research=False, specific=False):
    if not isinstance(script, dict):
        raise RuntimeError("Gemini did not return a JSON object")

    by_url_story = {
        canonical_story_url(s.get("url")): s for s in stories if s.get("url")
    }

    dropped_headlines = []

    def supplied_story(url, headline):
        if url:
            matched = by_url_story.get(canonical_story_url(url))
            if matched:
                return matched
        candidate = {
            "headline": headline,
            "source_url": url,
        }
        return next((story for story in stories if same_story(candidate, story)), None)

    def normalise_story(raw):
        if not isinstance(raw, dict):
            return None
        headline = as_text(raw.get("headline") or raw.get("title"))
        narration = as_text(raw.get("narration"))
        if not headline or not narration:
            return None
        url = as_text(raw.get("source_url"))
        supplied = supplied_story(url, headline)
        if not supplied:
            dropped_headlines.append(headline)
            return None
        url = supplied.get("url") or url
        name = as_text(supplied.get("source")) or ""
        summary = as_text(raw.get("summary")) or as_text(supplied.get("summary"))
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
            "category": supplied.get("category")
            or as_text(raw.get("category"))
            or category_for({"title": headline, "summary": summary}),
            "points": points,
            "why_it_matters": as_text(raw.get("why_it_matters") or raw.get("why")),
            "image_url": ""
            if not USE_RSS_IMAGES
            else (
                as_text(raw.get("image_url"))
                or supplied.get("image")
                or page_image(url)
            ),
            "engagement_score": float(supplied.get("engagement_score") or 0),
        }

    story_rows = [s for s in (normalise_story(x) for x in script.get("stories", []) or []) if s]
    if not story_rows:
        raise RuntimeError("Gemini returned no usable stories")

    clip_rows = [s for s in (normalise_story(x) for x in script.get("short_clips", []) or []) if s]
    if clip_rows:
        clip_rows = [
            {**row, "narration": first_sentences(row["narration"], 40, ellipsis=".")}
            for row in clip_rows
        ]
    else:
        clip_rows = [compact_short_row(row) for row in story_rows[:3]]

    if not research and not specific:
        story_rows.sort(
            key=lambda row: float(row.get("engagement_score") or 0), reverse=True
        )
        target = min(8, len(stories))
        existing_urls = {
            canonical_story_url(row.get("source_url")) for row in story_rows
        }
        existing_titles = {
            str(row.get("headline") or "").strip().lower() for row in story_rows
        }
        for candidate in stories:
            if len(story_rows) >= target:
                break
            candidate_url = canonical_story_url(candidate.get("url"))
            candidate_title = str(candidate.get("title") or "").strip().lower()
            if candidate_url in existing_urls or candidate_title in existing_titles:
                continue
            existing_urls.add(candidate_url)
            existing_titles.add(candidate_title)
            story_rows.append(
                {
                    "headline": candidate.get("title") or "",
                    "narration": fallback_narration(candidate),
                    "source_name": candidate.get("source") or "",
                    "source_url": candidate.get("url") or "",
                    "caveat": "Headline-based draft; verify the original source before publication.",
                    "summary": candidate.get("summary") or "",
                    "category": candidate.get("category") or category_for(candidate),
                    "points": [],
                    "why_it_matters": "",
                    "image_url": candidate.get("image") or "",
                    "engagement_score": float(candidate.get("engagement_score") or 0),
                }
            )
        story_rows.sort(
            key=lambda row: float(row.get("engagement_score") or 0), reverse=True
        )

    if not specific:
        ranked_candidates = sorted(
            stories, key=lambda item: float(item.get("engagement_score") or 0), reverse=True
        )
        selected_clips = []
        sport_clips = 0
        for candidate in ranked_candidates:
            if len(selected_clips) >= 3:
                break
            candidate_category = candidate.get("category") or category_for(candidate)
            if candidate_category == "Sport":
                if sport_clips >= 1:
                    continue
            match = next(
                (row for row in clip_rows if same_story(candidate, row)), None
            ) or next(
                (compact_short_row(row) for row in story_rows if same_story(candidate, row)),
                None,
            )
            if not match:
                match = compact_short_row(
                    {
                        **candidate,
                        "headline": candidate.get("title") or candidate.get("headline"),
                        "source_url": candidate.get("url") or "",
                    }
                )
            if any(same_story(match, existing) for existing in selected_clips):
                continue
            selected_clips.append(match)
            if candidate_category == "Sport":
                sport_clips += 1
        for row in clip_rows:
            if len(selected_clips) >= 3:
                break
            if (row.get("category") or category_for(row)) == "Sport" and sport_clips >= 1:
                continue
            if not any(same_story(row, existing) for existing in selected_clips):
                selected_clips.append(row)
                if (row.get("category") or category_for(row)) == "Sport":
                    sport_clips += 1
        clip_rows = selected_clips[:3]

    if not specific:
        clip_rows = _promote_title_story(
            clip_rows, story_rows, as_text(script.get("short_title"))
        )

    first = story_rows[0] if story_rows else {"headline": "UK NOW Daily News"}
    short_first = clip_rows[0] if clip_rows else first

    def mentions_dropped(value):
        words = _copy_words(value)
        return bool(words) and any(
            len(words & _copy_words(dropped)) >= 2
            for dropped in dropped_headlines
        )

    def matches_rows(value, rows, minimum=1):
        words = _copy_words(value)
        if not words:
            return False
        return any(
            len(
                words
                & _copy_words(
                    f"{row.get('headline') or row.get('title') or ''} "
                    f"{row.get('summary') or ''}"
                )
            )
            >= minimum
            for row in rows
        )

    raw_hook = as_text(script.get("hook"))
    hook = hook_for(first)
    hook_replaced = (
        not raw_hook
        or mentions_dropped(raw_hook)
        or not matches_rows(raw_hook, [first])
    )
    if raw_hook and not hook_replaced:
        hook = raw_hook

    raw_intro = as_text(script.get("intro"))
    if not raw_intro or mentions_dropped(raw_intro) or hook_replaced:
        intro = "A focused research briefing." if research else "The latest UK headlines."
    else:
        intro = raw_intro
    if hook and hook.lower() not in intro.lower():
        intro = f"{hook} {intro}"

    raw_short_hook = as_text(script.get("short_hook"))
    short_hook = raw_short_hook or ""
    short_hook_replaced = bool(
        raw_short_hook
        and (mentions_dropped(raw_short_hook) or not matches_rows(raw_short_hook, [short_first]))
    )
    if short_hook_replaced:
        short_hook = hook_for(short_first)

    raw_short_intro = as_text(script.get("short_intro"))
    if not raw_short_intro or mentions_dropped(raw_short_intro) or short_hook_replaced:
        short_intro = short_intro_line(
            short_first, len(clip_rows), research=research, specific=specific
        )
    else:
        short_intro = raw_short_intro
    if short_hook and short_hook.lower() not in short_intro.lower():
        short_intro = f"{short_hook} {short_intro}"

    raw_short_title = as_text(script.get("short_title"))
    short_title = raw_short_title or short_first["headline"]
    if mentions_dropped(raw_short_title):
        short_title = short_first["headline"]
    elif raw_short_title and not re.search(
        r"\b(stories|story|headlines|briefing|news)\b", raw_short_title, re.I
    ):
        if not any(
            len(_copy_words(raw_short_title) & _copy_words(row.get("headline")))
            >= 2
            for row in clip_rows
        ):
            short_title = short_first["headline"]

    raw_short_youtube_title = as_text(script.get("short_youtube_title"))
    short_youtube_title = (
        ""
        if mentions_dropped(raw_short_youtube_title)
        else raw_short_youtube_title[:90]
    )
    raw_short_thumb = as_text(script.get("short_thumbnail_text"))
    short_thumbnail_text = (
        thumbnail_text_for({"thumbnail_text": ""}, clip_rows)
        if mentions_dropped(raw_short_thumb)
        else raw_short_thumb or thumbnail_text_for({"thumbnail_text": short_title}, clip_rows)
    )
    comment_question = as_text(script.get("comment_question")) or (
        "Which story matters most to you? Tell us below."
    )
    return {
        "title": as_text(script.get("title"))
        or (f"Research briefing: {first['headline']}" if research else "UK NOW Daily News"),
        "intro": intro,
        "hook": hook,
        "youtube_title": ""
        if mentions_dropped(script.get("youtube_title"))
        else as_text(script.get("youtube_title"))[:90],
        "thumbnail_text": thumbnail_text_for({"thumbnail_text": ""}, story_rows)
        if mentions_dropped(script.get("thumbnail_text"))
        else thumbnail_text_for(script, story_rows),
        "thumbnail_badge": as_text(script.get("thumbnail_badge"))
        or (first.get("category") or "UK NOW")[:18],
        "stories": story_rows,
        "outro": subscriber_outro(
            script.get("outro")
            or (
                "That is your research briefing. Check the original sources before sharing."
                if research
                else "That is your UK NOW briefing."
            ),
            research=research,
        ),
        "short_title": short_title,
        "short_youtube_title": short_youtube_title,
        "short_thumbnail_text": short_thumbnail_text[:32],
        "short_intro": short_intro,
        "short_hook": short_hook or hook,
        "short_outro": as_text(script.get("short_outro"))
        or (
            "Follow UK NOW for more research briefings."
            if research
            else "Follow UK NOW for the daily UK briefings."
        ),
        "comment_question": comment_question[:160],
        "trend_terms": [
            as_text(term)[:40] for term in (script.get("trend_terms") or []) if as_text(term)
        ][:10],
        "short_clips": clip_rows[:1] if specific else clip_rows[:3],
    }


def fallback_script(stories, focus="", research=False, specific=False):
    limit = 1 if specific else 3 if research else 10
    selected = (
        stories[:limit]
        if research or specific
        else editorial_mix(stories, limit)
    )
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
    top_category = (selected[0].get("category") if selected else "") or "UK NOW"
    return {
        "title": f"Research briefing: {top}" if research else "UK NOW Daily News",
        "intro": f"{hook} {intro}",
        "hook": hook,
        "youtube_title": "",
        "thumbnail_text": thumbnail_text_for({"thumbnail_text": top}),
        "thumbnail_badge": top_category[:18],
        "stories": [story_row(s) for s in selected],
        "outro": (
            "That is your research briefing. Check the original sources before sharing. "
            "Subscribe to UK NOW for the daily research briefing."
            if research
            else "That is your UK NOW briefing. Check the original sources before sharing. "
            "Subscribe to UK NOW for the daily UK briefing."
        ),
        "short_title": top,
        "short_youtube_title": "",
        "short_thumbnail_text": thumbnail_text_for({"thumbnail_text": top}),
        "short_intro": f"{short_hook} {short_intro}",
        "short_hook": short_hook,
        "short_outro": (
            "Follow UK NOW for more research briefings."
            if research
            else "Follow UK NOW for the daily UK briefings."
        ),
        "comment_question": "Which story matters most to you? Tell us below.",
        "trend_terms": [],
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


def gemini_script(
    stories, focus="", research=False, specific=False, trend_terms=None, growth_brief=None
):
    if not GEMINI:
        return fallback_script(stories, focus, research=research, specific=specific)
    if specific:
        selected = stories[:1]
    elif research:
        selected = stories[:3]
    else:
        selected = editorial_mix(stories, 12)
    trend_terms = [str(term).strip() for term in (trend_terms or []) if str(term).strip()]
    growth_brief = growth_brief or {}
    brief = growth_brief.get("editorial_brief") or {}
    feedback = load_feedback()
    feedback_block = ""
    if feedback:
        feedback_block = (
            "\nRecent editorial rejection feedback. Do not repeat these mistakes:\n"
            + "\n".join(f"- {reason}" for reason in feedback)
            + "\n"
        )
    trend_block = (
        "\nCurrent UK search demand (Google Trends + X Trends UK, use only where it genuinely fits a story):\n"
        + "\n".join(f"- {term}" for term in trend_terms)
        + "\n"
        if trend_terms
        else ""
    )
    growth_block = ""
    if brief:
        priorities = ", ".join(str(item) for item in brief.get("priority_topics", []) if item)
        search_terms = [
            str(term).strip()
            for term in (brief.get("search_terms") or [])
            if str(term).strip()
        ]
        lessons = [
            str(item).strip()
            for item in (brief.get("performance_lessons") or [])
            if str(item).strip()
        ]
        trend_queries = [
            str(term).strip()
            for term in (brief.get("trend_queries") or [])
            if str(term).strip()
        ]
        trend_news = [
            row
            for row in (brief.get("trend_news") or [])
            if isinstance(row, dict) and row.get("title")
        ]
        trend_line = ""
        if trend_queries or trend_news:
            trend_line = "\nCurrent GB search demand from Google Trends:\n"
            if trend_queries:
                trend_line += "- Queries: " + ", ".join(trend_queries[:10]) + ".\n"
            for row in trend_news[:6]:
                trend_line += (
                    f"- {row.get('term', '')}: {row.get('title', '')}"
                    f" ({row.get('source', '')}).\n"
                )
            trend_line += (
                "- Use a trend term only when it accurately describes the story. "
                "Put the best matching term naturally in the first 40 characters of "
                "the title. Never keyword-stuff or attach an unrelated trend.\n"
            )
        lesson_block = ""
        if lessons:
            lesson_block = (
                "\nRecent video performance lessons:\n"
                + "\n".join(f"- {lesson}" for lesson in lessons[:4])
                + "\n"
            )
        strategy = brief.get("subscriber_strategy") or {}
        subscriber_growth = growth_brief.get("subscriber_growth") or {}
        best_subscriber_topic = (subscriber_growth.get("best_topic") or {}).get("name", "")
        subscriber_block = (
            "\nSubscriber-growth objective (primary goal):\n"
            "- The channel needs subscribers, not only one-off views. Every video must earn a follow.\n"
            f"- Give one concrete reason to subscribe: {strategy.get('reason') or 'one clear UK briefing every day, with the context that makes the headline make sense.'}\n"
            "- Deliver the reason and one ask after the payoff. Do not repeat the request throughout the video.\n"
            "- When it is genuinely the strongest story, prefer a lead with a clear next step or unresolved consequence; that gives viewers a reason to return tomorrow.\n"
            "- Frame the close as a daily habit: what UK NOW will follow next, not a generic sign-off.\n"
            f"- Landscape outro: 15-25 seconds, include the exact line \"{strategy.get('cta') or 'Subscribe to UK NOW for the daily UK briefing.'}\" and end on the strongest unresolved question.\n"
            f"- Short outro: keep the exact follow line \"{strategy.get('short_cta') or 'Follow UK NOW for the daily UK briefings.'}\" after the comment question.\n"
            + (
                f"- Subscriber conversion is strongest on {best_subscriber_topic}. Use it as the lead only when it is genuinely the strongest UK story; never force the topic.\n"
                if best_subscriber_topic
                else "- There is not enough subscriber-conversion data yet. Keep the UK-news-first mix and test the hook and the single subscription ask.\n"
            )
            + "- Never trade accuracy for a subscribe ask. No fake urgency, no 'smash that button', no multiple competing calls to action.\n"
        )
        growth_block = (
            "\nGrowth-agent brief from recent YouTube performance:\n"
            f"- Priority topics: {priorities or 'UK news, politics, economy, health, local and sport when relevant'}.\n"
            f"- Recent 14-day trend: {brief.get('recent_trend', 'flat')} "
            f"({brief.get('recent_confidence', 'low')} confidence); "
            f"top recent topic: {brief.get('recent_top_topic') or 'not enough data'}.\n"
            "- Treat the top recent topic as performance context, not an instruction "
            "to lead with it. The bulletin must still lead with the strongest UK news story.\n"
            "- If recent confidence is low, do not change the core format; keep "
            "UK-news-first and test one variable at a time.\n"
            f"- Lead angle: {brief.get('lead_angle', '')}\n"
            f"- Hook formula: {brief.get('hook_formula', '')}\n"
            f"- Thumbnail formula: {brief.get('thumbnail_formula', '')}\n"
            f"- Comment prompt style: {brief.get('comment_question', '')}\n"
            f"- Title formula: {brief.get('title_formula', '')}\n"
            f"- Rankable search terms: {', '.join(search_terms) or 'UK news, UK headlines'}.\n"
            "- Put the strongest relevant search term in the first 40 characters of "
            "youtube_title and short_youtube_title. Use it naturally; never keyword-stuff.\n"
            "- Do not sacrifice accuracy for a hook. Never invent stakes, conflict or quotes.\n"
            + trend_line
            + lesson_block
            + subscriber_block
        )
    clip_count = 1 if specific else min(3, len(selected))
    if research:
        format_block = f"""Create an original focused research explainer video from the supplied research notes.
Use exactly {len(selected)} stor{'ies' if len(selected) != 1 else 'y'}. Each story needs 150-210 words of narration explaining what the research says, the method or context, what is still uncertain, and why it matters. Write a 20-30 second intro and a 15-20 second outro. Focus: {focus or 'the supplied research story'}.
The video should feel like a sharp research briefing, not a press release. Attribute every claim to the supplied source and distinguish findings, forecasts, allegations and opinion."""
    else:
        format_block = """Create an original 7-9 minute landscape news bulletin with 8 stories. Each story needs 90-120 words of narration explaining what happened, the context and why it matters. Write a 25-35 second intro and a 15-25 second outro. Lead with the strongest UK news story. Sport is one category, not the default: use a sport lead only when it is genuinely the most consequential or engaging UK story of the day, and include no more than two sport stories unless the editorial focus explicitly asks for sport. Cover a broad UK mix across politics, economy, health, local, technology, weather and sport. Focus: """ + (focus or "UK-news-first with the highest-stakes stories") + "."
    range_from = os.environ.get("UKNOW_RESEARCH_FROM", "").strip()
    range_to = os.environ.get("UKNOW_RESEARCH_TO", "").strip()
    if range_from or range_to:
        format_block += (
            f"\nThe requested publication window is {range_from or range_to} to "
            f"{range_to or range_from}. Every story has been checked against its publisher "
            "date inside that window. Do not describe a story as today's news unless its "
            "verified date is today in the UK."
        )
    prompt = f"""You are the growth editor for UK NOW, a UK news explainer channel competing for attention in a crowded feed.
Use ONLY the supplied RSS titles and summaries as research notes. Do not invent facts, quotes, statistics, dates or context.
Every story and short clip MUST be one of the supplied INPUT stories. Copy its source_url exactly. Never add a story, source or URL that is not in INPUT; an unsupplied story is treated as a factual error.
If a summary is insufficient, say so and avoid making a factual claim beyond the headline.
Write original British English copy. Do not quote or closely paraphrase the supplied summaries, and do not reproduce article text.
{format_block}
Write for a real person scrolling on a phone, not a press release. Use short, clear sentences, mostly 8-18 words, one idea per sentence. Open with stakes, tension or a concrete detail. Avoid a slow welcome, "today", "according to", or a generic channel ident. Attribute naturally once. No exclamation marks, no fake urgency, no invented conflict, no clickbait.
The first two seconds of every Short must stop the scroll with a specific, true hook. Then create an open loop: state the question, tension or consequence, and pay it off later in the Short. Use pattern interrupts every 2-3 seconds: a number, a name, a contrast, a short pause, a visual change. Keep the language speakable and the pacing tight.
For each story include points (2-3 short factual bullets, max 18 words each) and why_it_matters (one punchy sentence, max 30 words).
Also create a 50-60 second vertical Short for YouTube Shorts with this structure: 0-2s scroll-stopping hook, 2-7s stakes/context, 7-48s the payoff with 3 concrete details, 48-55s the consequence or unresolved question, 55-60s a specific comment prompt and follow ask. Do not pad: use the extra time for specific facts, not repeated lines. The Short must work without sound through on-screen text.
short_title: max 55 characters, accurate, specific and curiosity-driven, no clickbait, no emojis. Describe only the first clip; do not join two stories into the title.
hook: one spoken sentence, 6-10 words, for the first 3 seconds of the landscape video. Lead with the most consequential fact or concrete stakes. No greeting.
short_hook: one spoken sentence, 6-14 words, for the first 2 seconds of the Short. Rephrase the first clip in a dry, understated British tone; it must work with no prior context and must not copy the short_title, short_headline or first clip headline word-for-word. Open on a different angle from the headline: the consequence, the rejected bid, the rival, the money or the next step. Do not begin with the same subject and verb as the headline, and share no more than three content words with it. Mention only the first clip: do not introduce a second story or a topic that is not in short_clips. Do not append a one-word reaction or emotion tag such as "Awkward", "Ouch", "Yikes" or "Wow". No fake claim, no insult, no clickbait.
short_youtube_title: max 85 characters. Front-load the strongest UK search keyword, person, place or team and the stakes. Use a curiosity gap only if the video pays it off. No emojis, no all-caps, no "you won't believe". Do not repeat "UK NOW".
youtube_title: max 90 characters for the landscape video. Same rules, but broader.
thumbnail_text: 2-4 words, max 28 characters, concrete and high-contrast for mobile. Put the most clickable word last. No misleading claim, no emojis.
short_thumbnail_text: 2-4 words, max 28 characters, made for the 9:16 Short thumbnail. Use a person, place, team or stakes word.
thumbnail_badge: 1-3 words, max 18 characters, e.g. "TITLE RACE", "RELEGATION", "RECORD", "NHS CRISIS".
short_intro: 10-18 words (4-6 seconds) of context after the hook. Stay on the first clip: add its stake, person or consequence. Do not repeat the short_hook, the short_title or the first clip headline, and do not introduce a second story. The voice should explain or advance the on-screen headline, never read it back verbatim. Do not open with a slow welcome or channel ident.
short_clips: {clip_count} vertical summar{'y' if clip_count == 1 else 'ies'} of 12-15 seconds each (32-38 words). Use the stories with the highest engagement_score in the supplied list, strongest first; do not choose a lower-scoring story when a higher-scoring one fits the Short. Each needs headline, narration, points (1 short factual detail, max 14 words), why_it_matters (max 18 words), source_url, source_name and category. The first clip is the lead: short_title, short_hook and short_intro must be built from it alone. The first clip narration must move the story forward; do not restate the short_hook or read the headline back to the viewer.
short_outro: 7-11 words (3-4 seconds), ask one specific comment question and include the exact follow line "Follow UK NOW for the daily UK briefings." No false urgency. If possible, loop back to the opening hook.
outro: 15-25 seconds for the landscape bulletin. Give one concrete reason to subscribe, include the exact line "Subscribe to UK NOW for the daily UK briefing.", and end on the strongest unresolved question or consequence. Do not use a generic sign-off or repeat the subscribe ask.
comment_question: one specific question, max 90 characters, that is easy to answer and invites a real opinion or prediction. Lead with the consequence or priority angle for UK news; when sport is the story, a team/player/result angle is fine. It must be answerable from the selected stories; never introduce a topic, policy, number or event that is not in them. Do not ask "What do you think?".
{trend_block}{growth_block}
Editorial standards:
- Attribute every factual claim to its source.
- Distinguish confirmed facts, allegations, forecasts and developing reports.
- Never invent quotes, reactions, eyewitnesses or statistics.
- Do not describe an accused person as guilty before conviction.
- Do not imply UK NOW has footage or images from the source.
- Avoid sensational or misleading headlines.
{feedback_block}
Return ONLY valid JSON with keys title, intro, hook, youtube_title, thumbnail_text, thumbnail_badge, comment_question, stories (array of objects with headline, narration, source_name, source_url, caveat, category, points, why_it_matters), outro, short_title, short_youtube_title, short_thumbnail_text, short_hook, short_intro, short_outro, short_clips (array of {clip_count} objects with headline, narration, source_name, source_url, category, points, why_it_matters).
Each story must include its source URL and one of these categories: Sport, Politics, Economy, Local, Health, Weather, Technology, UK News.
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


def vertical_card_row(clip):
    row = dict(clip)
    headline = as_text(row.get("headline")) or "UK NOW Daily News"
    narration = as_text(row.get("narration")) or fallback_narration(
        {
            "headline": headline,
            "summary": as_text(row.get("summary")),
            "source_name": as_text(row.get("source_name")),
        },
        short=True,
    )
    raw_points = row.get("points")
    if isinstance(raw_points, str):
        raw_points = [raw_points]
    detail = next(
        (as_text(item) for item in (raw_points or []) if as_text(item)), ""
    )
    if not detail:
        detail = first_sentences(
            row.get("summary") or narration or headline, 14, ellipsis="."
        )
    category = as_text(row.get("category")) or category_for(row)
    why = as_text(row.get("why_it_matters"))
    if not why:
        why = (
            f"This is one of the UK {category.lower()} stories shaping the day."
            if category and category != "UK News"
            else "This is one of the UK stories shaping the day."
        )
    row.update(
        {
            "headline": headline,
            "narration": narration,
            "source_name": as_text(row.get("source_name")) or "Source",
            "source_url": as_text(row.get("source_url")),
            "category": category,
            "points": [detail or headline],
            "why_it_matters": first_sentences(why, 18, ellipsis=".") or why,
        }
    )
    return row


def assert_vertical_contract(vertical):
    if vertical.get("template") != VERTICAL_TEMPLATE:
        raise RuntimeError("Vertical template version mismatch")
    clips = vertical.get("stories") or []
    if not 1 <= len(clips) <= 3:
        raise RuntimeError("Vertical template requires 1-3 stories")
    if not as_text(vertical.get("intro")) or not as_text(vertical.get("outro")):
        raise RuntimeError("Vertical template requires intro and outro")
    if "daily" not in vertical["outro"].lower():
        raise RuntimeError("Vertical template requires the daily briefing CTA")
    for index, clip in enumerate(clips):
        missing = [
            key
            for key in ("headline", "narration", "source_name", "category", "why_it_matters")
            if not as_text(clip.get(key))
        ]
        if missing:
            raise RuntimeError(
                f"Vertical story {index + 1} missing template fields: {missing}"
            )
        if not (clip.get("points") or []):
            raise RuntimeError(f"Vertical story {index + 1} missing detail point")


_COPY_STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "been", "but", "by", "for",
    "from", "has", "have", "in", "is", "it", "its", "of", "on", "or", "that",
    "the", "their", "this", "to", "was", "were", "will", "with", "you", "your",
    "we", "our", "uk", "now", "story", "stories", "below", "know", "let",
}


def _copy_words(value):
    return {
        word
        for word in re.findall(r"[a-z0-9£]+", str(value or "").lower())
        if word not in _COPY_STOPWORDS and len(word) > 1
    }


def _dedupe_repeated_sentences(value):
    sentences = [
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", str(value or "").strip())
        if part.strip()
    ]
    kept = []
    for sentence in sentences:
        words = _copy_words(sentence)
        if kept:
            previous = _copy_words(kept[-1])
            shared = len(words & previous)
            if shared and shared * 4 >= 3 * min(len(words), len(previous)):
                if len(sentence.split()) > len(kept[-1].split()):
                    kept[-1] = sentence
                continue
        kept.append(sentence)
    return " ".join(kept)


def _is_echo(left, right):
    a = _copy_words(left)
    b = _copy_words(right)
    if not a or not b:
        return False
    if a == b:
        return True
    if min(len(a), len(b)) < 3:
        return False
    shared = len(a & b)
    return shared * 5 >= 3 * min(len(a), len(b))


def _clean_short_intro(value, hook, title, headline):
    sentences = [
        part.strip()
        for part in re.split(r"(?<=[.!?])\s+", str(value or "").strip())
        if part.strip()
    ]
    kept = []
    for sentence in sentences:
        sentence = re.sub(r"^first[:\s]+", "", sentence, flags=re.I).strip()
        if not sentence:
            continue
        if re.sub(r"[^a-z]", "", sentence.lower()) in HOOK_INTERJECTIONS:
            continue
        if any(_is_echo(sentence, compare) for compare in (hook, title, headline)):
            continue
        if sentence not in kept:
            kept.append(sentence)
    return _dedupe_repeated_sentences(" ".join(kept))


def _comment_question_fits(question, clips):
    asked = _copy_words(question)
    covered = set()
    for clip in clips:
        covered |= _copy_words(
            " ".join(
                str(clip.get(key) or "")
                for key in ("headline", "summary", "why_it_matters")
            )
            + " "
            + " ".join(str(point) for point in clip.get("points") or [])
        )
    return bool(asked & covered)


def _promote_title_story(clip_rows, story_rows, short_title):
    title_words = _copy_words(short_title)
    if not title_words or not clip_rows:
        return clip_rows
    candidates = clip_rows + story_rows
    scored = [
        (
            len(title_words & _copy_words(f"{row.get('headline', '')} {row.get('summary', '')}")),
            index,
            row,
        )
        for index, row in enumerate(candidates)
    ]
    score, _, best = max(scored, key=lambda item: (item[0], -item[1]))
    if score < 2:
        return clip_rows
    existing = next((row for row in clip_rows if same_story(row, best)), None)
    if existing:
        return [existing] + [row for row in clip_rows if not same_story(row, existing)]
    promoted = compact_short_row(best)
    rest = [row for row in clip_rows if not same_story(row, promoted)]
    if (promoted.get("category") or category_for(promoted)) == "Sport":
        rest = [row for row in rest if (row.get("category") or category_for(row)) != "Sport"]
    return [promoted] + rest[:2]


def build_vertical(script):
    clips = _promote_title_story(
        (script.get("short_clips") or [])[:3],
        script.get("stories") or [],
        as_text(script.get("short_title")),
    )
    top = clips[0]["headline"] if clips else script.get("title", "UK NOW Daily News")
    research = bool(
        re.search(
            r"research", f"{script.get('title', '')} {script.get('short_outro', '')}", re.I
        )
    )
    fallback_outro = VERTICAL_RESEARCH_OUTRO if research else VERTICAL_OUTRO
    outro = as_text(script.get("short_outro")) or fallback_outro
    if "follow uk now" not in outro.lower():
        outro = fallback_outro
    short_title = as_text(script.get("short_title")) or top
    hook = (
        as_text(script.get("short_hook"))
        or as_text(script.get("hook"))
        or short_title
        or top
    )
    hook = strip_hook_interjections(hook)
    if hook and hook[-1] not in ".!?":
        hook = f"{hook}."
    context = _clean_short_intro(
        script.get("short_intro") or f"Three stories in under a minute. First: {top}.",
        hook,
        short_title,
        top,
    )
    intro = " ".join(part for part in (hook, context) if part).strip()
    comment_question = script.get("comment_question") or (
        "Which research topic should we cover next?"
        if research
        else "Which UK story should we cover next?"
    )
    if not _comment_question_fits(comment_question, clips):
        comment_question = (
            "Which research topic should we cover next?"
            if research
            else "Which UK story should we cover next?"
        )
    vertical = {
        "template": VERTICAL_TEMPLATE,
        "title": script["title"],
        "short_title": short_title,
        "short_headline": top,
        "short_hook": hook,
        "short_intro": context,
        "short_outro": outro,
        "intro": intro,
        "intro_context": context,
        "hook": hook,
        "youtube_title": script.get("short_youtube_title")
        or script.get("youtube_title")
        or "",
        "thumbnail_text": script.get("short_thumbnail_text")
        or script.get("thumbnail_text")
        or thumbnail_text_for(script, clips),
        "thumbnail_badge": script.get("thumbnail_badge") or "",
        "comment_question": comment_question,
        "trend_terms": script.get("trend_terms") or [],
        "search_terms": script.get("search_terms") or [],
        "trend_hashtags": script.get("trend_hashtags") or [],
        "stories": [vertical_card_row(clip) for clip in clips],
        "outro": outro,
    }
    assert_vertical_contract(vertical)
    return vertical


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
    research_from = os.environ.get("UKNOW_RESEARCH_FROM", "").strip()
    research_to = os.environ.get("UKNOW_RESEARCH_TO", "").strip()
    selected_research = []
    raw_selected = os.environ.get("UKNOW_RESEARCH_STORIES", "").strip()
    if raw_selected:
        try:
            parsed = json.loads(raw_selected)
        except json.JSONDecodeError as ex:
            raise RuntimeError("The selected research stories were not valid JSON") from ex
        if not isinstance(parsed, list):
            raise RuntimeError("The selected research stories must be a JSON array")
        selected_research = parsed
    research = bool(research_url or research_query or selected_research)
    specific = bool(research_url) and not selected_research

    google_trends = fetch_trends(limit=20)
    x_trends = fetch_twitter_trends(limit=50)
    growth_brief = load_growth_brief()
    cached_trend_brief = growth_brief.get("trend_brief") or {}
    if not google_trends:
        google_trends = list(cached_trend_brief.get("queries") or [])
    trends = [*google_trends, *x_trends]
    trend_brief = build_trend_brief(google_trends, x_trends=x_trends)
    trend_terms = list(
        dict.fromkeys(
            [
                *[
                    str(term).strip()
                    for term in (trend_brief.get("recommended_search_terms") or [])
                    if str(term).strip()
                ],
                *[
                    str(item.get("term") or "").strip()
                    for item in trends
                    if str(item.get("term") or "").strip()
                    and is_uk_relevant(item)
                    and is_news_trend(item)
                ],
            ]
        )
    )[:20]
    print(
        "Growth signals:",
        f"google_trends={len(google_trends)}",
        f"x_trends={len(x_trends)}",
        f"trend_terms={len(trend_terms)}",
        f"brief={'yes' if growth_brief else 'no'}",
    )

    if research:
        if selected_research:
            stories = collect_selected_research(selected_research, research_from, research_to)
            print("Research mode: AI-picked stories", "stories=", len(stories))
        else:
            stories = collect_research(
                research_query,
                research_url,
                research_title,
                research_summary,
                from_date=research_from,
                to_date=research_to,
            )
            print(
                "Research mode:",
                "specific article" if specific else f"query={research_query!r}",
                "stories=", len(stories),
            )
    else:
        stories = collect()
        existing_urls = {str(story.get("url") or "") for story in stories}
        for row in [*collect_trend_stories(trends), *collect_x_trend_stories(x_trends)]:
            if str(row.get("url") or "") in existing_urls:
                continue
            existing_urls.add(str(row.get("url") or ""))
            stories.append(row)
        stories = [story for story in stories if not is_foreign_story(story)]
        covered = load_covered_stories()
        stories, skipped = filter_covered_stories(stories, covered)
        stories = dedupe_stories(stories)
        print(
            "Freshness filter:",
            f"covered={len(covered)}",
            f"skipped={len(skipped)}",
            f"fresh={len(stories)}",
        )
        if skipped:
            print("Already covered:", skipped[:8])
        if len(stories) < 4:
            raise RuntimeError(
                "Not enough fresh UK stories today; refusing to repeat stories already "
                "published on the channel."
            )
        stories = annotate_trend_matches(stories, trends)
        stories = rank_stories(
            stories, trend_terms=trend_terms, growth_brief=growth_brief
        )
        print(
            "UK news ranking:",
            [(story.get("category"), story.get("engagement_score")) for story in stories[:5]],
        )
        print(
            "Trend matches:",
            [
                (story.get("trend_terms"), story.get("trend_term"))
                for story in stories[:5]
            ],
        )

    if not stories:
        if selected_research:
            raise RuntimeError(
                "None of the AI-picked stories could be verified inside the requested "
                "UK publication dates."
            )
        if research_query:
            start, end = research_date_range(research_from, research_to)
            raise RuntimeError(
                f"No stories published in the UK between {start.isoformat()} and "
                f"{end.isoformat()} for {research_query!r}. Try a broader topic, a wider "
                "date range, or paste a current article URL."
            )
        raise RuntimeError("No stories collected")
    save_stories(stories)

    if specific:
        lead_stories = stories[:1]
    elif research:
        lead_stories = stories[:3]
    else:
        lead_stories = editorial_mix(stories, 12)
    lead = lead_stories[0] if lead_stories else {}
    prompt_trend_terms = list(lead.get("trend_terms") or [])
    if lead.get("trend_term"):
        prompt_trend_terms.append(lead["trend_term"])
    prompt_trend_terms = list(dict.fromkeys(prompt_trend_terms))

    try:
        script = gemini_script(
            stories,
            focus,
            research=research,
            specific=specific,
            trend_terms=prompt_trend_terms,
            growth_brief=growth_brief,
        )
    except Exception as ex:
        print("Gemini script unavailable; using fallback:", ex)
        script = fallback_script(stories, focus, research=research, specific=specific)
    selected_trend_terms = []
    for story in stories[:12]:
        selected_trend_terms.extend(story.get("trend_terms") or [])
    matched_trend_terms = list(
        dict.fromkeys(
            str(term).strip()
            for term in selected_trend_terms
            if str(term).strip()
        )
    )
    script["trend_terms"] = matched_trend_terms[:10]
    discovery = growth_brief.get("discovery") or {}
    script["search_terms"] = list(
        dict.fromkeys(
            [
                *matched_trend_terms,
                *[
                    str(term).strip()
                    for term in (
                        discovery.get("static_search_terms")
                        or discovery.get("search_terms")
                        or []
                    )
                    if str(term).strip()
                ],
            ]
        )
    )[:18]
    script["trend_hashtags"] = recommended_hashtags(matched_trend_terms)
    script["trend_queries"] = [
        query.get("term")
        for query in (
            trend_brief.get("news_queries") or trend_brief.get("queries") or []
        )
        if query.get("term")
    ][:12]
    script["promotion"] = growth_brief.get("promotion") or {}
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
