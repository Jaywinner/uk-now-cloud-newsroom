# AGENTS.md

UK NOW is an approval-gated UK news video pipeline. GitHub Actions collects RSS
news and renders two editions with Remotion. Netlify hosts the dashboard and a
serverless API (Functions + Blobs) for login, approvals and job records. Videos
live on a force-pushed `media` branch; dashboard JSON lives on `main`.

## Commands

```bash
# Netlify function syntax
node --check netlify/functions/api.mjs

# Approval script tests
python -m unittest discover -s scripts -p 'test_*.py'

# Python syntax
python -m py_compile pipeline/run.py scripts/*.py

# Worker route tests (optional backend)
cd worker && npm test

# Frontend locally
python3 -m http.server 12000 --directory frontend
# or full functions/Blobs locally
netlify dev

# Remotion
cd remotion && npm install
npm run studio
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json

# Pipeline (writes output/, no API required)
python pipeline/run.py
```

## Conventions

- Frontend and functions are dependency-light vanilla JavaScript. Do not add a
  framework unless explicitly requested.
- `frontend/config.js` selects the mode:
  - `netlify` (default): static JSON from GitHub raw + `/api/*` Netlify Function.
  - `github`: static JSON + GitHub Issues approvals, no backend.
  - `worker`: optional Cloudflare Worker API; set `API_BASE`.
- `frontend/data/*.json` is the dashboard data written by the daily workflow.
  The Netlify frontend reads it from `raw.githubusercontent.com` on `main`.
- `netlify.toml` skips builds when only `frontend/data` changes. Keep that
  behavior so daily production does not spend Netlify deploy credits.
- The daily workflow force-pushes the `media` branch with only the latest two
  MP4s. Do not store videos in `main`.
- The Netlify Function stores approval decisions in the `uknow` Blobs store.
  Keep the API contract: `GET /api/decisions`, `POST /api/approve`,
  `POST /api/run`.
- `worker/test/worker.test.mjs` uses an in-memory fake for D1/R2. Keep the fake
  in sync with the SQL strings in `worker/src/index.js`.
- Remotion timing lives in `remotion/src/timeline.js`; `calculateMetadata` in
  `remotion/src/index.jsx` overrides `durationInFrames` from the narration audio.
- The pipeline writes per-edition narration text: `output/narration-landscape.txt`
  and `output/narration-vertical.txt`. The workflow converts them to
  `remotion/public/narration-<format>.mp3`.
- Without `GEMINI_API_KEY`, the pipeline uses `fallback_script` in
  `pipeline/run.py`; keep that path working.
- Never commit `.dev.vars`, `output/`, `remotion/out/` or generated narration audio.
- Keep `README.md` accurate; it documents the real limitations of the MVP.
