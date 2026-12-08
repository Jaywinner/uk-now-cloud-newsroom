import { getStore } from "@netlify/blobs";
import { timingSafeEqual } from "node:crypto";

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

  if (request.method === "POST" && route === "run") {
    let payload = {};
    try {
      payload = await request.json();
    } catch {
      // An empty body is fine for a manual run request.
    }
    const jobId = `job-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    await store.setJSON(`jobs/${jobId}`, {
      id: jobId,
      type: typeof payload.type === "string" ? payload.type : "daily",
      focus: typeof payload.focus === "string" ? payload.focus : "",
      created_at: new Date().toISOString(),
      status: "queued",
    });
    return json({ job_id: jobId, status: "queued" });
  }

  return json({ error: "Not found" }, 404);
};
