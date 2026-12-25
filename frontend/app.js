const $ = (id) => document.getElementById(id);
const CONFIG = window.UKNOW_CONFIG || {};
const QUERY = new URLSearchParams(location.search);
const API = String(QUERY.get("api") || CONFIG.API_BASE || "").replace(/\/$/, "");
const MODE = QUERY.get("mode") || CONFIG.MODE || (API ? "worker" : "github");
const REPO = String(CONFIG.REPO || "").replace(/^\/|\/$/g, "");
const BRANCH = CONFIG.BRANCH || "main";
const WORKFLOW = CONFIG.WORKFLOW || "daily.yml";
const DATA_BASE =
  QUERY.get("data") ||
  String(CONFIG.DATA_BASE || "").replace(/\/$/, "") ||
  (MODE === "render" ? `https://raw.githubusercontent.com/${REPO}/${BRANCH}/frontend/data` : "");
let token = sessionStorage.getItem("uknow_token") || "";

const state = {
  stories: [],
  videos: [],
  history: [],
  feedback: [],
  filter: "all",
  historyQuery: "",
  historyLimit: 12,
  decisions: {},
  growth: null,
  report: null,
  research: {
    results: [],
    selected: null,
    loading: false,
    picks: [],
    picking: false,
    pickMeta: null,
    range: null,
    verification: null,
  },
};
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
  if (MODE === "render") {
    return `${DATA_BASE}/${path}?v=${Date.now()}`;
  }
  return new URL(path, location.href).href;
}

async function fetchJson(path) {
  const response = await fetch(dataUrl(path), {cache: "no-store"});
  if (!response.ok) throw new Error(`${path} returned ${response.status}`);
  return response.json();
}

async function fetchOptionalJson(path) {
  try {
    return await fetchJson(path);
  } catch {
    return null;
  }
}

async function request(path, opts = {}) {
  const base = MODE === "render" ? "" : API;
  if (!base && MODE !== "render") {
    throw new Error("Set API_BASE in frontend/config.js");
  }
  const response = await fetch(base + path, {
    ...opts,
    cache: "no-store",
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

function setConnection(label, tone = "idle") {
  const el = $("connection");
  if (!el) return;
  el.classList.remove("is-live", "is-error");
  if (tone === "live") el.classList.add("is-live");
  if (tone === "error") el.classList.add("is-error");
  const text = el.querySelector(".connection-text");
  if (text) text.textContent = label;
  else el.textContent = label;
}

function updateGreeting() {
  const el = $("heroGreeting");
  if (!el) return;
  const hour = new Date().getHours();
  el.textContent = hour < 12 ? "Good morning" : hour < 18 ? "Good afternoon" : "Good evening";
}

function showLogin() {
  const login = $("login");
  const app = $("app");
  if (login) login.hidden = false;
  if (app) app.hidden = true;
  document.body.classList.add("auth-mode");
  if ($("logoutBtn")) $("logoutBtn").hidden = true;
}

function showApp() {
  const login = $("login");
  const app = $("app");
  if (login) login.hidden = true;
  if (app) app.hidden = false;
  document.body.classList.remove("auth-mode");
  if ($("logoutBtn")) $("logoutBtn").hidden = MODE === "github";
  updateGreeting();
}

function setModeUi() {
  const github = MODE === "github";
  $("logoutBtn").hidden = github;
  $("createPanel").hidden = github;
  $("researchPanel").hidden = github;
  $("runPanel").hidden = !github;
  $("approvalHint").hidden = !github;
  $("githubLinks").hidden = false;
  if ($("heroCreate")) $("heroCreate").hidden = github;
  const workflowUrl = `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`;
  $("runLink").href = workflowUrl;
  $("workflowLink").href = workflowUrl;
  $("issuesLink").href = `https://github.com/${REPO}/issues`;
  $("repoLink").href = `https://github.com/${REPO}`;
  $("archiveLink").href = `https://github.com/${REPO}/releases/tag/archive`;
  setConnection(github ? "GitHub Pages" : "Private desk", github ? "live" : "idle");
}

function issueUrl(video, decision) {
  const verb = decision === "approved" ? "Approve" : "Reject";
  const title = `${verb} ${video.id}`;
  const body = `Decision: ${decision}\nVideo: ${video.id}\n\nNote: `;
  return `https://github.com/${REPO}/issues/new?title=${encodeURIComponent(title)}&body=${encodeURIComponent(body)}`;
}

function statusClass(status) {
  const value = String(status || "").toLowerCase();
  return ["pending", "approved", "rejected"].includes(value) ? value : "unknown";
}

function formatLabel(format) {
  const value = String(format || "").toLowerCase();
  if (value === "vertical") return "Short";
  if (value === "landscape") return "Landscape";
  return value ? value[0].toUpperCase() + value.slice(1) : "Video";
}

function formatDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value || "";
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  }).format(date);
}

function shortDate(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "Undated";
  return new Intl.DateTimeFormat("en-GB", {day: "numeric", month: "short"}).format(date);
}

function timeLabel(value) {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "";
  return new Intl.DateTimeFormat("en-GB", {hour: "2-digit", minute: "2-digit"}).format(date);
}

function editionCode(video) {
  const id = String(video.id || "");
  const match = id.match(/(\d{6,})$/);
  return match ? `Run ${match[1]}` : id ? `ID ${id}` : "";
}

function displayTitle(video) {
  const base = video.title || "Untitled edition";
  const stamp = formatDate(video.created_at);
  return stamp ? `${base} · ${stamp}` : base;
}

function isUploaded(video) {
  return Boolean(String(video.youtube_id || "").trim() || String(video.youtube_url || "").trim());
}

function youtubeBadge(video) {
  if (!isUploaded(video)) return "";
  const privacy = String(video.youtube_privacy || "").toLowerCase();
  return `<span class="youtube-badge" title="Already uploaded to YouTube">${esc(privacy ? `YouTube · ${privacy}` : "YouTube")}</span>`;
}

function emptyState(title, text) {
  return `<div class="empty-state"><strong>${esc(title)}</strong><p>${esc(text)}</p></div>`;
}

function toast(message, type = "info", timeout = 4200) {
  const region = $("toastRegion");
  if (!region) return;
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  const text = document.createElement("span");
  text.textContent = message;
  el.append(text);
  region.append(el);
  requestAnimationFrame(() => el.classList.add("is-visible"));
  setTimeout(() => {
    el.classList.remove("is-visible");
    setTimeout(() => el.remove(), 250);
  }, timeout);
}

function handleError(error) {
  if (error.status === 401) signOut(error.message);
  else toast(error.message || "Something went wrong.", "error");
}

function youtubeLink(video) {
  const id = String(video.youtube_id || "").trim();
  const privacy = String(video.youtube_privacy || "").toLowerCase();
  const watch = safeUrl(video.youtube_url);
  if (privacy === "private" && id) {
    return {
      href: `https://studio.youtube.com/video/${encodeURIComponent(id)}/edit`,
      label: "Studio",
    };
  }
  return watch === "#" ? null : {href: watch, label: "YouTube"};
}

function playlistLink(video) {
  const href = safeUrl(video.youtube_playlist_url || "");
  if (href === "#") return "";
  return `<a class="btn btn-quiet" href="${esc(href)}" target="_blank" rel="noopener noreferrer">Playlist</a>`;
}

function videoPreview(media) {
  if (media === "#") return "";
  return `<video class="preview" controls playsinline preload="metadata" src="${esc(media)}"></video>`;
}

function compactNumber(value) {
  const number = Number(value || 0);
  if (number >= 1000000) return `${(number / 1000000).toFixed(number >= 10000000 ? 0 : 1)}M`;
  if (number >= 1000) return `${(number / 1000).toFixed(number >= 10000 ? 0 : 1)}K`;
  return String(number);
}

function renderChannelReport() {
  const panel = $("channelReport");
  if (!panel) return;
  const report = state.report;
  if (!report || typeof report !== "object") {
    panel.hidden = true;
    panel.innerHTML = "";
    return;
  }
  panel.hidden = false;
  const performance = report.performance || {};
  const comments = report.comments || {};
  const best = (performance.best_videos || []).slice(0, 2);
  const weak = (performance.weakest_videos || []).slice(0, 2);
  const intervention = report.human_intervention || [];
  const needs = comments.needs_human || [];
  const trendBrief = (state.growth && state.growth.trend_brief) || {};
  const trendTerms = Array.isArray(trendBrief.recommended_search_terms)
    ? trendBrief.recommended_search_terms
    : [];
  const videoCards = (rows, label) => {
    if (!rows.length) return `<p class="growth-empty">No ${label} data yet.</p>`;
    return rows
      .map(
        (row) => `
        <div class="growth-report-row">
          <a href="${esc(row.url || "#")}" target="_blank" rel="noopener">${esc(row.title || "UK NOW video")}</a>
          <span>${esc(compactNumber(row.views))} views · ${esc(String(row.retention || 0))}% retention</span>
          <ul>${(row.why || []).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>
          ${(row.try || []).length ? `<p>Try: ${esc((row.try || []).join("; "))}</p>` : ""}
        </div>
      `,
      )
      .join("");
  };
  panel.innerHTML = `
    <div class="growth-report-block ${intervention.length ? "is-action" : ""}">
      <h3>${intervention.length ? "Action needed" : "Channel report"}</h3>
      ${intervention.length ? `<ul>${intervention.slice(0, 5).map((item) => `<li>${esc(item)}</li>`).join("")}</ul>` : `<p>No human intervention needed.</p>`}
    </div>
    <div class="growth-report-block">
      <h3>Search demand</h3>
      <p>${esc(String(trendBrief.x_trends_count || 0))} X/Twitter UK topics · ${esc(String(trendTerms.length))} matched search terms</p>
      ${trendTerms.length ? `<p>${trendTerms.slice(0, 4).map((term) => `<span class="pill">${esc(term)}</span>`).join(" ")}</p>` : ""}
    </div>
    <div class="growth-report-block"><h3>Why it worked</h3>${videoCards(best, "best-video")}</div>
    <div class="growth-report-block"><h3>Why it underperformed</h3>${videoCards(weak, "weak-video")}</div>
    <div class="growth-report-block">
      <h3>Comments</h3>
      <p>${esc(String(comments.checked || 0))} checked · ${esc(String(comments.posted || 0))} replies posted · ${esc(String(comments.pending || 0))} waiting · ${esc(String(needs.length))} need a human</p>
      ${needs.length ? `<ul>${needs.slice(0, 3).map((row) => `<li><a href="${esc(row.url || "#")}" target="_blank" rel="noopener">${esc(row.author || "A viewer")}</a> · ${esc(row.intent || "")}: ${esc(row.human_reason || "")}</li>`).join("")}</ul>` : ""}
    </div>
  `;
}

function renderGrowth() {
  const metrics = $("growthMetrics");
  const list = $("growthRecommendations");
  const status = $("growthStatus");
  const next = $("growthNext");
  if (!metrics || !list || !status || !next) return;
  renderChannelReport();
  const growth = state.growth;
  if (!growth || typeof growth !== "object") {
    status.textContent = "No data";
    metrics.innerHTML = `<div class="growth-empty">The growth agent has not published a brief yet. Run the <strong>YouTube growth agent</strong> workflow to connect analytics.</div>`;
    list.innerHTML = "";
    next.hidden = true;
    return;
  }
  const monetisation = growth.monetisation || {};
  const cohort = (growth.performance && growth.performance.recent_cohort) || {};
  const subscriberGrowth = growth.subscriber_growth || (growth.insights && growth.insights.subscriber_growth) || {};
  const bestSubscriberTopic = subscriberGrowth.best_topic || {};
  const progress = Math.round(Number(monetisation.progress || 0) * 100);
  const bestPath = monetisation.best_path === "shorts_views" ? "Shorts views" : "Watch hours";
  status.textContent = String(growth.status || "ready").replaceAll("_", " ");
  metrics.innerHTML = `
    <div class="growth-metric"><span>Subscribers</span><strong>${esc(compactNumber(monetisation.subscribers))}</strong><small>target 1K</small></div>
    <div class="growth-metric"><span>Watch hours</span><strong>${esc(compactNumber(monetisation.watch_hours_12m))}</strong><small>target 4K / 12 months</small></div>
    <div class="growth-metric"><span>Shorts views</span><strong>${esc(compactNumber(monetisation.shorts_views_90d))}</strong><small>target 10M / 90 days</small></div>
    <div class="growth-metric"><span>Best path</span><strong>${progress}%</strong><small>${esc(bestPath)}</small></div>
    <div class="growth-metric"><span>Recent 14-day</span><strong>${esc(compactNumber(cohort.average_views))}</strong><small>${esc(cohort.trend || "flat")} trend · ${esc(cohort.confidence || "low")} confidence · ${esc(compactNumber(cohort.videos))} videos</small></div>
    <div class="growth-metric"><span>Subs / 1K views</span><strong>${esc(Number(bestSubscriberTopic.conversion_per_1k || 0).toFixed(2))}</strong><small>${esc(bestSubscriberTopic.name || "not enough data")}</small></div>
    <div class="growth-metric growth-progress"><span>Monetisation progress</span><strong>${progress}%</strong><div class="growth-progress-track"><span style="width:${Math.min(100, Math.max(0, progress))}%"></span></div></div>
  `;
  const recommendations = Array.isArray(growth.recommendations) ? growth.recommendations : [];
  list.innerHTML = recommendations.length
    ? recommendations.slice(0, 6).map((item) => `<li>${esc(item)}</li>`).join("")
    : `<li>No recommendations yet.</li>`;
  if (growth.status && growth.status !== "ok") {
    next.hidden = false;
    next.textContent = growth.error
      ? `Agent note: ${growth.error}`
      : "The agent is missing YouTube analytics access. Re-authorise with the yt-analytics.readonly scope.";
  } else {
    next.hidden = true;
  }
}

async function loadGrowth() {
  const path =
    MODE === "render"
      ? "youtube-performance.json"
      : "data/youtube-performance.json";
  const reportPath =
    MODE === "render"
      ? "channel-report.json"
      : "data/channel-report.json";
  const [growth, report] = await Promise.all([
    fetchOptionalJson(path),
    fetchOptionalJson(reportPath),
  ]);
  state.growth = growth;
  state.report = report;
  renderGrowth();
}

async function loadGithub() {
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
}

async function loadApi() {
  const [stories, videos, history, feedback] = await Promise.all([
    fetchJson("stories.json"),
    fetchJson("videos.json"),
    fetchJson("video-history.json"),
    fetchJson("feedback.json"),
  ]);
  let decisions = {};
  try {
    const decisionData = await request("/api/decisions");
    decisions = decisionData.decisions || {};
  } catch (error) {
    if (error.status === 401) throw error;
    // Decisions are an enhancement; the edition data still loads.
  }
  const merged = (Array.isArray(videos) ? videos : []).map((video) => ({
    ...video,
    ...(decisions[video.id] || {}),
    ...(state.decisions[video.id] || {}),
  }));
  renderDashboard(
    Array.isArray(stories) ? stories : [],
    merged,
    Array.isArray(history) ? history : [],
    Array.isArray(feedback) ? feedback : [],
  );
}

async function loadWorker() {
  const [videos, stories, history, feedback] = await Promise.all([
    request("/api/videos"),
    request("/api/stories"),
    fetchJson("data/video-history.json"),
    fetchJson("data/feedback.json"),
  ]);
  let decisions = {};
  try {
    decisions = (await request("/api/decisions")).decisions || {};
  } catch (error) {
    if (error.status === 401) throw error;
  }
  const merged = (videos.videos || []).map((video) => ({
    ...video,
    ...(decisions[video.id] || {}),
    ...(state.decisions[video.id] || {}),
  }));
  renderDashboard(
    stories.stories || [],
    merged,
    Array.isArray(history) ? history : [],
    Array.isArray(feedback) ? feedback : [],
  );
}

async function loadData({silent = false} = {}) {
  try {
    if (MODE === "github") await loadGithub();
    else if (MODE === "worker") await loadWorker();
    else await loadApi();
    await loadGrowth();
    setConnection(MODE === "github" ? "GitHub Pages" : "Live", "live");
    return true;
  } catch (error) {
    setConnection("Offline", "error");
    if (!silent) {
      const message = `<div class="empty-state"><strong>Could not load the desk</strong><p>${esc(error.message)}</p></div>`;
      $("videos").innerHTML = message;
      $("history").innerHTML = message;
      $("stories").innerHTML = message;
      throw error;
    }
    return false;
  }
}

function updateStats() {
  const editions = state.history.length ? state.history : state.videos;
  $("storyCount").textContent = state.stories.length;
  $("videoCount").textContent = editions.length;
  $("pendingCount").textContent = state.videos.filter((video) => video.status === "pending").length;
  $("uploadedCount").textContent = editions.filter(isUploaded).length;
}

function renderDashboard(stories, videos, history = [], feedback = []) {
  state.stories = Array.isArray(stories) ? stories : [];
  state.videos = Array.isArray(videos) ? videos : [];
  state.history = Array.isArray(history) ? history : [];
  state.feedback = Array.isArray(feedback) ? feedback : [];
  videoIndex.clear();
  [...state.videos, ...state.history].forEach((video) => {
    if (video && video.id) videoIndex.set(String(video.id), video);
  });
  updateStats();
  renderVideos();
  renderHistory();
  renderFeedback();
  renderStories();
}

function bindVideoActions(container) {
  container.querySelectorAll("[data-watch]").forEach((button) => {
    button.onclick = () => {
      const video = videoIndex.get(String(button.dataset.watch));
      if (video) openWatch(video);
    };
  });
  container.querySelectorAll("[data-youtube]").forEach((button) => {
    button.onclick = () => uploadToYouTube(button.dataset.youtube, button.dataset.format);
  });
  container.querySelectorAll("[data-approve]").forEach((button) => {
    button.onclick = () => approveVideo(button.dataset.approve);
  });
  container.querySelectorAll("[data-reject]").forEach((button) => {
    button.onclick = () => rejectVideo(button.dataset.reject);
  });
}

function editionActions(video, media) {
  const actions = [];
  const status = statusClass(video.status);
  const uploaded = isUploaded(video);
  if (media !== "#") {
    actions.push(`<button class="btn btn-watch" data-watch="${esc(video.id)}" type="button">Watch</button>`);
    actions.push(`<a class="btn btn-quiet" href="${esc(media)}" target="_blank" rel="noopener noreferrer">Download</a>`);
  }
  if (status === "pending") {
    if (MODE === "github") {
      actions.push(`<a class="btn btn-approve" href="${esc(issueUrl(video, "approved"))}" target="_blank" rel="noopener noreferrer">Approve</a>`);
      actions.push(`<a class="btn btn-reject" href="${esc(issueUrl(video, "rejected"))}" target="_blank" rel="noopener noreferrer">Reject</a>`);
    } else {
      actions.push(`<button class="btn btn-approve" data-approve="${esc(video.id)}" type="button">Approve</button>`);
      actions.push(`<button class="btn btn-reject" data-reject="${esc(video.id)}" type="button">Reject</button>`);
    }
  }
  const yt = youtubeLink(video);
  if (yt) actions.push(`<a class="btn btn-quiet" href="${esc(yt.href)}" target="_blank" rel="noopener noreferrer">${esc(yt.label)}</a>`);
  actions.push(playlistLink(video));
  if (media !== "#" && !uploaded) {
    actions.push(`<button class="btn btn-quiet" data-youtube="${esc(video.id)}" data-format="${esc(video.format || "landscape")}" type="button">YouTube upload</button>`);
  }
  return actions.filter(Boolean).join("");
}

function renderVideos() {
  const container = $("videos");
  if (!container) return;
  if (!state.videos.length) {
    container.innerHTML = emptyState(
      "No editions yet",
      MODE === "github"
        ? "Run the daily workflow to produce the first edition. It will appear here when the run finishes."
        : "Queue a production run above. The first edition will appear here when the workflow finishes.",
    );
    return;
  }
  const items = state.videos.filter((video) => state.filter === "all" || video.status === state.filter);
  if (!items.length) {
    container.innerHTML = emptyState(
      "Nothing in this view",
      `No ${state.filter} editions right now. Try another filter or refresh the desk.`,
    );
    return;
  }
  container.innerHTML = items
    .map((video) => {
      const media = safeUrl(video.media_url);
      const status = statusClass(video.status);
      const label = video.status || "unknown";
      return `<article class="edition-card" data-video-id="${esc(video.id)}">
        <div class="edition-top">
          <span class="status-pill ${status}">${esc(label)}</span>
          <div class="edition-top-right">${youtubeBadge(video)}<span class="edition-format">${esc(formatLabel(video.format))}</span></div>
        </div>
        <h3>${esc(displayTitle(video))}</h3>
        <p class="edition-meta">${esc(formatLabel(video.format))} · ${esc(editionCode(video))}</p>
        ${video.source_summary ? `<p class="edition-summary">${esc(video.source_summary)}</p>` : ""}
        ${videoPreview(media)}
        <div class="card-actions">${editionActions(video, media)}</div>
      </article>`;
    })
    .join("");
  bindVideoActions(container);
}

function renderHistory() {
  const container = $("history");
  const more = $("historyMore");
  if (!container) return;
  if (!state.history.length) {
    container.innerHTML = emptyState(
      "No archived editions yet",
      "The next workflow run will start the archive. Every edition is kept here for later uploads.",
    );
    if (more) more.hidden = true;
    return;
  }
  const query = state.historyQuery.trim().toLowerCase();
  const filtered = state.history.filter((video) => {
    if (!query) return true;
    return [video.title, video.id, video.format, video.created_at, video.youtube_privacy]
      .filter(Boolean)
      .some((value) => String(value).toLowerCase().includes(query));
  });
  if (!filtered.length) {
    container.innerHTML = emptyState("No editions match", "Try a different title, date or format.");
    if (more) more.hidden = true;
    return;
  }
  const visible = filtered.slice(0, state.historyLimit);
  container.innerHTML = visible
    .map((video) => {
      const media = safeUrl(video.media_url);
      const yt = youtubeLink(video);
      const actions = [];
      if (isUploaded(video)) actions.push(youtubeBadge(video));
      if (media !== "#") actions.push(`<button class="btn btn-watch" data-watch="${esc(video.id)}" type="button">Watch</button>`);
      if (yt) actions.push(`<a class="btn btn-quiet" href="${esc(yt.href)}" target="_blank" rel="noopener noreferrer">${esc(yt.label)}</a>`);
      const playlist = playlistLink(video);
      if (playlist) actions.push(playlist);
      if (media !== "#" && !isUploaded(video)) actions.push(`<button class="btn btn-quiet" data-youtube="${esc(video.id)}" data-format="${esc(video.format || "landscape")}" type="button">Upload</button>`);
      return `<article class="history-row" data-video-id="${esc(video.id)}">
        <div class="history-date">${esc(shortDate(video.created_at))}<br>${esc(timeLabel(video.created_at))}</div>
        <div class="history-title">
          <strong>${esc(displayTitle(video))}</strong>
          <span>${esc(formatLabel(video.format))} · ${esc(editionCode(video))}${isUploaded(video) ? "" : " · Not on YouTube"}</span>
        </div>
        <div class="history-actions">${actions.filter(Boolean).join("")}</div>
      </article>`;
    })
    .join("");
  if (more) more.hidden = filtered.length <= visible.length;
  bindVideoActions(container);
}

function renderStories() {
  const container = $("stories");
  if (!container) return;
  if (!state.stories.length) {
    container.innerHTML = emptyState("No stories yet", "The next collection run will bring the latest UK headlines here.");
    return;
  }
  container.innerHTML = state.stories
    .slice(0, 8)
    .map((story) => {
      const href = safeUrl(story.url);
      const title = href === "#"
        ? `<strong>${esc(story.title || "Untitled story")}</strong>`
        : `<a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(story.title || "Untitled story")}</a>`;
      const meta = [story.category || "UK News", story.source || "Source", story.published_at || ""]
        .filter(Boolean)
        .map(esc)
        .join(" · ");
      return `<article class="story-item">${title}<div class="story-meta">${meta}</div>${story.summary ? `<p class="story-summary">${esc(story.summary)}</p>` : ""}</article>`;
    })
    .join("");
}

function renderFeedback() {
  const container = $("feedback");
  if (!container) return;
  if (!state.feedback.length) {
    container.innerHTML = emptyState("No rejection notes yet", "Reject an edition with a reason to start the feedback loop.");
    return;
  }
  container.innerHTML = state.feedback
    .slice(0, 10)
    .map(
      (item) => `<article class="feedback-item">
        <p>${esc(item.reason || "No reason provided.")}</p>
        <p class="feedback-meta">${esc(item.video_id || "")}${item.decided_at ? " · " + esc(formatDate(item.decided_at)) : ""}</p>
      </article>`,
    )
    .join("");
}

function workflowUrl() {
  return `https://github.com/${REPO}/actions/workflows/${WORKFLOW}`;
}

function findVideo(id) {
  const key = String(id);
  return state.videos.find((video) => String(video.id) === key) || videoIndex.get(key) || null;
}

function setVideoStatus(id, status, note) {
  const video = findVideo(id);
  if (!video) return undefined;
  const previous = video.status;
  video.status = status;
  state.decisions[String(id)] = {status};
  if (note !== undefined) video.decision_note = note;
  const queueVideo = state.videos.find((item) => String(item.id) === String(id));
  if (queueVideo && queueVideo !== video) {
    queueVideo.status = status;
    if (note !== undefined) queueVideo.decision_note = note;
  }
  videoIndex.set(String(id), video);
  updateStats();
  renderVideos();
  renderHistory();
  return previous;
}

async function approveVideo(videoId) {
  const previous = setVideoStatus(videoId, "approved");
  if (previous === undefined) return;
  toast("Approved. The queue is updated.", "success");
  try {
    const result = await request("/api/approve", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: videoId, decision: "approved"}),
    });
    if (result.decision) {
      state.decisions[String(videoId)] = result.decision;
      const video = findVideo(videoId);
      if (video) {
        video.status = result.decision.status || "approved";
        video.decided_at = result.decision.decided_at;
      }
      updateStats();
      renderVideos();
      renderHistory();
    }
  } catch (error) {
    setVideoStatus(videoId, previous);
    handleError(error);
  }
}

async function rejectVideo(videoId) {
  const note = window.prompt("Why are you rejecting this edition? (optional)", "");
  if (note === null) return;
  const previous = setVideoStatus(videoId, "rejected", note);
  if (previous === undefined) return;
  toast("Rejected. The feedback is saved.", "success");
  try {
    const result = await request("/api/approve", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({id: videoId, decision: "rejected", note}),
    });
    if (result.decision) state.decisions[String(videoId)] = result.decision;
    state.feedback.unshift({
      reason: note || "No reason provided.",
      video_id: videoId,
      decided_at: result.decision?.decided_at || new Date().toISOString(),
    });
    renderFeedback();
  } catch (error) {
    setVideoStatus(videoId, previous);
    handleError(error);
  }
}

async function uploadToYouTube(videoId, format) {
  const video = findVideo(videoId);
  if (!video) return;
  if (isUploaded(video)) {
    toast("This edition is already on YouTube. Use the YouTube or Studio link instead.", "info");
    return;
  }
  const media = safeUrl(video.media_url);
  if (media === "#") return;
  const fmt = format === "vertical" ? "vertical" : "landscape";
  const privacy = $("youtubePrivacy")?.value || "private";
  if (MODE === "github") {
    window.open(workflowUrl(), "_blank", "noopener,noreferrer");
    toast("Open the workflow and use the upload inputs on GitHub.", "info");
    return;
  }
  if (!window.confirm(`Upload the ${fmt === "vertical" ? "Short" : "landscape"} edition to YouTube as ${privacy}?`)) return;
  const message = $("youtubeMessage");
  if (message) message.textContent = "Queueing the upload…";
  try {
    await request("/api/youtube", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        video_url: media,
        format: fmt,
        title: video.metadata_url ? "" : (video.title || ""),
        privacy,
        metadata_url: video.metadata_url || "",
      }),
    });
    if (message) message.textContent = `Upload queued as ${privacy}. The edition will update when YouTube finishes.`;
    toast("YouTube upload queued.", "success");
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  }
}

async function uploadLatest(format) {
  const fmt = format === "vertical" ? "vertical" : "landscape";
  const privacy = $("youtubePrivacy")?.value || "private";
  if (MODE === "github") {
    window.open(workflowUrl(), "_blank", "noopener,noreferrer");
    toast("Open the workflow and use the upload inputs on GitHub.", "info");
    return;
  }
  const message = $("youtubeMessage");
  if (message) message.textContent = "Queueing the latest upload…";
  try {
    await request("/api/youtube", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({format: fmt, privacy}),
    });
    if (message) message.textContent = `Latest ${fmt === "vertical" ? "Short" : "landscape"} queued as ${privacy}.`;
    toast("YouTube upload queued.", "success");
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  }
}

async function startRun() {
  if (MODE === "github") return;
  const button = $("runBtn");
  const message = $("runMessage");
  button.disabled = true;
  if (message) message.textContent = "Queueing production…";
  try {
    const result = await request("/api/run", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({type: $("productionType").value, focus: $("focus").value}),
    });
    const run = safeUrl(result.run_url || workflowUrl());
    if (message) {
      message.innerHTML = `Production queued. ${
        run === "#" ? "" : `<a href="${esc(run)}" target="_blank" rel="noopener noreferrer">Follow the run ↗</a>`
      }`;
    }
    toast("Production queued. The desk will update when the edition is ready.", "success", 6000);
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  } finally {
    button.disabled = false;
  }
}

function ukToday() {
  const parts = Object.fromEntries(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: "Europe/London",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    })
      .formatToParts(new Date())
      .map((part) => [part.type, part.value]),
  );
  return `${parts.year}-${parts.month}-${parts.day}`;
}

function researchRange() {
  const from = $("researchFrom")?.value || "";
  const to = $("researchTo")?.value || "";
  if (from && to && to < from) throw new Error("The end date must be on or after the start date");
  return {from: from || to || ukToday(), to: to || from || ukToday()};
}

function renderResearchPicks() {
  const container = $("researchPicks");
  if (!container) return;
  if (state.research.picking) {
    container.hidden = false;
    container.innerHTML = `<div class="research-empty">AI editor is ranking the verified stories…</div>`;
    return;
  }
  const picks = state.research.picks || [];
  if (!picks.length) {
    container.hidden = true;
    container.innerHTML = "";
    return;
  }
  const meta = state.research.pickMeta;
  const label = meta?.ai ? "Gemini growth editor" : "Growth-editor scoring";
  container.hidden = false;
  container.innerHTML = `
    <div class="research-picks-head">
      <div>
        <p class="eyebrow">AI EDITOR</p>
        <h3>Top picks for views and followers</h3>
        <p class="muted small">${esc(label)} ranked ${picks.length} of ${meta?.candidates || state.research.results.length} verified stories.</p>
      </div>
      <button class="btn btn-primary" data-picks-run type="button">Create video from AI picks</button>
    </div>
    <div class="research-pick-list">
      ${picks
        .map(
          (pick, index) => `<article class="research-pick">
            <div class="research-pick-rank">#${index + 1}</div>
            <div class="research-pick-body">
              <a href="${esc(safeUrl(pick.url))}" target="_blank" rel="noopener noreferrer">${esc(pick.title || "Untitled story")}</a>
              <p class="research-meta">${esc(pick.source || "Source")} · ${esc(pick.published_date || pick.published_at || "")}</p>
              <p class="research-pick-reason">${esc(pick.reason || "")}</p>
              <dl class="research-pick-hooks">
                <div><dt>Hook</dt><dd>${esc(pick.hook || "—")}</dd></div>
                <div><dt>Thumbnail</dt><dd>${esc(pick.thumbnail_text || "—")}</dd></div>
                <div><dt>Comment prompt</dt><dd>${esc(pick.comment_question || "—")}</dd></div>
              </dl>
              <button class="btn btn-quiet research-select" data-pick-index="${index}" type="button">Use this story</button>
            </div>
          </article>`,
        )
        .join("")}
    </div>`;
  container.querySelectorAll("[data-pick-index]").forEach((button) => {
    button.onclick = () => {
      const pick = state.research.picks[Number(button.dataset.pickIndex)];
      if (!pick) return;
      selectResearch(state.research.results.findIndex((item) => item.url === pick.url));
    };
  });
  const run = container.querySelector("[data-picks-run]");
  if (run) run.onclick = startResearchPicksRun;
}

function renderResearchResults() {
  const container = $("researchResults");
  if (!container) return;
  renderResearchPicks();
  if (state.research.loading) {
    container.innerHTML = `<div class="research-empty">Searching the latest sources…</div>`;
    return;
  }
  if (!state.research.results.length) {
    container.innerHTML = `<div class="research-empty">Search today's news, choose a date range, or paste a public article URL to see research results.</div>`;
    return;
  }
  const selectedUrl = state.research.selected?.url || "";
  const pickRanks = new Map(state.research.picks.map((pick, index) => [pick.url, index + 1]));
  container.innerHTML = state.research.results
    .map((item, index) => {
      const href = safeUrl(item.url);
      const selected = item.url === selectedUrl;
      const rank = pickRanks.get(item.url);
      const meta = [
        item.source || "Source",
        item.published_date || item.published_at || "",
        item.date_verified ? "Date verified" : "Date unverified",
      ]
        .filter(Boolean)
        .map(esc)
        .join(" · ");
      return `<article class="research-result${selected ? " is-selected" : ""}${rank ? " is-ai-pick" : ""}">
        <div class="research-result-head">
          <div>
            ${rank ? `<span class="research-rank">AI pick #${rank}</span>` : ""}
            <a href="${esc(href)}" target="_blank" rel="noopener noreferrer">${esc(item.title || "Untitled story")}</a>
            <p class="research-meta">${meta}</p>
          </div>
          <button class="btn ${selected ? "btn-primary" : "btn-quiet"} research-select" data-research-index="${index}" type="button">${selected ? "Selected" : "Use story"}</button>
        </div>
        ${item.summary ? `<p class="research-summary">${esc(item.summary)}</p>` : ""}
      </article>`;
    })
    .join("");
  container.querySelectorAll("[data-research-index]").forEach((button) => {
    button.onclick = () => selectResearch(Number(button.dataset.researchIndex));
  });
}

async function findResearch() {
  const button = $("researchFindBtn");
  const pickButton = $("researchPickBtn");
  const message = $("researchMessage");
  if (MODE !== "render") {
    if (message) message.textContent = "The research desk needs the Render backend.";
    return;
  }
  const query = $("researchQuery")?.value.trim() || "";
  const articleUrl = $("researchUrl")?.value.trim() || "";
  if (!query && !articleUrl) {
    if (message) message.textContent = "Enter a topic or a public article URL first.";
    return;
  }
  let range;
  try {
    range = researchRange();
  } catch (error) {
    if (message) message.textContent = error.message;
    return;
  }
  if (button) button.disabled = true;
  state.research.loading = true;
  state.research.picks = [];
  state.research.pickMeta = null;
  renderResearchResults();
  if (message) message.textContent = "Searching and checking publisher dates…";
  try {
    const params = new URLSearchParams();
    if (articleUrl) params.set("url", articleUrl);
    else {
      params.set("q", query);
      params.set("from", range.from);
      params.set("to", range.to);
    }
    const data = await request(`/api/research?${params.toString()}`);
    state.research.results = Array.isArray(data.results) ? data.results : [];
    state.research.range = data.range || range;
    state.research.verification = data.verification || null;
    state.research.selected = articleUrl ? state.research.results[0] || null : null;
    if (state.research.selected) $("researchUrl").value = state.research.selected.url || articleUrl;
    const verification = state.research.verification;
    const removed = verification ? verification.stale + verification.unverified : 0;
    if (message) {
      if (state.research.results.length) {
        message.textContent = `${state.research.results.length} verified ${
          state.research.results.length === 1 ? "story" : "stories"
        } for ${range.from} to ${range.to}.${
          removed ? ` ${removed} result${removed === 1 ? "" : "s"} rejected because the publisher date was outside that range or could not be verified.` : ""
        }`;
      } else {
        message.textContent = articleUrl
          ? "No story found at that URL. Check the link or try another article."
          : `No verified stories published between ${range.from} and ${range.to}. Try a wider date range or a broader topic.`;
      }
    }
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  } finally {
    state.research.loading = false;
    if (button) button.disabled = false;
    if (pickButton) pickButton.disabled = !state.research.results.length;
    renderResearchResults();
  }
}

async function pickResearchStories() {
  const button = $("researchPickBtn");
  const message = $("researchMessage");
  if (!state.research.results.length) {
    if (message) message.textContent = "Find some verified stories first.";
    return;
  }
  if (button) button.disabled = true;
  state.research.picking = true;
  renderResearchPicks();
  if (message) message.textContent = "The AI editor is picking the strongest stories…";
  try {
    const data = await request("/api/research/pick", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        results: state.research.results,
        query: $("researchQuery")?.value.trim() || "",
        from: state.research.range?.from || "",
        to: state.research.range?.to || "",
      }),
    });
    state.research.picks = Array.isArray(data.picks) ? data.picks : [];
    state.research.pickMeta = data;
    if (message) {
      message.textContent = data.ai
        ? `AI picked ${state.research.picks.length} stories for reach and comments. Review the picks, then create a video.`
        : `Growth editor picked ${state.research.picks.length} stories using UK news relevance and engagement scoring. Add GEMINI_API_KEY to use Gemini ranking.`;
    }
    if (state.research.picks.length) {
      const top = state.research.results.findIndex((item) => item.url === state.research.picks[0].url);
      if (top >= 0) selectResearch(top);
    }
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  } finally {
    state.research.picking = false;
    if (button) button.disabled = false;
    renderResearchResults();
  }
}

function selectResearch(index) {
  const item = state.research.results[index];
  if (!item) return;
  state.research.selected = item;
  if ($("researchUrl")) $("researchUrl").value = item.url || "";
  if ($("researchMessage")) {
    $("researchMessage").textContent = `Selected: ${item.title || "research story"}. The video will focus on this source.`;
  }
  renderResearchResults();
}

async function startResearchRun() {
  const button = $("researchRunBtn");
  const message = $("researchMessage");
  if (MODE !== "render") {
    if (message) message.textContent = "The research desk needs the Render backend.";
    return;
  }
  const query = $("researchQuery")?.value.trim() || "";
  const articleUrl = $("researchUrl")?.value.trim() || "";
  const selected = state.research.selected;
  const researchUrl = articleUrl || selected?.url || "";
  const researchQuery = researchUrl ? "" : query;
  if (!researchUrl && !researchQuery) {
    if (message) message.textContent = "Enter a topic or choose a research story first.";
    return;
  }
  let range;
  try {
    range = researchRange();
  } catch (error) {
    if (message) message.textContent = error.message;
    return;
  }
  if (button) button.disabled = true;
  if (message) message.textContent = "Queueing the research video…";
  try {
    const result = await request("/api/research/run", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        type: "research",
        focus: researchUrl
          ? (selected && selected.url === researchUrl ? selected.title : "")
          : query,
        research_query: researchQuery,
        research_url: researchUrl,
        research_title: selected && selected.url === researchUrl ? selected.title : "",
        research_summary: selected && selected.url === researchUrl ? selected.summary || "" : "",
        research_from: range.from,
        research_to: range.to,
      }),
    });
    const run = safeUrl(result.run_url || workflowUrl());
    if (message) {
      message.innerHTML = `Research video queued. ${
        run === "#" ? "" : `<a href="${esc(run)}" target="_blank" rel="noopener noreferrer">Follow the run ↗</a>`
      }`;
    }
    toast("Research video queued. The desk will update when it is ready.", "success", 6000);
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  } finally {
    if (button) button.disabled = false;
  }
}

async function startResearchPicksRun() {
  const message = $("researchMessage");
  const picks = state.research.picks || [];
  if (!picks.length) {
    if (message) message.textContent = "Ask the AI editor to pick stories first.";
    return;
  }
  if (MODE !== "render") {
    if (message) message.textContent = "The research desk needs the Render backend.";
    return;
  }
  const runButton = document.querySelector("[data-picks-run]");
  if (runButton) runButton.disabled = true;
  if (message) message.textContent = "Queueing the AI-picked research video…";
  try {
    const result = await request("/api/research/run", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({
        type: "research",
        focus: $("researchQuery")?.value.trim() || "AI-picked UK stories",
        research_query: "",
        research_url: "",
        research_stories: picks,
        research_from: state.research.range?.from || "",
        research_to: state.research.range?.to || "",
      }),
    });
    const run = safeUrl(result.run_url || workflowUrl());
    if (message) {
      message.innerHTML = `AI-picked research video queued. ${
        run === "#" ? "" : `<a href="${esc(run)}" target="_blank" rel="noopener noreferrer">Follow the run ↗</a>`
      }`;
    }
    toast("AI-picked research video queued.", "success", 6000);
  } catch (error) {
    if (message) message.textContent = error.message;
    handleError(error);
  } finally {
    if (runButton) runButton.disabled = false;
  }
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

async function refreshDesk() {
  const button = $("refreshBtn");
  if (button) button.disabled = true;
  try {
    await loadData();
    toast("Desk refreshed.", "success");
  } catch (error) {
    handleError(error);
  } finally {
    if (button) button.disabled = false;
  }
}

async function connect() {
  if (MODE === "github") return;
  const candidate = $("token").value.trim();
  const error = $("loginError");
  if (error) error.textContent = "";
  if (!candidate) {
    if (error) error.textContent = "Enter your newsroom token.";
    return;
  }
  token = candidate;
  try {
    await loadData();
    sessionStorage.setItem("uknow_token", token);
    showApp();
    setConnection("Live", "live");
  } catch (loadError) {
    signOut(loadError.message);
  }
}

function signOut(message = "") {
  sessionStorage.removeItem("uknow_token");
  token = "";
  setConnection("Private desk", "idle");
  showLogin();
  const error = $("loginError");
  if (error) error.textContent = message;
}

function isEditing() {
  const active = document.activeElement;
  return Boolean(
    active &&
      (["INPUT", "SELECT", "TEXTAREA"].includes(active.tagName) || active.isContentEditable),
  );
}

function init() {
  setModeUi();
  $("loginForm").addEventListener("submit", (event) => {
    event.preventDefault();
    connect();
  });
  $("refreshBtn").onclick = refreshDesk;
  $("logoutBtn").onclick = () => signOut("");
  $("runBtn").onclick = startRun;
  $("researchFindBtn").onclick = findResearch;
  $("researchRunBtn").onclick = startResearchRun;
  $("researchPickBtn").onclick = pickResearchStories;
  const today = ukToday();
  if ($("researchFrom") && !$("researchFrom").value) $("researchFrom").value = today;
  if ($("researchTo") && !$("researchTo").value) $("researchTo").value = today;
  document.querySelectorAll("[data-research-preset]").forEach((button) => {
    button.onclick = () => {
      $("researchQuery").value = button.dataset.researchPreset || "";
      findResearch();
    };
  });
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
  $("queueFilter").addEventListener("click", (event) => {
    const button = event.target.closest("[data-filter]");
    if (!button) return;
    state.filter = button.dataset.filter || "all";
    $("queueFilter").querySelectorAll("[data-filter]").forEach((item) => {
      item.classList.toggle("is-active", item === button);
    });
    renderVideos();
  });
  $("historySearch").addEventListener("input", (event) => {
    state.historyQuery = event.target.value;
    state.historyLimit = 12;
    renderHistory();
  });
  $("historyMore").onclick = () => {
    state.historyLimit += 12;
    renderHistory();
  };
  setInterval(() => {
    if ($("app").hidden || document.visibilityState !== "visible" || isEditing()) return;
    if (document.querySelector("dialog[open]")) return;
    loadData({silent: true});
  }, 60000);

  if (MODE === "github") {
    showApp();
    loadData().catch(handleError);
  } else if (token) {
    $("token").value = token;
    connect();
  } else {
    showLogin();
    setConnection("Private desk", "idle");
  }
}

init();
