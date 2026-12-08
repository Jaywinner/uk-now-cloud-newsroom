# AGENTS.md

UK NOW is an approval-gated UK news video pipeline: Cloudflare Pages dashboard,
Cloudflare Worker + D1 + R2 API, GitHub Actions pipeline, Gemini scripts, Remotion
renders.

## Commands

```bash
# Worker route tests (plain Node, no Cloudflare account needed)
cd worker && npm test

# Python syntax check
python -m py_compile pipeline/run.py

# Remotion Studio / render
cd remotion && npm install
npm run studio
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json

# Local Worker
cd worker && cp .dev.vars.example .dev.vars && npx wrangler dev

# Pipeline (requires a running Worker and env vars)
UKNOW_API_URL=http://127.0.0.1:8787 UKNOW_ADMIN_TOKEN=dev-token python pipeline/run.py
```

## Conventions

- Frontend and Worker are dependency-light vanilla JavaScript. Do not add a
  framework unless explicitly requested.
- `worker/test/worker.test.mjs` uses an in-memory fake for D1/R2. Keep the fake in
  sync with the SQL strings in `worker/src/index.js`.
- Remotion timing lives in `remotion/src/timeline.js`; `calculateMetadata` in
  `remotion/src/index.jsx` overrides `durationInFrames` from the narration audio.
- The pipeline writes per-edition narration text: `output/narration-landscape.txt`
  and `output/narration-vertical.txt`. The workflow converts them to
  `remotion/public/narration-<format>.mp3`.
- Never commit `.dev.vars`, `output/`, `remotion/out/` or generated narration audio.
- Keep `README.md` accurate; it documents the real limitations of the MVP.
