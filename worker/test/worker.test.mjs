import assert from "node:assert/strict";
import test from "node:test";

import worker from "../src/index.js";

const BASE = "https://api.test";

function makeDB() {
  const stories = new Map();
  const videos = new Map();
  const jobs = [];
  const approvals = [];
  let tick = 0;
  const now = () => new Date(Date.UTC(2026, 0, 1, 0, 0, tick++)).toISOString();

  return {
    _stories: stories,
    _videos: videos,
    _jobs: jobs,
    _approvals: approvals,
    prepare(sql) {
      const run = async (args) => {
        if (sql.startsWith("INSERT OR IGNORE INTO stories")) {
          const [id, title, source, url, summary, published_at] = args;
          if ([...stories.values()].some((s) => s.url === url)) {
            return {success: true, meta: {changes: 0}};
          }
          stories.set(id, {id, title, source, url, summary, published_at, collected_at: now()});
          return {success: true, meta: {changes: 1}};
        }
        if (sql.startsWith("INSERT INTO jobs")) {
          const [id, type, focus] = args;
          jobs.push({id, type, focus, status: "queued", created_at: now()});
          return {success: true};
        }
        if (sql.startsWith("UPDATE videos SET status")) {
          const [status, id] = args;
          const video = videos.get(id);
          if (video) video.status = status;
          return {success: true, meta: {changes: video ? 1 : 0}};
        }
        if (sql.startsWith("INSERT INTO approvals")) {
          const [video_id, decision, note] = args;
          approvals.push({id: approvals.length + 1, video_id, decision, note, created_at: now()});
          return {success: true};
        }
        if (sql.startsWith("INSERT OR REPLACE INTO videos")) {
          const [id, title, format, object_key, source_summary] = args;
          videos.set(id, {
            id,
            title,
            format,
            status: "pending",
            object_key,
            source_summary,
            created_at: now(),
          });
          return {success: true};
        }
        throw new Error("Unhandled run SQL: " + sql);
      };

      const all = async () => {
        if (sql.startsWith("SELECT * FROM stories")) {
          return {results: [...stories.values()].reverse()};
        }
        if (sql.startsWith("SELECT * FROM videos")) {
          return {results: [...videos.values()].reverse()};
        }
        throw new Error("Unhandled all SQL: " + sql);
      };

      return {
        bind(...args) {
          return {run: () => run(args), all: () => all()};
        },
        run: () => run([]),
        all: () => all(),
      };
    },
  };
}

function makeMedia() {
  const objects = new Map();
  return {
    _objects: objects,
    async put(key, body, options = {}) {
      const buffer =
        body instanceof ReadableStream
          ? Buffer.from(await new Response(body).arrayBuffer())
          : Buffer.from(body);
      objects.set(key, {body: buffer, httpMetadata: options.httpMetadata || {}});
    },
    async get(key) {
      const object = objects.get(key);
      if (!object) return null;
      return {body: object.body, httpMetadata: object.httpMetadata};
    },
  };
}

function makeEnv() {
  return {ADMIN_TOKEN: "test-token", DB: makeDB(), MEDIA: makeMedia()};
}

function call(env, path, {method = "GET", token = "test-token", body, headers = {}} = {}) {
  const requestHeaders = new Headers(headers);
  if (token) requestHeaders.set("authorization", "Bearer " + token);
  return worker.fetch(new Request(BASE + path, {method, headers: requestHeaders, body}), env);
}

const jsonBody = (value) => ({
  headers: {"content-type": "application/json"},
  body: JSON.stringify(value),
});

test("OPTIONS preflight is public", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/health", {method: "OPTIONS", token: ""});
  assert.equal(response.status, 204);
  assert.equal(response.headers.get("access-control-allow-origin"), "*");
});

test("requests without the admin token are rejected", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/health", {token: ""});
  assert.equal(response.status, 401);
});

test("health returns the app name when authenticated", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/health");
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {ok: true, app: "UK NOW"});
});

test("stories are ingested once and listed newest first", async () => {
  const env = makeEnv();
  const stories = [
    {
      id: "s1",
      title: "Story one",
      source: "BBC News",
      url: "https://example.com/one",
      summary: "First",
      published_at: "2026-01-01",
    },
    {
      id: "s2",
      title: "Story two",
      source: "Sky News",
      url: "https://example.com/two",
      summary: "Second",
      published_at: "2026-01-02",
    },
  ];

  let response = await call(env, "/api/stories/ingest", {
    method: "POST",
    ...jsonBody({stories}),
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {ok: true, received: 2});

  await call(env, "/api/stories/ingest", {method: "POST", ...jsonBody({stories})});
  response = await call(env, "/api/stories");
  const data = await response.json();
  assert.equal(data.stories.length, 2);
  assert.equal(data.stories[0].id, "s2");
});

test("invalid ingest payloads are rejected", async () => {
  const env = makeEnv();
  let response = await call(env, "/api/stories/ingest", {method: "POST", ...jsonBody({})});
  assert.equal(response.status, 400);
  response = await call(env, "/api/stories/ingest", {
    method: "POST",
    headers: {"content-type": "application/json"},
    body: "{not json",
  });
  assert.equal(response.status, 400);
});

test("production jobs are recorded", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/run", {
    method: "POST",
    ...jsonBody({type: "manual", focus: "economy"}),
  });
  assert.equal(response.status, 202);
  const data = await response.json();
  assert.ok(data.job_id);
  assert.equal(env.DB._jobs.length, 1);
  assert.equal(env.DB._jobs[0].focus, "economy");
});

test("upload stores the video, lists it and approval updates status", async () => {
  const env = makeEnv();
  let response = await call(env, "/api/upload?id=vid-1&title=Test%20Video&format=vertical", {
    method: "POST",
    body: Buffer.from("fake mp4 bytes"),
    headers: {"content-type": "video/mp4"},
  });
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), {
    ok: true,
    id: "vid-1",
    object_key: "videos/vid-1.mp4",
  });

  response = await call(env, "/api/videos");
  const listed = await response.json();
  assert.equal(listed.videos.length, 1);
  assert.equal(listed.videos[0].status, "pending");
  assert.equal(listed.videos[0].format, "vertical");
  assert.match(listed.videos[0].media_url, /\/media\/videos%2Fvid-1\.mp4$/);

  response = await call(env, "/api/approve", {
    method: "POST",
    ...jsonBody({id: "vid-1", decision: "approved", note: "Looks good"}),
  });
  assert.equal(response.status, 200);
  assert.equal(env.DB._videos.get("vid-1").status, "approved");
  assert.equal(env.DB._approvals.length, 1);

  const videos = await (await call(env, "/api/videos")).json();
  assert.equal(videos.videos[0].status, "approved");
});

test("upload validates the id, format and body", async () => {
  const env = makeEnv();
  let response = await call(env, "/api/upload?id=../evil", {
    method: "POST",
    body: Buffer.from("x"),
  });
  assert.equal(response.status, 400);

  response = await call(env, "/api/upload?id=vid-2", {method: "POST"});
  assert.equal(response.status, 400);

  response = await call(env, "/api/upload?id=vid-3&format=square", {
    method: "POST",
    body: Buffer.from("x"),
  });
  assert.equal(response.status, 200);
  assert.equal(env.DB._videos.get("vid-3").format, "landscape");
});

test("approval decisions are validated", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/approve", {
    method: "POST",
    ...jsonBody({id: "vid-1", decision: "maybe"}),
  });
  assert.equal(response.status, 400);
});

test("media is served publicly and missing or malformed keys return an error", async () => {
  const env = makeEnv();
  await call(env, "/api/upload?id=vid-1", {method: "POST", body: Buffer.from("fake mp4 bytes")});

  let response = await worker.fetch(
    new Request(BASE + "/media/" + encodeURIComponent("videos/vid-1.mp4")),
    env,
  );
  assert.equal(response.status, 200);
  assert.equal(response.headers.get("content-type"), "video/mp4");
  assert.equal(await response.text(), "fake mp4 bytes");

  response = await worker.fetch(new Request(BASE + "/media/videos%2Fmissing.mp4"), env);
  assert.equal(response.status, 404);

  response = await worker.fetch(new Request(BASE + "/media/%E0%A4%A"), env);
  assert.equal(response.status, 400);
});

test("unknown routes return 404", async () => {
  const env = makeEnv();
  const response = await call(env, "/api/nope");
  assert.equal(response.status, 404);
});
