const $ = (id) => document.getElementById(id);
const CONFIG = window.UKNOW_CONFIG || {};
const API = String(CONFIG.API_BASE || "").replace(/\/$/, "");
const MODE = CONFIG.MODE || (API ? "worker" : "github");
const REPO = String(CONFIG.REPO || "").replace(/^\/|\/$/g, "");
const BRANCH = CONFIG.BRANCH || "main";
const WORKFLOW = CONFIG.WORKFLOW || "daily.yml";
const DATA_BASE =
  String(CONFIG.DATA_BASE || "").replace(/\/$/, "") ||
  `https://raw.githubusercontent.com/${REPO}/${BRANCH}/frontend/data`;
let token = sessionStorage.getItem("uknow_token") || "";
const videoIndex = new Map();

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
  const raw = String(value || "").trim();
  if (!raw) return "#";
  try {
    const url = new URL(raw, location.href);
    return url.protocol === "http:" || url.protocol === "https:" ? url.href : "#";
  } catch {
    return "#";
  }
}

function dataUrl(path) {
  if (MODE === "netlify") return `${DATA_BASE}/${path}?v=${Date.now()}`;
  return new URL(path, location.href).href;
}

async function fetchJson(path) {
  const response = await fetch(dataUrl(path), {cache: "no-store"});
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

function setConnection(text, ok) {
  const el = $("connection");
  el.textContent = text;
  el.style.color = ok ? "var(--green)" : "";
}

function showLogin() {
  $("login").hidden = false;
  $("app").hidden = true;
}

function showApp() {
  $("login").hidden = true;
  $("app").hidden = false;
}

function setModeUi() {
  const github = MODE === "github";
  $("logoutBtn").hidden = github;
  $("createPanel").hidden = github;
  $("runPanel").hidden = !github;
  $("approvalHint").hidden = !github;
  $("githubLinks").hidden = false;
  $("runLink").href = `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`;
  $("workflowLink").href = `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`;
  $("issuesLink").href = `https://github.com/${REPO}/issues`;
  $("repoLink").href = `https://github.com/${REPO}`;
  $("archiveLink").href = `https://github.com/${REPO}/releases/tag/archive`;
  if (github) setConnection("● GitHub Pages", true);
}

function issueUrl(video, decision) {
  const verb = decision === "approved" ? "Approve" : "Reject";
  const title = `${verb} ${video.id}`;
  const body = `Decision: ${decision}\nVideo: ${video.id}\n\nNote: `;
  return `https://github.com/${REPO}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
}

function videoPreview(media) {
  return media === "#"
    ? ""
    : `<video class="preview" controls playsinline preload="metadata" src="${esc(media)}"></video>`;
}

function youtubeLink(video) {
  const id = String(video.youtube_id || "").trim();
  const privacy = String(video.youtube_privacy || "").toLowerCase();
  const watch = safeUrl(video.youtube_url);
  if (privacy === "private" && id) {
    return {
      href: `https://studio.youtube.com/video/${encodeURIComponent(id)}/edit`,
      label: "YouTube Studio",
    };
  }
  return watch === "#" ? null : {href: watch, label: "YouTube"};
}

function playlistLink(video) {
  const href = safeUrl(video.youtube_playlist_url || "");
  if (href === "#") return "";
  return `<a class="download" href="${esc(href)}" target="_blank" rel="noopener noreferrer">Daily playlist</a>`;
}

async function loadGithub() {
  $("videos").innerHTML = "<p class='muted'>Loading newsroom…</p>";
  $("history").innerHTML = "<p class='muted'>Loading history…</p>";
  $("stories").innerHTML = "<p class='muted'>Loading stories…</p>";
  try {
    const [stories, videos, history, feedback] = await Promise.all([
      fetchJson("data/stories.json"),
      fetchJson("data/videos.json"),
      fetchJson("data/video-history.json"),
      fetchJson("data/feedback.json"),
    ]);
    renderDashboard(
      Array.isArray(stories) ? stories : [],
      Array.isArray(videos) ? videos : [],
      Array.isArray(history) ? history : [],
      Array.isArray(feedback) ? feedback : [],
    );
    setConnection("● GitHub Pages", true);
  } catch (error) {
    setConnection("● Data unavailable", false);
    $("videos").innerHTML = `<p class="error">Could not load dashboard data: ${esc(error.message)}</p>`;
    $("history").innerHTML = `<p class="error">Could not load history: ${esc(error.message)}</p>`;
    $("stories").innerHTML = "";
  }
}

async function loadNetlify() {
  const [stories, videos, history, feedback, decisionData] = await Promise.all([
    fetchJson("stories.json"),
    fetchJson("videos.json"),
    fetchJson("video-history.json"),
    fetchJson("feedback.json"),
    request("/api/decisions"),
  ]);
  const decisions = decisionData.decisions || {};
  const merged = (Array.isArray(videos) ? videos : []).map((video) => ({
    ...video,
    ...(decisions[video.id] || {}),
  }));
  renderDashboard(
    Array.isArray(stories) ? stories : [],
    merged,
    Array.isArray(history) ? history : [],
    Array.isArray(feedback) ? feedback : [],
  );
}

async function request(path, opts = {}) {
  const base = MODE === "netlify" ? "" : API;
  if (!base && MODE !== "netlify") throw new Error("Set API_BASE in frontend/config.js");
  const response = await fetch(base + path, {
    ...opts,
    headers: {Authorization: "Bearer " + token, ...(opts.headers || {})},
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

async function loadWorker() {
  const [videos, stories, history, feedback] = await Promise.all([
    request("/api/videos"),
    request("/api/stories"),
    fetchJson("data/video-history.json"),
    fetchJson("data/feedback.json"),
  ]);
  renderDashboard(
    stories.stories || [],
    videos.videos || [],
    Array.isArray(history) ? history : [],
    Array.isArray(feedback) ? feedback : [],
  );
}

async function reload() {
  if (MODE === "netlify") return loadNetlify();
  return loadWorker();
}

function renderDashboard(stories, videos, history = [], feedback = []) {
  $("storyCount").textContent = stories.length;
  $("videoCount").textContent = history.length;
  $("pendingCount").textContent = videos.filter((v) => v.status === "pending").length;
  videoIndex.clear();
  [...videos, ...history].forEach((video) => {
    if (video && video.id) videoIndex.set(String(video.id), video);
  });
  renderVideos(videos);
  renderHistory(history);
  renderFeedback(feedback);
  renderStories(stories);
}

function renderFeedback(items) {
  const container = $("feedback");
  if (!container) return;
  if (!items.length) {
    container.innerHTML =
      "<p class='muted'>No rejection notes yet. Reject a video with a reason to start the feedback loop.</p>";
    return;
  }
  container.innerHTML = items
    .map(
      (item) => `<article class="item feedback-item">
        <p>${esc(item.reason)}</p>
        <p class="muted small">${esc(item.video_id || "")}${item.decided_at ? " · " + esc(item.decided_at) : ""}</p>
      </article>`,
    )
    .join("");
}

function youtubeUploadButton(video) {
  const media = safeUrl(video.media_url);
  if (media === "#") return "";
  const format = String(video.format || "landscape").toLowerCase();
  return `<button class="download" data-youtube="${esc(video.id)}" data-format="${esc(format)}">Upload to YouTube</button>`;
}

function renderVideos(items) {
  const container = $("videos");
  if (!items.length) {
    container.innerHTML =
      MODE === "github"
        ? `<p class='muted'>No edition yet. <a href="https://github.com/${esc(REPO)}/actions/workflows/${esc(WORKFLOW)}" target="_blank" rel="noopener noreferrer">Run the daily workflow</a> to produce one.</p>`
        : "<p class='muted'>No videos yet. Start a production run above.</p>";
    return;
  }

  container.innerHTML = items
    .map((video) => {
      const media = safeUrl(video.media_url);
      const status = esc(video.status || "pending");
      const openVideo =
        media !== "#"
          ? `<a class="download" href="${esc(media)}" target="_blank" rel="noopener noreferrer">Open video</a>`
          : "";
      const yt = youtubeLink(video);
      const openYouTube = yt
        ? `<a class="download" href="${esc(yt.href)}" target="_blank" rel="noopener noreferrer">${esc(yt.label)}</a>`
        : "";
      const playlist = playlistLink(video);
      const upload = youtubeUploadButton(video);
      const actions =
        MODE === "github"
          ? `${openVideo}${openYouTube}${playlist}${upload}${
              video.status === "pending"
                ? `<a class="approve" href="${esc(issueUrl(video, "approved"))}" target="_blank" rel="noopener noreferrer">Approve</a><a class="reject" href="${esc(issueUrl(video, "rejected"))}" target="_blank" rel="noopener noreferrer">Reject</a>`
                : ""
            }`
          : `${openVideo}${openYouTube}${playlist}${upload}${
              video.status === "pending"
                ? `<button class="approve" data-approve="${esc(video.id)}">Approve</button><button class="reject" data-reject="${esc(video.id)}">Reject</button>`
                : ""
            }`;

      return `<article class="item">
        <div class="item-top"><span class="tag ${status}">${status}</span><span class="muted small">${esc(video.format || "video")}</span></div>
        <h3>${esc(video.title)}</h3>
        <p>${esc(video.created_at || "")}</p>
        ${video.source_summary ? `<p>${esc(video.source_summary)}</p>` : ""}
        ${videoPreview(media)}
        <div class="actions">${actions}</div>
      </article>`;
    })
    .join("");

  if (MODE !== "github") {
    container.querySelectorAll("[data-approve]").forEach((button) => {
      button.onclick = () => approveVideo(button.dataset.approve);
    });
    container.querySelectorAll("[data-reject]").forEach((button) => {
      button.onclick = () => rejectVideo(button.dataset.reject);
    });
  }
  container.querySelectorAll("[data-youtube]").forEach((button) => {
    button.onclick = () => uploadToYouTube(button.dataset.youtube, button.dataset.format);
  });
}

function renderHistory(items) {
  const container = $("history");
  if (!container) return;
  if (!items.length) {
    container.innerHTML =
      "<p class='muted'>No archived editions yet. The next workflow run will start the history.</p>";
    return;
  }
  const visible = items.slice(0, 100);
  container.innerHTML =
    visible
      .map((video) => {
        const media = safeUrl(video.media_url);
        const yt = youtubeLink(video);
        const status = esc(video.status || "pending");
        const openVideo =
          media !== "#"
            ? `<a class="download" href="${esc(media)}" target="_blank" rel="noopener noreferrer">Open video</a>`
            : "";
        const openYouTube = yt
          ? `<a class="download" href="${esc(yt.href)}" target="_blank" rel="noopener noreferrer">${esc(yt.label)}</a>`
          : "";
        const playlist = playlistLink(video);
        const watch =
          media !== "#"
            ? `<button class="download" data-watch="${esc(video.id)}">Watch</button>`
            : "";
        const upload = youtubeUploadButton(video);
        return `<article class="item">
          <div class="item-top"><span class="tag ${status}">${status}</span><span class="muted small">${esc(video.format || "video")}</span></div>
          <h3>${esc(video.title)}</h3>
          <p>${esc(video.created_at || "")}</p>
          <div class="actions">${watch}${openVideo}${openYouTube}${playlist}${upload}</div>
        </article>`;
      })
      .join("") +
    (items.length > visible.length
      ? `<p class="muted small">Showing the latest ${visible.length} of ${items.length} editions. Open the GitHub archive for the rest.</p>`
      : "");
  container.querySelectorAll("[data-watch]").forEach((button) => {
    button.onclick = () => {
      const video = videoIndex.get(String(button.dataset.watch));
      if (video) openWatch(video);
    };
  });
  container.querySelectorAll("[data-youtube]").forEach((button) => {
    button.onclick = () => uploadToYouTube(button.dataset.youtube, button.dataset.format);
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
          <p>${esc(story.category || "UK News")} · ${esc(story.source || "Source")} · ${esc(story.published_at || "")}</p>
          ${story.summary ? `<p>${esc(story.summary)}</p>` : ""}
          ${href !== "#" ? `<a class="download" href="${esc(href)}" target="_blank" rel="noopener noreferrer">Open source</a>` : ""}
        </article>`;
      })
      .join("") || "<p class='muted'>No stories collected yet.</p>";
}

function openWatch(video) {
  const dialog = $("watchDialog");
  const player = $("watchPlayer");
  if (!dialog || !player) return;
  const media = safeUrl(video.media_url);
  if (media === "#") return;
  $("watchTitle").textContent = video.title || "Watch edition";
  player.src = media;
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
  player.play().catch(() => {});
}

function closeWatch() {
  const dialog = $("watchDialog");
  const player = $("watchPlayer");
  if (player) {
    player.pause();
    player.removeAttribute("src");
    player.load();
  }
  if (dialog) dialog.close();
}

async function uploadToYouTube(videoId, format) {
  const video = videoIndex.get(String(videoId));
  if (!video) return;
  const media = safeUrl(video.media_url);
  if (media === "#") return;
  const privacy = $("youtubePrivacy")?.value || "private";
  const fmt = format === "vertical" ? "vertical" : "landscape";
  if (MODE === "github") {
    window.open(
      `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`,
      "_blank",
      "noopener,noreferrer",
    );
    return;
  }
  if (!confirm(`Upload ${fmt} to YouTube as ${privacy}?`)) return;
  try {
    await request("/api/youtube", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({video_url: media, format: fmt, title: video.title || "", privacy}),
    });
    const message = $("youtubeMessage");
    if (message) message.textContent = `YouTube upload queued as ${privacy}. The dashboard updates when it finishes.`;
    else alert("YouTube upload queued.");
  } catch (error) {
    handleError(error);
  }
}

async function uploadLatest(format) {
  const fmt = format === "vertical" ? "vertical" : "landscape";
  const privacy = $("youtubePrivacy")?.value || "private";
  if (MODE === "github") {
    window.open(
      `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`,
      "_blank",
      "noopener,noreferrer",
    );
    return;
  }
  try {
    await request("/api/youtube", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({format: fmt, privacy}),
    });
    $("youtubeMessage").textContent = `Latest ${fmt} upload queued as ${privacy}.`;
  } catch (error) {
    handleError(error);
  }
}

async function approveVideo(videoId) {
  if (!confirm("Approve this video? Approval does not automatically publish it.")) return;
  try {
    await request("/api/approve", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: videoId, decision: "approved"}),
    });
    await reload();
  } catch (error) {
    handleError(error);
  }
}

async function rejectVideo(videoId) {
  const note = prompt("Reason for rejection (optional):") || "";
  try {
    await request("/api/approve", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: videoId, decision: "rejected", note}),
    });
    await reload();
  } catch (error) {
    handleError(error);
  }
}

function handleError(error) {
  if (error.status === 401) signOut(error.message);
  else alert(error.message);
}

async function connect() {
  if (MODE === "github") return;
  const candidate = $("token").value.trim();
  $("loginError").textContent = "";
  if (!candidate) {
    $("loginError").textContent = "Enter your newsroom token.";
    return;
  }
  token = candidate;
  try {
    await reload();
    sessionStorage.setItem("uknow_token", token);
    showApp();
    setConnection(MODE === "netlify" ? "● Netlify" : "● Connected", true);
  } catch (error) {
    signOut(error.message);
  }
}

function signOut(message = "") {
  sessionStorage.removeItem("uknow_token");
  token = "";
  setConnection("● Disconnected", false);
  showLogin();
  $("loginError").textContent = message;
}

async function startRun() {
  if (MODE === "github") return;
  try {
    $("runBtn").disabled = true;
    $("runMessage").textContent = "Queueing production…";
    const result = await request("/api/run", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({type: $("productionType").value, focus: $("focus").value}),
    });
    $("runMessage").textContent =
      "Production queued. Job: " +
      result.job_id +
      " · Run the GitHub Actions workflow to render it.";
  } catch (error) {
    if (error.status === 401) signOut(error.message);
    else $("runMessage").textContent = error.message;
  } finally {
    $("runBtn").disabled = false;
  }
}

function init() {
  setModeUi();
  $("loginBtn").onclick = connect;
  $("token").addEventListener("keydown", (event) => {
    if (event.key === "Enter") connect();
  });
  $("refreshBtn").onclick = () => {
    if (MODE === "github") loadGithub();
    else reload().catch(handleError);
  };
  $("logoutBtn").onclick = () => signOut("");
  $("runBtn").onclick = startRun;
  $("uploadLandscapeBtn").onclick = () => uploadLatest("landscape");
  $("uploadVerticalBtn").onclick = () => uploadLatest("vertical");
  $("watchClose").onclick = closeWatch;
  $("watchDialog").addEventListener("close", () => {
    const player = $("watchPlayer");
    if (player) {
      player.pause();
      player.removeAttribute("src");
      player.load();
    }
  });

  if (MODE === "github") {
    showApp();
    loadGithub();
  } else if (token) {
    $("token").value = token;
    connect();
  } else {
    showLogin();
    setConnection("● Disconnected", false);
  }
}

init();
