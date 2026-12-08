import os
import json
import re
import time
import hashlib
import pathlib

import feedparser
import requests

API = os.environ.get("UKNOW_API_URL", "").rstrip("/")
TOKEN = os.environ.get("UKNOW_ADMIN_TOKEN", "")
GEMINI = os.environ.get("GEMINI_API_KEY", "")
OUT = pathlib.Path("output")
OUT.mkdir(exist_ok=True)
HEADERS = {"Authorization": f"Bearer {TOKEN}"}
USER_AGENT = "UKNOWNewsroomBot/1.0 (+https://github.com/)"
FEEDS = [
    ("BBC News", "https://feeds.bbci.co.uk/news/uk/rss.xml"),
    ("Sky News", "https://feeds.skynews.com/feeds/rss/uk.xml"),
    ("GOV.UK", "https://www.gov.uk/search/news-and-communications.atom"),
    ("The Independent", "https://www.independent.co.uk/news/uk/rss"),
    ("ONS", "https://www.ons.gov.uk/releasecalendar?rss&highlight=true&limit=10&page=1&release-type=type-published&sort=date-newest"),
    ("Met Office", "https://www.metoffice.gov.uk/public/data/PWSCache/WarningsRSS/Region/UK"),
]


def clean(value):
    return re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", value or "")).strip()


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
                rows.append(
                    {
                        "id": sid,
                        "title": title,
                        "source": source,
                        "url": link,
                        "summary": summary,
                        "published_at": published,
                    }
                )
        except Exception as ex:
            print("Feed error", source, ex)
    return rows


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


def normalise_script(script, stories):
    if not isinstance(script, dict):
        raise RuntimeError("Gemini did not return a JSON object")

    by_url = {s["url"]: s.get("source") for s in stories if s.get("url")}
    by_headline = {s["title"].strip().lower(): s.get("source") for s in stories if s.get("title")}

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
        return {
            "headline": headline,
            "narration": narration,
            "source_name": name,
            "source_url": url,
            "caveat": as_text(raw.get("caveat")),
        }

    story_rows = [s for s in (normalise_story(x) for x in script.get("stories", []) or []) if s]
    if not story_rows:
        raise RuntimeError("Gemini returned no usable stories")

    clip_rows = [s for s in (normalise_story(x) for x in script.get("short_clips", []) or []) if s]
    if not clip_rows:
        clip_rows = story_rows[:3]

    return {
        "title": as_text(script.get("title")) or "UK NOW Daily News",
        "intro": as_text(script.get("intro")) or "The latest UK headlines.",
        "stories": story_rows,
        "outro": as_text(script.get("outro")) or "That is your UK NOW briefing.",
        "short_clips": clip_rows[:3],
    }


def fallback_script(stories, focus=""):
    selected = stories[:5]
    sources = ", ".join(dict.fromkeys(s["source"] for s in selected if s.get("source")))

    def story_row(story, short=False):
        summary = (story.get("summary") or "").strip()
        narration = f"{story['source']} reports: {story['title']}."
        if summary and not short:
            snippet = summary if len(summary) <= 280 else summary[:280].rsplit(" ", 1)[0]
            if snippet:
                narration += " " + snippet.rstrip(".") + "."
        return {
            "headline": story["title"],
            "narration": narration,
            "source_name": story.get("source", ""),
            "source_url": story.get("url", ""),
            "caveat": "Based on the published RSS headline and summary; verify the source before broadcast.",
        }

    return {
        "title": "UK NOW Daily News",
        "intro": f"The latest UK headlines from {sources}." if sources else "The latest UK headlines.",
        "stories": [story_row(s) for s in selected],
        "outro": "That is your UK NOW briefing. Check the original sources before sharing.",
        "short_clips": [story_row(s, short=True) for s in selected[:3]],
    }


def gemini_script(stories, focus=""):
    if not GEMINI:
        return fallback_script(stories, focus)
    selected = stories[:7]
    prompt = f"""You are the editorial research assistant for UK NOW, a UK news explainer channel.
Use ONLY the supplied RSS titles and summaries. Do not invent facts, quotes, statistics, dates or context.
If a summary is insufficient, say so and avoid making a factual claim beyond the headline.
Create an original, concise 5-story news script. Focus: {focus or 'top UK developments'}.
Return ONLY valid JSON with keys title, intro, stories (array of objects with headline, narration, source_name, source_url, caveat), outro, short_clips (array of 3 objects with headline, narration, source_url).
Each story must include its source URL. Clearly distinguish allegation from established fact.
INPUT:
{json.dumps(selected, ensure_ascii=False)}"""
    model = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json", "temperature": 0.2},
    }

    last_error = None
    for attempt in range(3):
        response = requests.post(url, json=payload, timeout=90)
        if response.status_code in (429, 500, 502, 503, 504):
            last_error = f"Gemini HTTP {response.status_code}"
            time.sleep(2**attempt)
            continue
        response.raise_for_status()
        data = response.json()
        try:
            text = data["candidates"][0]["content"]["parts"][0]["text"]
        except (KeyError, IndexError) as ex:
            raise RuntimeError(f"Unexpected Gemini response: {data}") from ex
        try:
            script = json.loads(strip_fences(text))
        except json.JSONDecodeError as ex:
            raise RuntimeError(f"Gemini returned invalid JSON: {ex}") from ex
        return normalise_script(script, stories)

    raise RuntimeError(f"Gemini request failed after retries: {last_error}")


def build_vertical(script):
    return {
        "title": script["title"],
        "intro": script["intro"],
        "stories": script["short_clips"][:3],
        "outro": script["outro"],
    }


def narration_text(script):
    parts = [script.get("intro", "")]
    parts += [story.get("narration", "") for story in script.get("stories", [])]
    parts.append(script.get("outro", ""))
    return " ".join(part for part in parts if part).strip() + "\n"


def main():
    stories = collect()
    if not stories:
        raise RuntimeError("No RSS stories collected")
    save_stories(stories)

    script = gemini_script(stories, os.environ.get("UKNOW_FOCUS", ""))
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

    print(
        json.dumps(
            {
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
