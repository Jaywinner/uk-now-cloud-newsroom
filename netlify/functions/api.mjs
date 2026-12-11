import { getStore } from "@netlify/blobs";
import { timingSafeEqual } from "node:crypto";
import { fetchArticle, fetchResearch, safeHttpUrl } from "../../shared/research.mjs";

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "Authorization, Content-Type",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS",
};

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json", ...CORS },
  });

function isAuthorised(request) {
  const expected = process.env.ADMIN_TOKEN || "";
  const header = request.headers.get("authorization") || "";
  const supplied = header.startsWith("Bearer ") ? header.slice(7) : "";
  if (!expected || !supplied) return false;
  const a = Buffer.from(expected);
  const b = Buffer.from(supplied);
  return a.length === b.length && timingSafeEqual(a, b);
}

async function readDecisions(store) {
  return (await store.get("decisions", { type: "json" })) || {};
}

function text(value, max = 1000) {
  return typeof value === "string" ? value.trim().slice(0, max) : "";
}

function researchInputs(payload) {
  const researchUrl = text(payload.research_url, 2000);
  if (researchUrl && !safeHttpUrl(researchUrl)) {
    throw Object.assign(new Error("Enter a public http(s) research URL"), {status: 400});
  }
  return {
    focus: text(payload.focus, 500),
    research_query: researchUrl ? "" : text(payload.research_query, 300),
    research_url: researchUrl,
    research_title: text(payload.research_title, 300),
    research_summary: text(payload.research_summary, 700),
  };
}

async function dispatchWorkflow(inputs) {
  const repo = process.env.GITHUB_REPO || "Jaywinner/uk-now-cloud-newsroom";
  const ghToken = process.env.GITHUB_TOKEN || "";
  if (!ghToken) {
    throw Object.assign(new Error("GITHUB_TOKEN is not configured in Netlify"), {status: 500});
  }
  const workflow = process.env.GITHUB_WORKFLOW || "daily.yml";
  const response = await fetch(
    `https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${ghToken}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: "main", inputs }),
    },
  );
  if (!response.ok) {
    throw Object.assign(
      new Error(`GitHub dispatch failed: ${response.status} ${await response.text()}`),
      {status: 502},
    );
  }
  return `https://github.com/${repo}/actions/workflows/${workflow}`;
}

export default async (request) => {
  if (request.method === "OPTIONS") {
    return new Response(null, { status: 204, headers: CORS });
  }

  const url = new URL(request.url);
  const parts = url.pathname.split("/").filter(Boolean);
  const apiIndex = parts.lastIndexOf("api");
  const route = (apiIndex >= 0 ? parts.slice(apiIndex + 1) : parts).join("/");

  if (route === "health") return json({ ok: true });
  if (!process.env.ADMIN_TOKEN) {
    return json({ error: "ADMIN_TOKEN is not configured" }, 500);
  }
  if (!isAuthorised(request)) {
    return json({ error: "Unauthorised" }, 401);
  }

  const store = getStore("uknow");

  if (request.method === "GET" && route === "decisions") {
    return json({ decisions: await readDecisions(store) });
  }

  if (request.method === "POST" && route === "approve") {
    let payload;
    try {
      payload = await request.json();
    } catch {
      return json({ error: "Invalid JSON" }, 400);
    }
    const id = typeof payload.id === "string" ? payload.id.trim() : "";
    const decision = payload.decision;
    if (!id || !["approved", "rejected"].includes(decision)) {
      return json({ error: "id and decision are required" }, 400);
    }
    const decisions = await readDecisions(store);
    decisions[id] = {
      status: decision,
      decided_at: new Date().toISOString(),
      decision_note: typeof payload.note === "string" ? payload.note.slice(0, 1000) : "",
    };
    await store.setJSON("decisions", decisions);
    return json({ ok: true, decision: decisions[id] });
  }

  if (request.method === "GET" && route === "research") {
    const articleUrl = url.searchParams.get("url") || "";
    const query = url.searchParams.get("q") || "";
    try {
      if (articleUrl) {
        const safe = safeHttpUrl(articleUrl);
        if (!safe) return json({ error: "Enter a public http(s) article URL" }, 400);
        const result = await fetchArticle(safe);
        return json({ mode: "url", query: "", results: [result] });
      }
      if (!query.trim()) return json({ error: "A research query is required" }, 400);
      const results = await fetchResearch(query);
      return json({ mode: "query", query, results });
    } catch (error) {
      return json({ error: error.message || "Research lookup failed" }, 502);
    }
  }

  if (request.method === "POST" && (route === "run" || route === "research/run")) {
    let payload = {};
    try {
      payload = await request.json();
    } catch {
      // An empty body is fine for a manual run request.
    }
    try {
      const inputs = researchInputs(payload);
      if (route === "research/run" && !inputs.research_url && !inputs.research_query) {
        return json({ error: "Enter a research topic or article URL" }, 400);
      }
      const runUrl = await dispatchWorkflow(inputs);
      const jobId = `job-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
      await store.setJSON(`jobs/${jobId}`, {
        id: jobId,
        type: typeof payload.type === "string" ? payload.type : "daily",
        focus: inputs.focus,
        research_query: inputs.research_query,
        research_url: inputs.research_url,
        created_at: new Date().toISOString(),
        status: "dispatched",
        run_url: runUrl,
      });
      return json({ job_id: jobId, status: "dispatched", run_url: runUrl });
    } catch (error) {
      return json({ error: error.message || "Dispatch failed" }, error.status || 500);
    }
  }

  if (request.method === "POST" && route === "youtube") {
    let payload = {};
    try {
      payload = await request.json();
    } catch {
      // An empty body is fine for the latest edition.
    }
    const repo = process.env.GITHUB_REPO || "Jaywinner/uk-now-cloud-newsroom";
    const ghToken = process.env.GITHUB_TOKEN || "";
    if (!ghToken) {
      return json({ error: "GITHUB_TOKEN is not configured in Netlify" }, 500);
    }
    const workflow = process.env.GITHUB_WORKFLOW || "daily.yml";
    const inputs = {
      upload_video_url: typeof payload.video_url === "string" ? payload.video_url : "",
      upload_format: payload.format === "vertical" ? "vertical" : "landscape",
      upload_title: typeof payload.title === "string" ? payload.title.slice(0, 100) : "",
      upload_privacy: ["private", "unlisted", "public"].includes(payload.privacy)
        ? payload.privacy
        : "private",
      upload_metadata_url:
        typeof payload.metadata_url === "string" ? payload.metadata_url.slice(0, 1000) : "",
    };
    const response = await fetch(
      `https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`,
      {
        method: "POST",
        headers: {
          Authorization: `Bearer ${ghToken}`,
          Accept: "application/vnd.github+json",
          "Content-Type": "application/json",
          "X-GitHub-Api-Version": "2022-11-28",
        },
        body: JSON.stringify({ ref: "main", inputs }),
      },
    );
    if (!response.ok) {
      return json(
        { error: `GitHub dispatch failed: ${response.status} ${await response.text()}` },
        502,
      );
    }
    return json({ ok: true, queued: true, inputs });
  }

  return json({ error: "Not found" }, 404);
};
