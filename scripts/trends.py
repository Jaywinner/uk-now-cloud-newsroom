"""Google Trends discovery for UK NOW.

Reads the public Google Trends GB RSS feed, which needs no API key, and matches
today's trending searches to news stories. The output is deliberately small so
it can be committed to growth-brief.json and read by the production pipeline.
"""

import re
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import quote

TRENDS_RSS = "https://trends.google.com/trending/rss?geo={geo}"
HT = "{https://trends.google.com/trending/rss}"
USER_AGENT = "Mozilla/5.0 (compatible; UKNOWNewsroomBot/1.0; +https://github.com/)"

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

UK_MARKERS = re.compile(
    r"\b(uk|u\.k\.|britain|british|england|english|scotland|scottish|wales|welsh|"
    r"northern ireland|westminster|house of commons|house of lords|downing street|"
    r"nhs|met office|ofgem|ofcom|ofwat|"
    r"premier league|championship|scottish championship|efl|fa cup|carabao cup|"
    r"arsenal|chelsea|liverpool|manchester|tottenham|newcastle|aston villa|everton|"
    r"queen's park|raith rovers|celtic|rangers|cricket|ashes|six nations|wimbledon|"
    r"strictly come dancing|tv licence|licence fee|cost of living|bank of england|"
    r"royal family|king charles|princess|labour|conservative|reform uk|snp|"
    r"plaid cymru|dup|sinn fein|brexit|immigration|asylum|migrant|"
    r"london|birmingham|leeds|glasgow|cardiff|belfast|edinburgh|manchester|"
    r"liverpool|bristol|sheffield|newcastle|nottingham|leicester|southampton|"
    r"portsmouth|brighton|oxford|cambridge|york|bath|exeter|plymouth|norwich|"
    r"northumberland|yorkshire|lancashire|kent|essex|surrey|devon|cornwall|"
    r"cumbria|norfolk|suffolk|sussex|hampshire|berkshire|buckinghamshire|"
    r"oxfordshire|cambridgeshire|derbyshire|nottinghamshire|staffordshire|"
    r"warwickshire|worcestershire|gloucestershire|somerset|dorset|wiltshire|"
    r"bedfordshire|hertfordshire|leicestershire|lincolnshire|northamptonshire|"
    r"shropshire|cheshire|durham|merseyside|west midlands|highlands|lothian|"
    r"strathclyde|gwent|dyfed|powys|gwynedd|anglesey|conwy|denbighshire|"
    r"flintshire|wrexham|monmouthshire|newport|swansea|derry|armagh|antrim|tyrone|"
    r"fermanagh)\b",
    re.I,
)


NEWS_MARKERS = re.compile(
    r"\b(politics|political|government|parliament|westminster|election|vote|mp|"
    r"minister|prime minister|chancellor|budget|tax|economy|economic|inflation|"
    r"bank of england|interest rates|mortgage|housing|cost of living|energy bills|"
    r"nhs|health|hospital|doctor|ambulance|care|school|teacher|university|"
    r"tv licence|licence fee|broadcaster|media|"
    r"police|crime|court|trial|judge|prison|immigration|asylum|migrant|border|"
    r"weather|storm|flood|snow|heatwave|met office|rail|train|strike|union|"
    r"council|local|road|transport|airport|flight|ferry|"
    r"football|premier league|championship|scottish|rugby|cricket|ashes|"
    r"wimbledon|six nations|f1|formula one|boxing|darts|tennis|golf|olympic|"
    r"match|final|semi-final|transfer|manager|coach|"
    r"war|ukraine|russia|gaza|israel|middle east|trump|europe|eu|nato)\b",
    re.I,
)
ENTERTAINMENT_MARKERS = re.compile(
    r"\b(strictly|celebrity|tv favourite|soap|eastenders|coronation street|"
    r"emmerdale|hollyoaks|love island|masterchef|bake off|gogglebox|"
    r"reality tv|netflix|film review|box office|album|tour|concert|festival|"
    r"grammy|oscar|bafta|singer|actor|actress|movie|music|tv show|series|"
    r"christmas number 1|number one|chart|"
    r"kardashian|page six|tmz|hollywood)\b",
    re.I,
)
NEWS_SOURCES = re.compile(
    r"\b(bbc|sky news|itv|channel 4|gb news|lbc|guardian|telegraph|independent|"
    r"times|financial times|ft|reuters|pa media|press association|mirror|sun|"
    r"express|daily mail|mailonline|metro|evening standard|economist|politico|"
    r"bloomberg)\b",
    re.I,
)
ENTERTAINMENT_SOURCES = re.compile(
    r"\b(closer|digital spy|hello|ok!|heat|grazia|cosmopolitan|elle|vogue|"
    r"page six|tmz|variety|hollywood reporter|deadline|billboard|rolling stone|"
    r"nme)\b",
    re.I,
)


def clean(value):
    return " ".join(str(value or "").split()).strip()


def parse_traffic(value):
    text = clean(value).lower().replace(",", "")
    match = re.match(r"([\d.]+)\s*([kmb]?)", text)
    if not match:
        return 0
    number = float(match.group(1))
    multiplier = {"": 1, "k": 1_000, "m": 1_000_000, "b": 1_000_000_000}[
        match.group(2)
    ]
    return int(number * multiplier)


def parse_trends_rss(xml_bytes, limit=20):
    root = ET.fromstring(xml_bytes)
    trends = []
    for item in root.findall("./channel/item")[:limit]:
        term = clean(item.findtext("title"))
        if not term:
            continue
        news = []
        for node in item.findall(f"{HT}news_item"):
            title = clean(node.findtext(f"{HT}news_item_title"))
            url = clean(node.findtext(f"{HT}news_item_url"))
            source = clean(node.findtext(f"{HT}news_item_source"))
            if title and url:
                news.append(
                    {
                        "title": title,
                        "url": url,
                        "source": source,
                        "snippet": clean(node.findtext(f"{HT}news_item_snippet")),
                    }
                )
        traffic = clean(item.findtext(f"{HT}approx_traffic"))
        trends.append(
            {
                "term": term,
                "traffic": traffic,
                "traffic_value": parse_traffic(traffic),
                "published_at": clean(item.findtext("pubDate")),
                "news": news[:3],
            }
        )
    return trends


def fetch_trends(geo="GB", limit=20):
    """Return current Google Trends searches, or an empty list on failure."""
    url = TRENDS_RSS.format(geo=quote(geo))
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            body = response.read()
        return parse_trends_rss(body, limit=limit)
    except Exception as ex:
        print("Trend lookup unavailable:", type(ex).__name__)
        return []


def tokens(value):
    return {
        word.lower()
        for word in re.findall(r"[A-Za-z][A-Za-z'-]{2,}", str(value or ""))
        if word.lower() not in STOPWORDS
    }


def trend_text(trend):
    parts = [trend.get("term", "")]
    parts += [item.get("title", "") for item in trend.get("news", [])]
    parts += [item.get("source", "") for item in trend.get("news", [])]
    return " ".join(parts)


def primary_trend_text(trend):
    news = (trend.get("news") or [{}])[0]
    return " ".join(
        [
            str(trend.get("term") or ""),
            str(news.get("title") or ""),
            str(news.get("source") or ""),
        ]
    )


def is_uk_relevant(trend):
    text = re.sub(r"\bnew york\b", "", primary_trend_text(trend), flags=re.I)
    return bool(UK_MARKERS.search(text))


def is_news_trend(trend):
    text = primary_trend_text(trend)
    source = str(((trend.get("news") or [{}])[0]).get("source") or "")
    if ENTERTAINMENT_MARKERS.search(text) or ENTERTAINMENT_SOURCES.search(source):
        return False
    return bool(NEWS_MARKERS.search(text) or NEWS_SOURCES.search(source))


def match_stories(stories, trends, limit=12):
    """Match news stories to trend terms and related trend headlines."""
    matches = []
    for story in stories:
        text = " ".join(
            str(story.get(field) or "")
            for field in ("title", "headline", "summary")
        )
        story_tokens = tokens(text)
        matched = []
        for trend in trends:
            term = clean(trend.get("term"))
            is_x_trend = trend.get("kind") == "x_trend"
            if not term or (
                not is_x_trend and (not is_uk_relevant(trend) or not is_news_trend(trend))
            ):
                continue
            score = 0
            if term.lower() in text.lower():
                score += 20
            term_tokens = tokens(term)
            if term_tokens:
                hits = sum(1 for token in term_tokens if token in story_tokens)
                score += 10 if hits == len(term_tokens) else 2 * hits
            news_tokens = set()
            for item in trend.get("news", [])[:3]:
                news_tokens |= tokens(item.get("title", ""))
            if news_tokens:
                score += min(6, len(story_tokens & news_tokens))
            if score >= 4:
                matched.append({"term": term, "score": score})
        if matched:
            matched.sort(key=lambda item: (-item["score"], item["term"]))
            matches.append(
                {
                    "story_id": str(story.get("id") or story.get("url") or ""),
                    "title": clean(story.get("title") or story.get("headline")),
                    "trend_terms": [item["term"] for item in matched],
                    "score": matched[0]["score"],
                }
            )
    matches.sort(key=lambda item: (-item["score"], item["title"]))
    return matches[:limit]


def recommended_search_terms(trends, matches, limit=12):
    terms = []
    seen = set()

    def add(term):
        value = clean(term)
        key = value.lower()
        if value and len(value) <= 40 and key not in seen:
            seen.add(key)
            terms.append(value)

    for match in matches:
        for term in match.get("trend_terms") or []:
            add(term)
    for trend in trends:
        if trend.get("news") and is_uk_relevant(trend) and is_news_trend(trend):
            add(trend.get("term"))
    return terms[:limit]


def recommended_hashtags(terms, limit=5):
    tags = []
    for term in terms:
        words = re.findall(r"[A-Za-z0-9]+", term)
        if not words:
            continue
        tag = "#" + "".join(word.capitalize() for word in words)
        if len(tag) <= 30 and tag not in tags:
            tags.append(tag)
    return tags[:limit]


def build_trend_brief(trends, stories=None, now=None, x_trends=None):
    now = now or datetime.now(timezone.utc)
    x_trends = list(x_trends or [])
    queries = []
    for trend in trends[:20]:
        queries.append(
            {
                "term": clean(trend.get("term")),
                "traffic": trend.get("traffic", ""),
                "traffic_value": int(trend.get("traffic_value") or 0),
                "published_at": trend.get("published_at", ""),
                "news": list(trend.get("news") or [])[:3],
            }
        )
    x_queries = [
        {
            "term": clean(trend.get("term")),
            "traffic": trend.get("traffic", ""),
            "traffic_value": int(trend.get("traffic_value") or 0),
            "published_at": trend.get("published_at", ""),
        }
        for trend in x_trends[:30]
    ]
    combined = [*trends, *x_trends]
    matches = match_stories(stories or [], combined)
    terms = recommended_search_terms(combined, matches)
    has_x = bool(x_trends)
    return {
        "generated_at": now.isoformat(),
        "region": "GB",
        "source": "Google Trends RSS + X Trends UK" if has_x else "Google Trends RSS",
        "status": "ok" if combined else "unavailable",
        "queries": queries,
        "x_queries": x_queries,
        "x_trends_count": len(x_queries),
        "news_queries": [
            query
            for query in queries
            if query["news"] and is_uk_relevant(query) and is_news_trend(query)
        ],
        "matched_stories": matches,
        "recommended_search_terms": terms,
        "recommended_hashtags": recommended_hashtags(terms),
        "guidance": (
            "Use a trend term only when it accurately describes the story. Put it "
            "naturally in the title, description and tags. Never keyword-stuff or "
            "attach unrelated trending terms. X trends are search-demand signals, "
            "not a licence to invent a story."
        ),
    }
