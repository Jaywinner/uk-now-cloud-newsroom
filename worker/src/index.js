const CORS_HEADERS = {
  "access-control-allow-origin": "*",
  "access-control-allow-headers": "authorization,content-type",
  "access-control-allow-methods": "GET,POST,OPTIONS",
};

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), {
    status,
    headers: {"content-type": "application/json", ...CORS_HEADERS},
  });

const cors = () => new Response(null, {status: 204, headers: CORS_HEADERS});

const id = () => crypto.randomUUID();

async function readJson(req) {
  try {
    const value = await req.json();
    return value && typeof value === "object" ? value : null;
  } catch {
    return null;
  }
}

function sanitiseId(value) {
  return String(value || "").replace(/[^A-Za-z0-9._-]/g, "").slice(0, 80);
}

export default {
  async fetch(req, env) {
    if (req.method === "OPTIONS") return cors();
    const url = new URL(req.url);
    const path = url.pathname;

    if (path.startsWith("/media/") && req.method === "GET") {
      let key;
      try {
        key = decodeURIComponent(path.slice(7));
      } catch {
        return new Response("Bad request", {status: 400});
      }
      if (!key) return new Response("Not found", {status: 404});
      try {
        const object = await env.MEDIA.get(key);
        if (!object) return new Response("Not found", {status: 404});
        return new Response(object.body, {
          headers: {
            "content-type": object.httpMetadata?.contentType || "video/mp4",
            "cache-control": "private, max-age=300",
            "content-disposition": "inline",
            ...CORS_HEADERS,
          },
        });
      } catch {
        return new Response("Server error", {status: 500});
      }
    }

    const auth = req.headers.get("authorization") || "";
    if (!env.ADMIN_TOKEN || auth !== "Bearer " + env.ADMIN_TOKEN) {
      return json({error: "Unauthorized"}, 401);
    }

    try {
      if (path === "/api/health") return json({ok: true, app: "UK NOW"});

      if (path === "/api/stories" && req.method === "GET") {
        const result = await env.DB.prepare(
          "SELECT * FROM stories ORDER BY collected_at DESC LIMIT 50",
        ).all();
        return json({stories: result.results});
      }

      if (path === "/api/stories/ingest" && req.method === "POST") {
        const body = await readJson(req);
        if (!body || !Array.isArray(body.stories)) return json({error: "Invalid stories payload"}, 400);
        const rows = body.stories.slice(0, 100);
        for (const story of rows) {
          if (!story || typeof story !== "object") continue;
          if (!story.id || !story.title || !story.url) continue;
          await env.DB.prepare(
            "INSERT OR IGNORE INTO stories(id,title,source,url,summary,published_at) VALUES(?,?,?,?,?,?)",
          )
            .bind(story.id, story.title, story.source || "", story.url, story.summary || "", story.published_at || "")
            .run();
        }
        return json({ok: true, received: rows.length});
      }

      if (path === "/api/videos" && req.method === "GET") {
        const result = await env.DB.prepare(
          "SELECT * FROM videos ORDER BY created_at DESC LIMIT 50",
        ).all();
        return json({
          videos: result.results.map((video) => ({
            ...video,
            media_url: video.object_key
              ? url.origin + "/media/" + encodeURIComponent(video.object_key)
              : null,
          })),
        });
      }

      if (path === "/api/run" && req.method === "POST") {
        const body = (await readJson(req)) || {};
        const job = id();
        await env.DB.prepare("INSERT INTO jobs(id,type,focus,status) VALUES(?,?,?,'queued')")
          .bind(job, body.type || "manual", body.focus || "")
          .run();
        return json(
          {
            job_id: job,
            status: "queued",
            message: "Job recorded. Trigger the GitHub Actions workflow to run the pipeline.",
          },
          202,
        );
      }

      if (path === "/api/approve" && req.method === "POST") {
        const body = await readJson(req);
        if (!body || !body.id || !["approved", "rejected"].includes(body.decision)) {
          return json({error: "Invalid approval"}, 400);
        }
        await env.DB.prepare("UPDATE videos SET status=? WHERE id=?")
          .bind(body.decision, body.id)
          .run();
        await env.DB.prepare("INSERT INTO approvals(video_id,decision,note) VALUES(?,?,?)")
          .bind(body.id, body.decision, body.note || "")
          .run();
        return json({ok: true});
      }

      if (path === "/api/upload" && req.method === "POST") {
        const rawId = url.searchParams.get("id") || "";
        const videoId = sanitiseId(rawId);
        const title = url.searchParams.get("title") || "UK NOW News";
        const requestedFormat = url.searchParams.get("format");
        const format = ["landscape", "vertical"].includes(requestedFormat) ? requestedFormat : "landscape";
        if (!videoId || videoId !== rawId) return json({error: "Missing or invalid video id"}, 400);
        if (!req.body || req.headers.get("content-length") === "0") {
          return json({error: "Missing video body"}, 400);
        }
        const key = `videos/${videoId}.mp4`;
        await env.MEDIA.put(key, req.body, {httpMetadata: {contentType: "video/mp4"}});
        await env.DB.prepare(
          "INSERT OR REPLACE INTO videos(id,title,format,status,object_key,source_summary) VALUES(?,?,?,'pending',?,?)",
        )
          .bind(
            videoId,
            title,
            format,
            key,
            "AI-generated draft; review sources and footage before publication.",
          )
          .run();
        return json({ok: true, id: videoId, object_key: key});
      }

      return json({error: "Not found"}, 404);
    } catch (error) {
      return json({error: "Server error", detail: error.message}, 500);
    }
  },
};
