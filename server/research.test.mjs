import assert from "node:assert/strict";
import test from "node:test";
import { parseArticle, parseRss, safeHttpUrl } from "../shared/research.mjs";

const RSS = `<?xml version="1.0"?>
<rss><channel>
  <item>
    <title><![CDATA[UK AI research gets new funding]]></title>
    <link>https://news.google.com/rss/articles/example</link>
    <pubDate>Tue, 10 Dec 2026 08:00:00 GMT</pubDate>
    <description><![CDATA[<a href="https://example.com">A new UK research programme</a>]]></description>
    <source url="https://www.bbc.co.uk">BBC News</source>
  </item>
  <item>
    <title>No link</title>
  </item>
</channel></rss>`;

test("parseRss extracts research candidates and strips HTML", () => {
  const rows = parseRss(RSS);
  assert.equal(rows.length, 1);
  assert.equal(rows[0].title, "UK AI research gets new funding");
  assert.equal(rows[0].source, "BBC News");
  assert.equal(rows[0].summary, "A new UK research programme");
  assert.match(rows[0].id, /^[a-f0-9]{24}$/);
});

test("parseRss can restrict results to today in UK time", () => {
  const sameDay = parseRss(RSS, {
    todayOnly: true,
    now: new Date("2026-12-10T12:00:00Z"),
  });
  assert.equal(sameDay.length, 1);
  const nextDay = parseRss(RSS, {
    todayOnly: true,
    now: new Date("2026-12-11T12:00:00Z"),
  });
  assert.equal(nextDay.length, 0);
});

test("parseArticle reads Open Graph metadata", () => {
  const html = `<html><head>
    <title>Fallback title</title>
    <meta property="og:title" content="NHS research trial expands">
    <meta name="description" content="A UK trial is expanding across England.">
    <meta property="og:site_name" content="BBC News">
    <meta property="article:published_time" content="2026-12-10T08:00:00Z">
  </head></html>`;
  const row = parseArticle(html, "https://www.bbc.co.uk/news/example");
  assert.equal(row.title, "NHS research trial expands");
  assert.equal(row.source, "BBC News");
  assert.equal(row.summary, "A UK trial is expanding across England.");
  assert.equal(row.url, "https://www.bbc.co.uk/news/example");
});

test("safeHttpUrl rejects local and non-http targets", () => {
  assert.equal(safeHttpUrl("http://127.0.0.1:8000/private"), "");
  assert.equal(safeHttpUrl("http://localhost/private"), "");
  assert.equal(safeHttpUrl("file:///etc/passwd"), "");
  assert.equal(safeHttpUrl("https://www.bbc.co.uk/news"), "https://www.bbc.co.uk/news");
});
