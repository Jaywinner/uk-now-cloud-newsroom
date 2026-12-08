// Default: Netlify Functions + Netlify Blobs. The static JSON is read from
// the GitHub branch below, so daily data updates do not trigger Netlify deploys.
// Set MODE to "github" for the no-backend fallback, or "worker" + API_BASE
// for the optional Cloudflare Worker backend.
window.UKNOW_CONFIG = {
  MODE: "netlify",
  REPO: "Jaywinner/uk-now-cloud-newsroom",
  BRANCH: "main",
  DATA_BASE: "",
  API_BASE: "",
  WORKFLOW: "daily.yml",
};
