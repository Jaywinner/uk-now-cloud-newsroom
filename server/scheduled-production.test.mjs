import assert from "node:assert/strict";
import test from "node:test";
import { config, dispatchProduction, slotForHour } from "../netlify/functions/scheduled-production.mjs";

test("Netlify registers the scheduler at 05:00, 11:00 and 17:00 UTC", () => {
  assert.equal(config.schedule, "0 5,11,17 * * *");
});

test("slotForHour maps the three scheduler times", () => {
  assert.equal(slotForHour(5), "6");
  assert.equal(slotForHour(11), "12");
  assert.equal(slotForHour(17), "18");
});

test("slotForHour tolerates a late invocation", () => {
  assert.equal(slotForHour(6), "6");
  assert.equal(slotForHour(12), "12");
  assert.equal(slotForHour(18), "18");
});

test("dispatchProduction sends the slot to the GitHub workflow", async () => {
  let captured;
  const fetchImpl = async (url, options) => {
    captured = { url, options };
    return new Response(null, { status: 204 });
  };
  const url = await dispatchProduction("12", {
    fetchImpl,
    env: {
      GITHUB_TOKEN: "token",
      GITHUB_REPO: "owner/repo",
      GITHUB_WORKFLOW: "daily.yml",
    },
  });
  assert.equal(
    captured.url,
    "https://api.github.com/repos/owner/repo/actions/workflows/daily.yml/dispatches",
  );
  assert.equal(JSON.parse(captured.options.body).inputs.scheduled_slot, "12");
  assert.equal(captured.options.headers.Authorization, "Bearer token");
  assert.equal(url, "https://github.com/owner/repo/actions/workflows/daily.yml");
});

test("dispatchProduction fails loudly without a token", async () => {
  await assert.rejects(
    dispatchProduction("6", { fetchImpl: async () => new Response(null), env: {} }),
    /GITHUB_TOKEN/,
  );
});
