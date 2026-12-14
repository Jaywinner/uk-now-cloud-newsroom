import http from "node:http";
import { timingSafeEqual } from "node:crypto";
import { readFile, stat } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { fetchArticle, fetchResearch, pickResearch, safeHttpUrl } from "../shared/research.mjs";
import { readDecisions, writeDecisions } from "./store.mjs";

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const FRONTEND = path.join(ROOT, "frontend");
const DATA = path.join(FRONTEND, "data");
const PORT = Number(process.env.PORT || 10000);
const HOST = process.env.HOST || "0.0.0.0";
const REPO = process.env.GITHUB_REPO || "Jaywinner/uk-now-cloud-newsroom";
const WORKFLOW = process.env.GITHUB_WORKFLOW || "daily.yml";
const BRANCH = process.env.GITHUB_BRANCH || "main";
const ADMIN_TOKEN = process.env.ADMIN_TOKEN || "";
const MAX_BODY = 1024 * 1024;

const CONTENT_TYPES = {
  ".css": "text/css; charset=utf-8",
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".json": "application/json; charset=utf-8",
  ".png": "image/png",
  ".svg": "image/svg+xml",
  ".webmanifest": "application/manifest+json",
};

function sendJson(response, status, data) {
  const body = JSON.stringify(data);
  response.writeHead(status, {
    "Content-Type": "application/json; charset=utf-8",
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*",
    "Access-Control-Allow-Headers": "Authorization, Content-Type",
    "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
  });
  response.end(body);
}

function sendText(response, status, body, type = "text/plain; charset=utf-8") {
  response.writeHead(status, {
    "Content-Type": type,
    "Cache-Control": "no-store",
    "Access-Control-Allow-Origin": "*",
  });
  response.end(body);
}

function authorised(request) {
  if (!ADMIN_TOKEN) return false;
  const header = request.headers.authorization || "";
  const supplied = header.startsWith("Bearer ") ? header.slice(7) : "";
  if (!supplied) return false;
  const expected = Buffer.from(ADMIN_TOKEN);
  const actual = Buffer.from(supplied);
  return expected.length === actual.length && timingSafeEqual(expected, actual);
}

function body(request) {
  return new Promise((resolve, reject) => {
    let size = 0;
    const chunks = [];
    request.on("data", (chunk) => {
      size += chunk.length;
      if (size > MAX_BODY) {
        reject(Object.assign(new Error("Request body is too large"), {status: 413}));
        request.destroy();
        return;
      }
      chunks.push(chunk);
    });
    request.on("end", () => {
      const raw = Buffer.concat(chunks).toString("utf8");
      if (!raw) return resolve({});
      try {
        const value = JSON.parse(raw);
        resolve(value && typeof value === "object" && !Array.isArray(value) ? value : {});
      } catch {
        reject(Object.assign(new Error("Invalid JSON"), {status: 400}));
      }
    });
    request.on("error", reject);
  });
}

function text(value, max = 1000) {
  return typeof value === "string" ? value.trim().slice(0, max) : "";
}

function validDate(value) {
  const raw = text(value, 10);
  if (!/^\d{4}-\d{2}-\d{2}$/.test(raw)) return "";
  const date = new Date(`${raw}T12:00:00Z`);
  return !Number.isNaN(date.getTime()) && date.toISOString().slice(0, 10) === raw ? raw : "";
}

function storiesInput(value) {
  if (!Array.isArray(value)) return "";
  const rows = value
    .slice(0, 12)
    .map((item) => {
      const url = safeHttpUrl(item?.url);
      const title = text(item?.title, 220);
      if (!url || !title) return null;
      return {
        title,
        url,
        source: text(item?.source, 120),
        summary: text(item?.summary, 700),
        published_at: text(item?.published_at, 80),
        published_date: validDate(item?.published_date),
      };
    })
    .filter(Boolean);
  return rows.length ? JSON.stringify(rows).slice(0, 20000) : "";
}

function dispatchInputs(payload) {
  const researchUrl = text(payload.research_url, 2000);
  if (researchUrl && !safeHttpUrl(researchUrl)) {
    throw Object.assign(new Error("Enter a public http(s) research URL"), {status: 400});
  }
  const researchStories = storiesInput(payload.research_stories);
  const researchFrom = validDate(payload.research_from);
  const researchTo = validDate(payload.research_to);
  if (researchFrom && researchTo && researchTo < researchFrom) {
    throw Object.assign(new Error("The end date must be on or after the start date"), {
      status: 400,
    });
  }
  return {
    focus: text(payload.focus, 500),
    research_query: researchUrl || researchStories ? "" : text(payload.research_query, 300),
    research_url: researchStories ? "" : researchUrl,
    research_title: researchStories ? "" : text(payload.research_title, 300),
    research_summary: researchStories ? "" : text(payload.research_summary, 700),
    research_from: researchFrom,
    research_to: researchTo,
    research_stories: researchStories,
  };
}

async function dispatchWorkflow(inputs) {
  const token = process.env.GITHUB_TOKEN || "";
  if (!token) throw Object.assign(new Error("GITHUB_TOKEN is not configured"), {status: 500});
  const response = await fetch(
    `https://api.github.com/repos/${REPO}/actions/workflows/${WORKFLOW}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ref: BRANCH, inputs}),
    },
  );
  if (!response.ok) {
    throw Object.assign(
      new Error(`GitHub dispatch failed: ${response.status} ${await response.text()}`),
      {status: 502},
    );
  }
  return {
    job_id: `job-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    status: "dispatched",
    run_url: `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`,
  };
}

async function handleApi(request, response, url) {
  const route = url.pathname.replace(/^\/api\/?/, "").replace(/\/$/, "");
  if (route === "health") {
    return sendJson(response, 200, {ok: true, service: "uk-now", research: true});
  }
  if (!ADMIN_TOKEN) return sendJson(response, 500, {error: "ADMIN_TOKEN is not configured"});
  if (!authorised(request)) return sendJson(response, 401, {error: "Unauthorised"});

  if (request.method === "GET" && route === "decisions") {
    return sendJson(response, 200, {decisions: await readDecisions()});
  }

  if (request.method === "POST" && route === "approve") {
    const payload = await body(request);
    const id = text(payload.id, 200);
    if (!id || !["approved", "rejected"].includes(payload.decision)) {
      return sendJson(response, 400, {error: "id and decision are required"});
    }
    const decisions = await readDecisions();
    decisions[id] = {
      status: payload.decision,
      decided_at: new Date().toISOString(),
      decision_note: text(payload.note, 1000),
    };
    await writeDecisions(decisions);
    return sendJson(response, 200, {ok: true, decision: decisions[id]});
  }

  if (request.method === "GET" && route === "research") {
    const articleUrl = url.searchParams.get("url") || "";
    const query = url.searchParams.get("q") || "";
    const from = validDate(url.searchParams.get("from") || "");
    const to = validDate(url.searchParams.get("to") || "");
    if ((url.searchParams.get("from") && !from) || (url.searchParams.get("to") && !to)) {
      return sendJson(response, 400, {error: "Dates must use YYYY-MM-DD"});
    }
    if (from && to && to < from) {
      return sendJson(response, 400, {error: "The end date must be on or after the start date"});
    }
    if (articleUrl) {
      const safe = safeHttpUrl(articleUrl);
      if (!safe) return sendJson(response, 400, {error: "Enter a public http(s) article URL"});
      const result = await fetchArticle(safe);
      return sendJson(response, 200, {mode: "url", query: "", results: [result]});
    }
    if (!query.trim()) return sendJson(response, 400, {error: "A research query is required"});
    const research = await fetchResearch(query, {
      from,
      to,
      todayOnly: !from && !to,
    });
    return sendJson(response, 200, {
      mode: "query",
      query,
      results: research.results,
      range: research.range,
      verification: research.verification,
    });
  }

  if (request.method === "POST" && route === "research/pick") {
    const payload = await body(request);
    try {
      const ranked = await pickResearch(payload.results, {
        query: text(payload.query, 300),
        limit: 3,
      });
      return sendJson(response, 200, ranked);
    } catch (error) {
      return sendJson(response, 400, {error: error.message || "Could not rank research results"});
    }
  }

  if (request.method === "POST" && route === "research/run") {
    const payload = await body(request);
    const inputs = dispatchInputs(payload);
    if (!inputs.research_url && !inputs.research_query && !inputs.research_stories) {
      return sendJson(response, 400, {error: "Enter a research topic or article URL"});
    }
    return sendJson(response, 200, await dispatchWorkflow(inputs));
  }

  if (request.method === "POST" && route === "run") {
    const payload = await body(request);
    const inputs = dispatchInputs(payload);
    return sendJson(response, 200, await dispatchWorkflow(inputs));
  }

  if (request.method === "POST" && route === "youtube") {
    const payload = await body(request);
    const format = payload.format === "vertical" ? "vertical" : "landscape";
    const privacy = ["private", "unlisted", "public"].includes(payload.privacy)
      ? payload.privacy
      : "private";
    const inputs = {
      upload_video_url: text(payload.video_url, 2000),
      upload_format: format,
      upload_title: text(payload.title, 100),
      upload_privacy: privacy,
      upload_metadata_url: text(payload.metadata_url, 2000),
    };
    return sendJson(response, 200, await dispatchWorkflow(inputs));
  }

  return sendJson(response, 404, {error: "Not found"});
}

function safePath(root, requestPath) {
  const decoded = decodeURIComponent(requestPath);
  const resolved = path.resolve(root, `.${decoded}`);
  return resolved === root || resolved.startsWith(`${root}${path.sep}`) ? resolved : "";
}

async function serveFile(request, response, filePath) {
  try {
    const info = await stat(filePath);
    if (!info.isFile()) return false;
    const extension = path.extname(filePath).toLowerCase();
    response.writeHead(200, {
      "Content-Type": CONTENT_TYPES[extension] || "application/octet-stream",
      "Cache-Control": extension === ".html" ? "no-store" : "public, max-age=300",
      "Access-Control-Allow-Origin": "*",
    });
    response.end(await readFile(filePath));
    return true;
  } catch {
    return false;
  }
}

async function handleStatic(request, response, url) {
  if (request.method !== "GET" && request.method !== "HEAD") {
    return sendText(response, 405, "Method not allowed");
  }

  if (url.pathname === "/config.js") {
    const config = {
      MODE: "render",
      REPO,
      BRANCH,
      DATA_BASE: `https://raw.githubusercontent.com/${REPO}/${BRANCH}/frontend/data`,
      API_BASE: "",
      WORKFLOW,
    };
    return sendText(
      response,
      200,
      `window.UKNOW_CONFIG = ${JSON.stringify(config)};\n`,
      "text/javascript; charset=utf-8",
    );
  }

  const dataPath = url.pathname.startsWith("/data/")
    ? safePath(DATA, url.pathname.slice("/data".length))
    : "";
  if (dataPath && (await serveFile(request, response, dataPath))) return;

  const requested = url.pathname === "/" ? "/index.html" : url.pathname;
  const filePath = safePath(FRONTEND, requested);
  if (filePath && (await serveFile(request, response, filePath))) return;
  if (!path.extname(url.pathname) && (await serveFile(request, response, path.join(FRONTEND, "index.html")))) {
    return;
  }
  sendText(response, 404, "Not found");
}

const server = http.createServer(async (request, response) => {
  if (request.method === "OPTIONS") {
    response.writeHead(204, {
      "Access-Control-Allow-Origin": "*",
      "Access-Control-Allow-Headers": "Authorization, Content-Type",
      "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
    });
    return response.end();
  }

  const url = new URL(request.url || "/", `http://${request.headers.host || "localhost"}`);
  try {
    if (url.pathname === "/api" || url.pathname.startsWith("/api/")) {
      await handleApi(request, response, url);
    } else {
      await handleStatic(request, response, url);
    }
  } catch (error) {
    console.error("Request failed", request.method, url.pathname, error);
    if (!response.headersSent) {
      sendJson(response, error.status || 500, {error: error.message || "Server error"});
    } else {
      response.end();
    }
  }
});

server.listen(PORT, HOST, () => {
  console.log(`UK NOW newsroom listening on http://${HOST}:${PORT}`);
  console.log(`Repository: ${REPO}; workflow: ${WORKFLOW}; data: ${DATA}`);
});
