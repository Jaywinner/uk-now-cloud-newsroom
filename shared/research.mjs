import { createHash } from "node:crypto";
import net from "node:net";

const USER_AGENT = "UKNOWNewsroomBot/1.0 (+https://github.com/)";
const GOOGLE_NEWS_RSS =
  "https://news.google.com/rss/search?q={query}&hl=en-GB&gl=GB&ceid=GB:en";
const BING_NEWS_RSS =
  "https://www.bing.com/news/search?q={query}&format=rss&mkt=en-GB&setlang=en-gb";
const UK_TZ = "Europe/London";
const BATCHEXECUTE_URL = "https://news.google.com/_/DotsSplashUi/data/batchexecute";
const GOOGLE_NEWS_CTX = [
  ["X", "X", ["X", "X"], null, null, 1, 1, "US:en", null, 1, null, null, null, null, null, 0, 1],
  "X",
  "X",
  1,
  [1, 1, 1],
  1,
  1,
  null,
  0,
  0,
  null,
  0,
];
const resolvedUrls = new Map();

export function ukDate(value = new Date()) {
  const date = value instanceof Date ? value : new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: UK_TZ,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    })
      .formatToParts(date)
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}`;
}

function validDate(value) {
  const text = String(value || "").trim();
  if (!/^\d{4}-\d{2}-\d{2}$/.test(text)) return "";
  const date = new Date(`${text}T12:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === text ? text : "";
}

export function normaliseRange({from = "", to = "", todayOnly = false, now = new Date()} = {}) {
  const today = ukDate(now);
  let start = validDate(from);
  let end = validDate(to);
  if (!start && !end && todayOnly) start = end = today;
  if (!start && !end) return null;
  if (!start) start = end;
  if (!end) end = start;
  if (end < start) throw new Error("The end date must be on or after the start date");
  return {from: start, to: end};
}

export function inDateRange(value, range) {
  if (!range) return true;
  const date = validDate(value) || ukDate(value);
  return Boolean(date && date >= range.from && date <= range.to);
}

function hash(value) {
  return createHash("sha256").update(String(value || "")).digest("hex").slice(0, 24);
}

export function decodeEntities(value) {
  return String(value || "")
    .replace(/<!\[CDATA\[([\s\S]*?)\]\]>/g, "$1")
    .replace(/&#x([0-9a-f]+);/gi, (_, code) => String.fromCodePoint(parseInt(code, 16)))
    .replace(/&#(\d+);/g, (_, code) => String.fromCodePoint(parseInt(code, 10)))
    .replace(/&nbsp;/gi, " ")
    .replace(/&amp;/gi, "&")
    .replace(/&lt;/gi, "<")
    .replace(/&gt;/gi, ">")
    .replace(/&quot;/gi, '"')
    .replace(/&#39;|&apos;/gi, "'");
}

export function stripHtml(value) {
  return decodeEntities(String(value || ""))
    .replace(/<[^>]*>/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function textTag(block, name) {
  const match = String(block || "").match(
    new RegExp(`<${name}(?:\\s[^>]*)?>([\\s\\S]*?)<\\/${name}>`, "i"),
  );
  return match ? match[1] : "";
}

function directArticleLink(value) {
  try {
    const url = new URL(value);
    if (url.hostname.endsWith("bing.com") && url.pathname.includes("apiclick")) {
      return url.searchParams.get("url") || value;
    }
  } catch {
    return value;
  }
  return value;
}

export function parseRss(
  xml,
  {limit = 20, todayOnly = false, from = "", to = "", now = new Date()} = {},
) {
  const rows = [];
  const range = normaliseRange({from, to, todayOnly, now});
  const items = String(xml || "").matchAll(/<item\b[\s\S]*?<\/item>/gi);
  for (const item of items) {
    const block = item[0];
    const title = stripHtml(textTag(block, "title"));
    const link = directArticleLink(decodeEntities(textTag(block, "link").trim()));
    if (!title || !/^https?:\/\//i.test(link)) continue;
    let source = stripHtml(textTag(block, "source"));
    if (!source) {
      try {
        source = new URL(link).hostname.replace(/^www\./, "");
      } catch {
        source = "Research source";
      }
    }
    const summary = stripHtml(textTag(block, "description")).slice(0, 700);
    const published = stripHtml(textTag(block, "pubDate")) || stripHtml(textTag(block, "updated"));
    const publishedDate = ukDate(published);
    if (range && !inDateRange(publishedDate, range)) continue;
    rows.push({
      id: hash(link),
      title,
      url: link,
      source,
      summary,
      published_at: published,
      published_date: publishedDate,
      date_verified: false,
    });
    if (rows.length >= limit) break;
  }
  return rows;
}

function privateIp(value) {
  const ip = String(value || "").toLowerCase();
  if (net.isIPv4(ip)) {
    const parts = ip.split(".").map(Number);
    return (
      parts[0] === 0 ||
      parts[0] === 10 ||
      parts[0] === 127 ||
      (parts[0] === 169 && parts[1] === 254) ||
      (parts[0] === 172 && parts[1] >= 16 && parts[1] <= 31) ||
      (parts[0] === 192 && parts[1] === 168) ||
      (parts[0] === 100 && parts[1] >= 64 && parts[1] <= 127)
    );
  }
  return (
    ip === "::1" ||
    ip === "::" ||
    ip.startsWith("fc") ||
    ip.startsWith("fd") ||
    ip.startsWith("fe80") ||
    ip.startsWith("::ffff:127.") ||
    ip.startsWith("::ffff:10.") ||
    ip.startsWith("::ffff:192.168.")
  );
}

export function safeHttpUrl(value) {
  let url;
  try {
    url = new URL(String(value || "").trim());
  } catch {
    return "";
  }
  if (!["http:", "https:"].includes(url.protocol)) return "";
  const host = url.hostname.replace(/^\[|\]$/g, "").toLowerCase();
  if (!host) return "";
  if (host === "localhost" || host.endsWith(".local") || host.endsWith(".internal")) return "";
  if (net.isIP(host) && privateIp(host)) return "";
  return url.href;
}

function metaAttributes(html) {
  const values = {};
  for (const tag of String(html || "").match(/<meta\b[^>]*>/gi) || []) {
    const read = (name) => {
      const match = tag.match(new RegExp(`${name}\\s*=\\s*["']([^"']*)["']`, "i"));
      return match ? decodeEntities(match[1]) : "";
    };
    const key = (read("property") || read("name")).toLowerCase();
    const content = read("content");
    if (key && content && !values[key]) values[key] = content;
  }
  return values;
}

function publishedFromHtml(html) {
  const meta = metaAttributes(html);
  const direct = [
    "article:published_time",
    "og:published_time",
    "datepublished",
    "datecreated",
    "publish-date",
    "pubdate",
    "date",
    "uploaddate",
    "article:modified_time",
    "og:updated_time",
  ]
    .map((name) => stripHtml(meta[name] || ""))
    .find(Boolean);
  if (direct) return direct;
  for (const script of String(html || "").matchAll(
    /<script[^>]+type=["']application\/ld\+json["'][^>]*>([\s\S]*?)<\/script>/gi,
  )) {
    for (const name of ["datePublished", "dateCreated", "uploadDate", "dateModified"]) {
      const match = script[1].match(new RegExp(`"${name}"\\s*:\\s*"([^"]+)"`, "i"));
      if (match) return decodeEntities(match[1]);
    }
  }
  const time = String(html || "").match(/<time[^>]+datetime=["']([^"']+)["']/i);
  return time ? decodeEntities(time[1]) : "";
}

export function parseArticle(html, finalUrl, suppliedTitle = "") {
  const meta = metaAttributes(html);
  const titleTag = textTag(html, "title");
  const title = stripHtml(meta["og:title"] || titleTag || suppliedTitle);
  const summary = stripHtml(
    meta["og:description"] || meta.description || meta["twitter:description"] || "",
  ).slice(0, 700);
  let source = stripHtml(meta["og:site_name"] || meta["application-name"] || "");
  if (!source) {
    try {
      source = new URL(finalUrl).hostname.replace(/^www\./, "");
    } catch {
      source = "Research source";
    }
  }
  const published = publishedFromHtml(html);
  if (!title) throw new Error("The article did not expose a usable title");
  return {
    id: hash(finalUrl || title),
    title,
    url: finalUrl,
    source,
    summary,
    published_at: published,
    published_date: ukDate(published),
    date_verified: Boolean(published),
  };
}

async function fetchText(url, timeout = 15000) {
  const response = await fetch(url, {
    redirect: "follow",
    signal: AbortSignal.timeout(timeout),
    headers: {
      "User-Agent": USER_AGENT,
      Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    },
  });
  if (!response.ok) throw new Error(`Source returned ${response.status}`);
  const finalUrl = response.url || url;
  if (!safeHttpUrl(finalUrl)) throw new Error("Source redirected to a non-public URL");
  return {text: await response.text(), url: finalUrl};
}

async function mapLimit(items, limit, worker) {
  const results = new Array(items.length);
  let next = 0;
  async function run() {
    while (next < items.length) {
      const index = next++;
      results[index] = await worker(items[index], index);
    }
  }
  await Promise.all(Array.from({length: Math.min(limit, items.length)}, run));
  return results;
}

function nextDay(value) {
  const date = new Date(`${value}T12:00:00Z`);
  date.setUTCDate(date.getUTCDate() + 1);
  return date.toISOString().slice(0, 10);
}

function parseBatchExecute(text) {
  let body = String(text || "").replace(/^\)\]\}'\s*/, "").trim();
  if (body.includes("\n\n")) body = body.split("\n\n", 1)[1].trim();
  let rows;
  try {
    rows = JSON.parse(body);
  } catch {
    const line = body.split("\n").find((item) => item.trim().startsWith("["));
    if (!line) return "";
    try {
      rows = JSON.parse(line);
    } catch {
      return "";
    }
  }
  for (const row of Array.isArray(rows) ? rows : []) {
    if (!Array.isArray(row)) continue;
    let payload = row[2];
    if (typeof payload === "string") {
      try {
        payload = JSON.parse(payload);
      } catch {
        continue;
      }
    }
    if (Array.isArray(payload) && payload[0] === "garturlres" && typeof payload[1] === "string") {
      return payload[1];
    }
  }
  const match = body.match(/"garturlres"\s*,\s*"([^"]+)"/);
  return match ? match[1].replaceAll("\\/", "/") : "";
}

export async function resolveArticleUrl(value, {timeout = 12000} = {}) {
  const safe = safeHttpUrl(value);
  if (!safe) return "";
  const url = new URL(safe);
  if (url.hostname !== "news.google.com") return safe;
  if (resolvedUrls.has(safe)) return resolvedUrls.get(safe);
  const articleId = url.pathname.split("/").filter(Boolean).pop();
  if (!articleId) return safe;
  try {
    const page = await fetchText(
      `https://news.google.com/rss/articles/${articleId}?hl=en-GB&gl=GB&ceid=GB:en`,
      timeout,
    );
    const signature = page.text.match(/data-n-a-sg="([^"]+)"/);
    const timestamp = page.text.match(/data-n-a-ts="([^"]+)"/);
    if (!signature || !timestamp) return safe;
    const inner = [
      "garturlreq",
      GOOGLE_NEWS_CTX,
      articleId,
      Number(timestamp[1]),
      signature[1],
    ];
    const form = new URLSearchParams({
      "f.req": JSON.stringify([[["Fbv4je", JSON.stringify(inner), null, "0"]]]),
    });
    const response = await fetch(BATCHEXECUTE_URL, {
      method: "POST",
      headers: {"Content-Type": "application/x-www-form-urlencoded;charset=UTF-8"},
      body: form,
      signal: AbortSignal.timeout(timeout),
    });
    if (!response.ok) return safe;
    const decoded = safeHttpUrl(parseBatchExecute(await response.text()));
    const resolved = decoded || safe;
    resolvedUrls.set(safe, resolved);
    return resolved;
  } catch {
    return safe;
  }
}

export async function fetchResearch(
  query,
  {limit = 12, todayOnly = true, from = "", to = "", verifyDates = true} = {},
) {
  const clean = String(query || "").trim();
  if (!clean) throw new Error("A research query is required");
  const range = normaliseRange({from, to, todayOnly});
  const verification = {checked: 0, stale: 0, unverified: 0, verified: 0};
  let lastError;
  for (const template of [BING_NEWS_RSS, GOOGLE_NEWS_RSS]) {
    try {
      const dated =
        template === GOOGLE_NEWS_RSS && range
          ? `${clean} after:${range.from} before:${nextDay(range.to)}`
          : clean;
      const suffix = template === BING_NEWS_RSS ? '&qft=sortbydate%3d"1"' : "";
      const rssUrl = template.replace("{query}", encodeURIComponent(dated)) + suffix;
      const {text} = await fetchText(rssUrl);
      const rows = parseRss(text, {
        limit: Math.max(limit * 2, 16),
        from: range?.from || "",
        to: range?.to || "",
      });
      if (!rows.length) continue;
      if (!verifyDates) {
        return {results: rows.slice(0, limit), range, verification};
      }
      const resolved = await mapLimit(rows, 6, async (row) => ({
        row,
        url: await resolveArticleUrl(row.url),
      }));
      const checked = await mapLimit(resolved, 6, async ({row, url}) => {
        verification.checked += 1;
        try {
          const article = await fetchArticle(url, {title: row.title});
          const publishedDate = article.published_date || ukDate(article.published_at);
          if (!publishedDate) {
            verification.unverified += 1;
            return null;
          }
          if (!inDateRange(publishedDate, range)) {
            verification.stale += 1;
            return null;
          }
          verification.verified += 1;
          return {
            ...row,
            ...article,
            id: row.id,
            url: article.url || url,
            source: article.source || row.source,
            published_at: article.published_at || row.published_at,
            published_date: publishedDate,
            date_verified: true,
          };
        } catch {
          verification.unverified += 1;
          return null;
        }
      });
      const results = checked.filter(Boolean).slice(0, limit);
      if (results.length) return {results, range, verification};
    } catch (error) {
      lastError = error;
    }
  }
  if (lastError) throw lastError;
  return {results: [], range, verification};
}

export async function fetchArticle(url, {title = ""} = {}) {
  const safe = safeHttpUrl(url);
  if (!safe) throw new Error("Enter a public http(s) article URL");
  const resolved = await resolveArticleUrl(safe);
  if (new URL(resolved || safe).hostname === "news.google.com") {
    throw new Error("Could not resolve that Google News link to the publisher");
  }
  const {text, url: finalUrl} = await fetchText(resolved || safe, 20000);
  return parseArticle(text, finalUrl, title);
}

const ENGAGEMENT_WORDS =
  /\b(relegation|title|record|fury|warning|warns|survival|crisis|ban|fight|wins|beats|hat-trick|crash|row|split|quit|resign|inflation|nhs|storm|strike|shortage|surge|collapse|emergency|scandal|probe|investigation|exclusive|first|last|who|why|how)\b/i;
const SPORT_WORDS =
  /\b(football|premier league|arsenal|chelsea|liverpool|man utd|manchester united|man city|tottenham|aston villa|cricket|ashes|rugby|six nations|f1|formula one|boxing|darts|tennis|wimbledon|golf|olympic|sport|relegation|title race)\b/i;

function candidateText(item) {
  return `${item.title || ""} ${item.summary || ""}`;
}

function heuristicScore(item) {
  const text = candidateText(item);
  let score = item.date_verified ? 4 : 0;
  if (SPORT_WORDS.test(text)) score += 12;
  if (ENGAGEMENT_WORDS.test(text)) score += 4;
  if (/\d/.test(item.title || "")) score += 1;
  if ((item.title || "").length >= 35 && (item.title || "").length <= 95) score += 1;
  if ((item.summary || "").length > 80) score += 1;
  if (/^(bbc|sky|guardian|financial times|the times|telegraph|independent|pa media)/i.test(item.source || "")) {
    score += 2;
  }
  if (item.published_date) {
    const today = ukDate();
    if (item.published_date === today) score += 5;
    else if (item.published_date === nextDay(today)) score += 1;
  }
  return score;
}

function heuristicPick(item) {
  const sport = SPORT_WORDS.test(candidateText(item));
  return {
    index: item.index,
    reason: sport
      ? "Sport leads reach and gives viewers a team, player or result to react to."
      : "High-stakes UK news with a clear consequence and a comment prompt.",
    hook: (item.title || "").replace(/[.!?]+$/, "").slice(0, 90),
    thumbnail_text: (item.title || "").split(/\s+/).slice(0, 3).join(" "),
    comment_question: sport
      ? "Who wins it from here? Tell us in the comments."
      : "What should UK NOW follow next? Tell us below.",
  };
}

function cleanCandidate(item, index) {
  const url = safeHttpUrl(item?.url);
  if (!url || !item?.title) return null;
  return {
    index,
    title: stripHtml(item.title).slice(0, 220),
    url,
    source: stripHtml(item.source || "").slice(0, 120),
    summary: stripHtml(item.summary || "").slice(0, 500),
    published_at: stripHtml(item.published_at || "").slice(0, 80),
    published_date: validDate(item.published_date) || ukDate(item.published_at),
    date_verified: Boolean(item.date_verified),
  };
}

function parseJsonText(text) {
  return JSON.parse(String(text || "").replace(/^```(?:json)?\s*/i, "").replace(/```$/i, "").trim());
}

async function geminiPicks(candidates, query, limit) {
  const key = String(process.env.GEMINI_API_KEY || "").trim();
  if (!key) return null;
  const prompt = `You are the growth editor for UK NOW, a UK news explainer channel. Pick the ${limit} stories from the candidates below that are most likely to earn views, watch time and new subscribers without clickbait or invented facts.
Prefer sport and high-stakes UK news. Prefer verified dates, concrete consequences, named teams/people and a clear binary comment question. Do not pick two versions of the same story.
Return ONLY JSON: {"picks":[{"index":0,"reason":"max 22 words","hook":"4-8 word true hook","thumbnail_text":"2-4 words","comment_question":"max 90 chars"}]}.
Query: ${query || "latest UK news"}
Candidates:
${JSON.stringify(candidates.map(({index, title, source, summary, published_date}) => ({index, title, source, summary, published_date})))}`;
  const models = [
    process.env.GEMINI_MODEL,
    "gemini-2.5-flash",
    "gemini-flash-latest",
    "gemini-2.0-flash",
  ].filter(Boolean);
  let lastError = "";
  for (const model of [...new Set(models)]) {
    try {
      const response = await fetch(
        `https://generativelanguage.googleapis.com/v1beta/models/${model}:generateContent?key=${encodeURIComponent(key)}`,
        {
          method: "POST",
          headers: {"Content-Type": "application/json"},
          body: JSON.stringify({
            contents: [{parts: [{text: prompt}]}],
            generationConfig: {responseMimeType: "application/json", temperature: 0.2},
          }),
          signal: AbortSignal.timeout(8000),
        },
      );
      if (!response.ok) {
        lastError = `${model}: HTTP ${response.status}`;
        continue;
      }
      const data = await response.json();
      const text = data?.candidates?.[0]?.content?.parts?.[0]?.text;
      if (!text) {
        lastError = `${model}: empty response`;
        continue;
      }
      const parsed = parseJsonText(text);
      if (!Array.isArray(parsed.picks)) throw new Error("picks missing");
      return parsed.picks;
    } catch (error) {
      lastError = `${model}: ${error.message}`;
    }
  }
  throw new Error(lastError || "Gemini ranking unavailable");
}

export async function pickResearch(candidates, {query = "", limit = 3} = {}) {
  const rows = (Array.isArray(candidates) ? candidates : [])
    .map(cleanCandidate)
    .filter(Boolean)
    .slice(0, 30);
  if (!rows.length) throw new Error("No research results to rank");
  const ranked = [...rows].sort(
    (a, b) => heuristicScore(b) - heuristicScore(a) || a.index - b.index,
  );
  const byIndex = new Map(rows.map((item) => [item.index, item]));
  let ai = false;
  let provider = "growth-editor";
  let error = "";
  let picks = [];
  try {
    const generated = await geminiPicks(rows, query, limit);
    if (generated) {
      const seen = new Set();
      for (const pick of generated) {
        const index = Number(pick.index);
        const item = byIndex.get(index);
        if (!item || seen.has(index)) continue;
        seen.add(index);
        picks.push({
          ...item,
          reason: String(pick.reason || "").slice(0, 180),
          hook: String(pick.hook || "").slice(0, 120),
          thumbnail_text: String(pick.thumbnail_text || "").slice(0, 40),
          comment_question: String(pick.comment_question || "").slice(0, 120),
        });
        if (picks.length >= limit) break;
      }
      ai = picks.length > 0;
      provider = ai ? "gemini" : provider;
    }
  } catch (ex) {
    error = ex.message;
  }
  for (const item of ranked) {
    if (picks.length >= limit) break;
    if (picks.some((pick) => pick.index === item.index)) continue;
    picks.push({...item, ...heuristicPick(item)});
  }
  return {picks, ai, provider, error, candidates: rows.length};
}
