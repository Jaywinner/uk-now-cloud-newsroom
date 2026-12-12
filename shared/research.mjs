import { createHash } from "node:crypto";
import net from "node:net";

const USER_AGENT = "UKNOWNewsroomBot/1.0 (+https://github.com/)";
const GOOGLE_NEWS_RSS =
  "https://news.google.com/rss/search?q={query}&hl=en-GB&gl=GB&ceid=GB:en";
const BING_NEWS_RSS =
  "https://www.bing.com/news/search?q={query}&format=rss&mkt=en-GB&setlang=en-gb";
const UK_TZ = "Europe/London";

function ukDate(value = new Date()) {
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

export function parseRss(xml, {limit = 20, todayOnly = false, now = new Date()} = {}) {
  const rows = [];
  const today = ukDate(now);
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
    if (todayOnly && ukDate(published) !== today) continue;
    rows.push({
      id: hash(link),
      title,
      url: link,
      source,
      summary,
      published_at: published,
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
  const published =
    stripHtml(meta["article:published_time"] || meta["date"] || meta["pubdate"] || "") || "";
  if (!title) throw new Error("The article did not expose a usable title");
  return {
    id: hash(finalUrl || title),
    title,
    url: finalUrl,
    source,
    summary,
    published_at: published,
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

export async function fetchResearch(query, {limit = 12, todayOnly = true} = {}) {
  const clean = String(query || "").trim();
  if (!clean) throw new Error("A research query is required");
  let lastError;
  for (const template of [BING_NEWS_RSS, GOOGLE_NEWS_RSS]) {
    try {
      const rssUrl = template.replace("{query}", encodeURIComponent(clean));
      const {text} = await fetchText(rssUrl);
      const rows = parseRss(text, {limit, todayOnly});
      if (rows.length) return rows;
    } catch (error) {
      lastError = error;
    }
  }
  if (lastError) throw lastError;
  return [];
}

export async function fetchArticle(url, {title = ""} = {}) {
  const safe = safeHttpUrl(url);
  if (!safe) throw new Error("Enter a public http(s) article URL");
  const {text, url: finalUrl} = await fetchText(safe, 20000);
  return parseArticle(text, finalUrl, title);
}
