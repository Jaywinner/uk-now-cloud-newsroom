# AGENTS.md

UK NOW is an approval-gated UK news video pipeline. GitHub Actions collects RSS
news and renders two editions with Remotion. Netlify hosts the dashboard and a
serverless API (Functions + Blobs) for login, approvals and job records. Videos
live as assets on the `latest` GitHub Release; dashboard JSON lives on `main`.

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
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json --crf=24 --audio-bitrate=192k
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json --crf=24 --audio-bitrate=192k

# Pipeline (writes output/, no API required)
python pipeline/run.py

# Narration (Gemini TTS when GEMINI_API_KEY is set, espeak-ng fallback)
python scripts/generate_narration.py
```

## Conventions

- Frontend and functions are dependency-light vanilla JavaScript. Do not add a
  framework unless explicitly requested.
- `frontend/config.js` selects the mode:
  - `netlify` (default): static JSON from GitHub raw + `/api/*` Netlify Function.
  - `github`: static JSON + GitHub Issues approvals, no backend.
  - `worker`: optional Cloudflare Worker API; set `API_BASE`.
- `frontend/data/*.json` is the dashboard data written by the production workflow.
  The Netlify frontend reads it from `raw.githubusercontent.com` on `main`.
- `netlify.toml` skips builds when only `frontend/data` changes. Keep that
  behavior so scheduled production does not spend Netlify deploy credits.
- The production workflow uploads only the latest two MP4s to the `latest` GitHub
  Release. Do not store videos in `main`.
- `scripts/upload_youtube.py` is optional. It uses `YOUTUBE_CLIENT_ID`,
  `YOUTUBE_CLIENT_SECRET` and `YOUTUBE_REFRESH_TOKEN`, and skips cleanly when
  they are missing. Defaults: landscape only, `private`, every 4 hours. The
  YouTube Data API quota is 1,600 units per upload, so the default project allows
  about six uploads/day. The helper `scripts/youtube_auth.py` obtains the refresh
  token. A manual run bypasses the 4-hour cadence. The upload step is
  `continue-on-error`; a YouTube failure must not block the dashboard.
- `scripts/update_newsroom.py` adds `youtube_url` to `videos.json` from
  `output/youtube.json` when an upload succeeded.
- The Netlify Function stores approval decisions in the `uknow` Blobs store.
  Keep the API contract: `GET /api/decisions`, `POST /api/approve`,
  `POST /api/run`.
- `worker/test/worker.test.mjs` uses an in-memory fake for D1/R2. Keep the fake
  in sync with the SQL strings in `worker/src/index.js`.
- Remotion timing lives in `remotion/src/timeline.js`; `calculateMetadata` in
  `remotion/src/index.jsx` overrides `durationInFrames` from the narration audio.
- `scripts/generate_narration.py` turns the per-edition text into MP3 with Gemini
  TTS (voice `Kore` by default). It tries `GEMINI_TTS_MODEL`, then
  `gemini-2.5-flash-preview-tts` and `gemini-2.5-pro-preview-tts`. Override the
  voice with `GEMINI_TTS_VOICE`. If the key or all models fail, it falls back to
  `espeak-ng` so the workflow still publishes.
- `pipeline/run.py` tries `GEMINI_MODEL`, then `gemini-flash-latest`,
  `gemini-2.5-flash`, `gemini-2.0-flash` and `gemini-1.5-flash` for the script.
  If all fail, `main()` catches the error and uses `fallback_script`.
- `pipeline/run.py` collects story images from RSS `media:thumbnail`,
  `media:content`, enclosures or inline HTML, validates them, and upgrades BBC
  thumbnails to 1280px. Remotion uses `image_url` for the Ken Burns background.
- The composition in `remotion/src/news.jsx` uses animated gradients, orbs, a
  grid, story images, kinetic headlines, a ticker, a waveform, a progress bar
  and animated intro/outro. Keep the layout safe for 1080x1920 and 1920x1080.
- The production workflow uses CRF 24 and 192 kbps audio.
  The `latest` release keeps only the latest two MP4s.
- Without `GEMINI_API_KEY`, the pipeline uses `fallback_script` in
  `pipeline/run.py` and `espeak-ng` narration; keep that path working.
- Never commit `.dev.vars`, `output/`, `remotion/out/` or generated narration audio.
- Keep `README.md` accurate; it documents the real limitations of the MVP.
