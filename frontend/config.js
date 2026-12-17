// Default: Render server. The server injects render mode at /config.js. The
// static JSON is read from the GitHub branch below, so daily data updates do
// not trigger a Render deploy. Set MODE to "github" for the no-backend fallback,
// or "worker" + API_BASE for the optional Cloudflare Worker backend.
window.UKNOW_CONFIG = {
  MODE: "render",
  REPO: "Jaywinner/uk-now-cloud-newsroom",
  BRANCH: "main",
  DATA_BASE: "",
  API_BASE: "",
  WORKFLOW: "daily.yml",
};
