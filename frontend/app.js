const $ = (id) => document.getElementById(id);
const API = (window.UKNOW_CONFIG?.API_BASE || "").replace(/\/$/, "");
let token = sessionStorage.getItem("uknow_token") || "";

class HttpError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

function esc(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]),
  );
}

function safeUrl(value) {
  try {
    const url = new URL(String(value || ""), location.href);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : "#";
  } catch {
    return "#";
  }
}

function showApp(on) {
  $("login").hidden = on;
  $("app").hidden = !on;
}

function setConnection(connected) {
  const el = $("connection");
  el.textContent = connected ? "● Connected" : "● Disconnected";
  el.style.color = connected ? "var(--green)" : "";
}

function signOut(message = "") {
  sessionStorage.removeItem("uknow_token");
  token = "";
  setConnection(false);
  showApp(false);
  $("loginError").textContent = message;
}

async function request(path, opts = {}) {
  if (!API) throw new Error("Set API_BASE in frontend/config.js");
  const response = await fetch(API + path, {
    ...opts,
    headers: { Authorization: "Bearer " + token, ...(opts.headers || {}) },
  });
  if (!response.ok) {
    const raw = await response.text().catch(() => "");
    let message = raw;
    try {
      const parsed = JSON.parse(raw);
      message = parsed.error || parsed.detail || raw;
    } catch {
      // Response was not JSON.
    }
    if (response.status === 401) {
      throw new HttpError("Session expired or invalid token. Please sign in again.", 401);
    }
    throw new HttpError(message || `Request failed (${response.status})`, response.status);
  }
  return response.headers.get("content-type")?.includes("application/json")
    ? response.json()
    : response;
}

async function load() {
  const [videos, stories] = await Promise.all([request("/api/videos"), request("/api/stories")]);
  renderVideos(videos.videos || []);
  renderStories(stories.stories || []);
  $("videoCount").textContent = (videos.videos || []).length;
  $("pendingCount").textContent = (videos.videos || []).filter((v) => v.status === "pending").length;
  $("storyCount").textContent = (stories.stories || []).length;
}

function renderVideos(items) {
  const container = $("videos");
  container.innerHTML = items.length
    ? items
        .map((video) => {
          const media = safeUrl(video.media_url);
          return `<article class="item">
            <div class="item-top"><span class="tag ${esc(video.status)}">${esc(video.status)}</span><span class="muted small">${esc(video.format || "video")}</span></div>
            <h3>${esc(video.title)}</h3>
            <p>${esc(video.created_at || "")}</p>
            ${video.source_summary ? `<p>${esc(video.source_summary)}</p>` : ""}
            <div class="actions">
              ${media !== "#" ? `<a class="download" href="${esc(media)}" target="_blank" rel="noopener noreferrer">Preview / download</a>` : ""}
              ${video.status === "pending" ? `<button class="approve" data-approve="${esc(video.id)}">Approve</button><button class="reject" data-reject="${esc(video.id)}">Reject</button>` : ""}
            </div>
          </article>`;
        })
        .join("")
    : "<p class='muted'>No videos yet. Start a production run above.</p>";

  container.querySelectorAll("[data-approve]").forEach((button) => {
    button.onclick = () => approveVideo(button.dataset.approve);
  });
  container.querySelectorAll("[data-reject]").forEach((button) => {
    button.onclick = () => rejectVideo(button.dataset.reject);
  });
}

function renderStories(items) {
  $("stories").innerHTML =
    items
      .slice(0, 12)
      .map((story) => {
        const href = safeUrl(story.url);
        return `<article class="item">
          <h3>${esc(story.title)}</h3>
          <p>${esc(story.source || "Source")} · ${esc(story.published_at || "")}</p>
          <p>${esc(story.summary || "")}</p>
          ${href !== "#" ? `<a class="download" href="${esc(href)}" target="_blank" rel="noopener noreferrer">Open source</a>` : ""}
        </article>`;
      })
      .join("") || "<p class='muted'>No stories collected yet.</p>";
}

async function approveVideo(videoId) {
  if (!confirm("Approve this video? Approval does not automatically publish it.")) return;
  try {
    await request("/api/approve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: videoId, decision: "approved" }),
    });
    await load();
  } catch (error) {
    handleError(error);
  }
}

async function rejectVideo(videoId) {
  const note = prompt("Reason for rejection (optional):") || "";
  try {
    await request("/api/approve", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id: videoId, decision: "rejected", note }),
    });
    await load();
  } catch (error) {
    handleError(error);
  }
}

function handleError(error) {
  if (error.status === 401) signOut(error.message);
  else alert(error.message);
}

async function connect() {
  const candidate = $("token").value.trim();
  $("loginError").textContent = "";
  if (!candidate) {
    $("loginError").textContent = "Enter your newsroom token.";
    return;
  }
  token = candidate;
  try {
    await load();
    sessionStorage.setItem("uknow_token", token);
    showApp(true);
    setConnection(true);
  } catch (error) {
    signOut(error.message);
  }
}

async function startRun() {
  try {
    $("runBtn").disabled = true;
    $("runMessage").textContent = "Queueing production…";
    const result = await request("/api/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ type: $("productionType").value, focus: $("focus").value }),
    });
    $("runMessage").textContent =
      "Production queued. Job: " +
      result.job_id +
      " · Trigger the GitHub Actions workflow if it does not start.";
  } catch (error) {
    if (error.status === 401) signOut(error.message);
    else $("runMessage").textContent = error.message;
  } finally {
    $("runBtn").disabled = false;
  }
}

$("loginBtn").onclick = connect;
$("token").addEventListener("keydown", (event) => {
  if (event.key === "Enter") connect();
});
$("refreshBtn").onclick = () => load().catch(handleError);
$("logoutBtn").onclick = () => signOut("");
$("runBtn").onclick = startRun;

if (token) {
  $("token").value = token;
  connect();
}
