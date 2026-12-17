const DEFAULT_REPO = "Jaywinner/uk-now-cloud-newsroom";
const DEFAULT_WORKFLOW = "daily.yml";

export function slotForHour(hour) {
  if (hour < 8) return "6";
  if (hour < 14) return "12";
  return "18";
}

export async function dispatchProduction(slot, { fetchImpl = fetch, env = process.env } = {}) {
  const repo = env.GITHUB_REPO || DEFAULT_REPO;
  const token = env.GITHUB_TOKEN || "";
  if (!token) throw new Error("GITHUB_TOKEN is not configured in Netlify");
  const workflow = env.GITHUB_WORKFLOW || DEFAULT_WORKFLOW;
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
      body: JSON.stringify({ ref: "main", inputs: { scheduled_slot: slot } }),
    },
  );
  if (!response.ok) {
    throw new Error(`GitHub dispatch failed: ${response.status} ${await response.text()}`);
  }
  return `https://github.com/${repo}/actions/workflows/${workflow}`;
}

export default async () => {
  const slot = slotForHour(new Date().getUTCHours());
  try {
    const url = await dispatchProduction(slot);
    console.log(`Dispatched UK NOW slot ${slot}: ${url}`);
  } catch (error) {
    console.error(`UK NOW scheduled dispatch failed: ${error.message}`);
    throw error;
  }
};

export const config = { schedule: "0 5,11,17 * * *" };
