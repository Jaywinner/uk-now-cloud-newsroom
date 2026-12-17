// Optional manual dispatch helper. GitHub Actions owns the production schedule.
const DEFAULT_REPO = "Jaywinner/uk-now-cloud-newsroom";
const DEFAULT_WORKFLOW = "daily.yml";
const DEFAULT_BRANCH = "main";

export function slotForHour(hour) {
  if (hour < 8) return "6";
  if (hour < 14) return "12";
  return "18";
}

export async function dispatchProduction(slot, { fetchImpl = fetch, env = process.env } = {}) {
  const repo = env.GITHUB_REPO || DEFAULT_REPO;
  const token = env.GITHUB_TOKEN || "";
  if (!token) throw new Error("GITHUB_TOKEN is not configured");
  const workflow = env.GITHUB_WORKFLOW || DEFAULT_WORKFLOW;
  const branch = env.GITHUB_BRANCH || DEFAULT_BRANCH;
  const response = await fetchImpl(
    `https://api.github.com/repos/${repo}/actions/workflows/${workflow}/dispatches`,
    {
      method: "POST",
      headers: {
        Authorization: `Bearer ${token}`,
        Accept: "application/vnd.github+json",
        "Content-Type": "application/json",
        "X-GitHub-Api-Version": "2022-11-28",
      },
      body: JSON.stringify({ ref: branch, inputs: { scheduled_slot: slot } }),
    },
  );
  if (!response.ok) {
    throw new Error(`GitHub dispatch failed: ${response.status} ${await response.text()}`);
  }
  return `https://github.com/${repo}/actions/workflows/${workflow}`;
}

export async function main({ now = new Date(), argv = process.argv, env = process.env } = {}) {
  const slot = argv[2] || slotForHour(now.getUTCHours());
  const url = await dispatchProduction(slot, { env });
  console.log(`Dispatched UK NOW slot ${slot}: ${url}`);
  return slot;
}

if (import.meta.url === `file://${process.argv[1]}`) {
  main().catch((error) => {
    console.error(`UK NOW production dispatch failed: ${error.message}`);
    process.exitCode = 1;
  });
}
