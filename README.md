# UK NOW — Cloud Newsroom MVP

A mobile-first, approval-gated UK news production system that runs on free GitHub and Netlify services.

## What this does

- GitHub Actions collects UK news, drafts a script, renders a landscape briefing and a vertical short, and publishes them.
- Netlify hosts the mobile dashboard and a serverless API for login, approvals and production requests.
- Netlify Blobs stores approval decisions and job records. There is no database to create and no database ID to copy.
- A `latest` GitHub Release holds the latest two MP4s as assets. GitHub serves them inline, with range requests.
- The dashboard reads stories and video metadata from the `main` branch, so daily data updates do not trigger Netlify deploys.
- The only required Netlify setting is `ADMIN_TOKEN`, a password you choose.
- Gemini is optional. With `GEMINI_API_KEY`, Gemini writes the script and narrates it with Gemini TTS. Without it, the pipeline writes a headline-based script from the RSS summaries and falls back to `espeak-ng`.

## Architecture

```mermaid
flowchart LR
  A[GitHub Actions<br/>daily.yml] --> B[Python pipeline<br/>RSS + optional Gemini]
  B --> C[Remotion<br/>landscape + vertical]
  C --> D[latest release<br/>MP4 assets]
  B --> E[main branch<br/>frontend/data JSON]
  E --> F[Netlify dashboard]
  D --> F
  F --> G[Netlify Function<br/>login + approvals]
  G --> H[(Netlify Blobs)]
  E --> G
```

```text
.
├── frontend/            # static dashboard, PWA and data JSON
├── netlify/functions/   # serverless API (auth, approvals, job records)
├── pipeline/            # RSS collection + optional Gemini script
├── remotion/            # landscape + vertical compositions
├── scripts/             # data updates + approval automation
├── worker/              # optional Cloudflare Worker backend
└── .github/workflows/   # daily production, GitHub-mode approvals, CI
```

## Deploy in four steps

No database, storage bucket, Worker, or resource ID.

1. **Create a Netlify site.** Sign in with GitHub, choose **Add new site → Import an existing project**, and select this repository. Netlify reads `netlify.toml` automatically: it publishes `frontend` and deploys the function from `netlify/functions`. There is no build command.
2. **Set the admin password.** In Netlify, open **Site configuration → Environment variables** and add `ADMIN_TOKEN`. A long random value is safest; for a private MVP, `admin` works but is weak.
3. **Deploy.** Netlify installs `@netlify/blobs` and deploys the site. Open the Netlify URL on your phone and sign in with `ADMIN_TOKEN`.
4. **Run production.** The workflow runs automatically every 6 hours (00:00, 06:00, 12:00 and 18:00 UTC). To make an immediate edition, open **Actions → UK NOW Daily Newsroom → Run workflow**. Add the repository secret `GEMINI_API_KEY` first for the Gemini script and voice; without it, the headline fallback and `espeak-ng` are used.

After the first run, the dashboard shows the edition. On Android Chrome use **Add to Home screen**; on iPhone Safari use **Share → Add to Home Screen**.

The first production run creates the `latest` GitHub Release automatically. Do not delete it.

If you rename the repository or fork it, update `REPO` in `frontend/config.js` to the new `owner/repo`.

## Approving a video

1. Sign in to the dashboard with `ADMIN_TOKEN`.
2. Tap **Approve** or **Reject** under a video.
3. The Netlify Function records the decision in Netlify Blobs.
4. Tap **Refresh**. The status and pending count update.

The API uses a timing-safe comparison and rejects requests without the token. The static page and the JSON files are public; the videos are public too. Do not use sensitive or embargoed footage in this mode.

## How the data and videos move

The production workflow:

1. Collects RSS stories and writes `output/stories.json`.
2. Drafts a script with Gemini, or with the headline fallback when no key is set.
3. Generates narration with Gemini TTS, falling back to `espeak-ng` if the key is missing or the TTS call fails.
4. Renders `uk-now-landscape.mp4` and `uk-now-vertical.mp4` with animated backgrounds, story images, a headline ticker and a waveform.
5. Uploads `uk-now-landscape.mp4` and `uk-now-vertical.mp4` as assets on the `latest` GitHub Release.
6. Writes `frontend/data/stories.json` and `frontend/data/videos.json` and commits them to `main`.

The dashboard fetches:

- `https://raw.githubusercontent.com/<owner>/<repo>/main/frontend/data/stories.json`
- `https://raw.githubusercontent.com/<owner>/<repo>/main/frontend/data/videos.json`
- `https://github.com/<owner>/<repo>/releases/download/latest/uk-now-landscape.mp4`

The JSON fetch is cache-busted with a query string. The `latest` release only keeps the latest edition, so the repository does not accumulate old video files. Earlier JSON versions remain in the `main` history.

`netlify.toml` sets an `ignore` command that skips Netlify builds when only `frontend/data` changes. Daily production therefore does not spend Netlify deploy credits.

## Free-plan notes

- **Netlify Free:** as of late 2026, new accounts receive 300 credits per month. Production deploys cost 15 credits each, bandwidth costs 20 credits/GB, and function compute costs 10 credits/GB-hour. Data-only commits are skipped by the `ignore` command, so a scheduled pipeline does not consume deploy credits. The initial deploy and code changes do. The videos are served by GitHub, not Netlify, which keeps bandwidth low. Check Netlify's current pricing before relying on the free plan.
- **GitHub Actions:** free for public repositories. This repository is public. Private repositories have limited included minutes.
- **GitHub Releases:** the latest two MP4s are public release assets. No extra account or storage charge. GitHub's fair-use and release limits still apply.
- **Gemini:** optional. With `GEMINI_API_KEY`, Gemini writes the script and provides the natural TTS voice. The free tier has quotas. Without the key, the pipeline uses the headline fallback and `espeak-ng`.
- **`espeak-ng`:** free and local; fallback only. It is intelligible but robotic.

Free tiers change. Verify current terms before a production launch.

## Honest MVP limitations

- The dashboard and videos are public in the default Netlify mode. Use the optional Worker backend or a private deployment for embargoed material.
- Without `GEMINI_API_KEY`, narration falls back to `espeak-ng`, which is robotic. Add the key to use Gemini TTS.
- The Remotion composition uses animated gradients, RSS story images with a slow Ken Burns move, kinetic headlines, a headline ticker and a waveform. It is not a photorealistic avatar or lip-sync.
- Story images come from RSS `media:thumbnail`, `media:content` or enclosure fields. They remain the publishers' copyright. Review rights before public distribution.
- The pipeline uses RSS metadata and summaries. It does not bypass paywalls or copy complete articles.
- Approved videos are not published to social platforms. Download the MP4 and upload manually.
- The `Start news production` button records a job in Netlify Blobs; it does not dispatch GitHub Actions. The workflow runs automatically every 6 hours; use the Actions tab only for an immediate edition.
- GitHub Actions scheduled jobs can be delayed. The workflow runs every 6 hours at 00:00, 06:00, 12:00 and 18:00 UTC.
- The dashboard shows the latest edition. The `latest` release assets are replaced on every run.

## Optional modes

### GitHub-only fallback

Set `MODE: "github"` in `frontend/config.js`, enable **Settings → Pages → Deploy from a branch → `main` / `frontend`**, and use GitHub Issues for approvals. In this mode the Approve/Reject buttons open a prefilled issue; `.github/workflows/approval.yml` records the decision and closes it. Only the repository owner's issues are accepted. This mode needs no Netlify account, but it has no login and stores approvals in the JSON file.

### Cloudflare Worker backend

The `worker/` directory contains the original Worker API, D1 schema and route tests. It is optional and is not used by the default workflow. To use it, set `MODE: "worker"` and `API_BASE` in `frontend/config.js`, deploy the Worker, and add an upload step to `.github/workflows/daily.yml`. The Worker tests run in CI.

## Local development

Frontend:

```bash
python3 -m http.server 12000 --directory frontend
```

The default Netlify mode reads data from GitHub raw and calls `/api/decisions` on the same origin. For a full local test, use the Netlify CLI:

```bash
npm install -g netlify-cli
netlify dev
```

`netlify dev` serves the static site and the function. Netlify Blobs may require a linked site for local writes; the deployed site is the simplest end-to-end test.

Pipeline (no Worker or API needed):

```bash
python -m pip install -r pipeline/requirements.txt
python pipeline/run.py
```

Without `GEMINI_API_KEY`, the pipeline uses the headline fallback. It writes `output/script.json`, `output/stories.json`, the Remotion props and the narration text.

Generate narration from the text files:

```bash
python scripts/generate_narration.py
```

The script uses Gemini TTS when `GEMINI_API_KEY` is set, otherwise `espeak-ng`. Both paths need `ffmpeg`; install `espeak-ng` and `ffmpeg` first if you use the fallback.

### Gemini TTS voice

Set `GEMINI_API_KEY` in **GitHub → Settings → Secrets and variables → Actions → Secrets**. The narration step tries `GEMINI_TTS_MODEL`, then `gemini-2.5-flash-preview-tts` and `gemini-2.5-pro-preview-tts`, with the `Kore` voice by default. Override it with repository variables:

- `GEMINI_TTS_VOICE`: `Kore`, `Puck`, `Charon`, `Aoede`, `Fenrir`, `Leda`, `Orus` or `Zephyr`.
- `GEMINI_TTS_MODEL`: defaults to `gemini-2.5-flash-preview-tts`.
- `GEMINI_MODEL`: text model for the script. The pipeline tries it, then `gemini-flash-latest`, `gemini-2.5-flash`, `gemini-2.0-flash` and `gemini-1.5-flash`.

If a model is unavailable, the pipeline tries the next one. If the key or all models fail, the workflow falls back to the headline script and `espeak-ng` so the edition still publishes.

Update dashboard data locally:

```bash
GITHUB_REPOSITORY=owner/repo GITHUB_RUN_ID=local python scripts/update_newsroom.py
```

Approval script tests:

```bash
python -m unittest discover -s scripts -p 'test_*.py'
```

Worker tests and Netlify syntax:

```bash
cd worker && npm test
node --check netlify/functions/api.mjs
```

Remotion:

```bash
cd remotion
npm install
npm run studio
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json --crf=24 --audio-bitrate=192k
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json --crf=24 --audio-bitrate=192k
```

## Video look

The composition uses a dark navy and gold newsroom palette, animated gradient orbs and a grid, RSS story images with a slow Ken Burns move, a word-by-word headline reveal, a source chip, a waveform, a scrolling "more headlines" ticker, a global progress bar and an animated intro/outro. If a story has no usable image, the animated gradient is used instead. The pipeline validates image URLs before rendering and upgrades BBC thumbnails to 1280px.

## How video timing works

`remotion/src/timeline.js` estimates each segment from its narration word count
(roughly 2.5 words per second). `calculateMetadata` then reads the real narration
duration with `getAudioDurationInSeconds` and scales every segment proportionally
to that duration. The composition length therefore matches the voice track
instead of leaving a silent tail or cutting the narration off.

Each edition has its own narration file:

- `remotion/public/narration-landscape.mp3` for `UKNowLandscape`
- `remotion/public/narration-vertical.mp3` for `UKNowVertical`

The pipeline writes `output/narration-landscape.txt` and
`output/narration-vertical.txt`; `scripts/generate_narration.py` turns each into
MP3 with Gemini TTS, falling back to `espeak-ng`.

## Security

- Keep `ADMIN_TOKEN` and `GEMINI_API_KEY` private. Never commit `.env`, `.dev.vars` or credentials.
- Use a long random admin token and rotate it if it is exposed.
- The Netlify function compares tokens in constant time and rejects unauthenticated requests.
- The default dashboard is public. Do not put sensitive footage in a public repository.
- The GitHub-only mode accepts approval issues only from the repository owner.
- The release assets are public by design. Treat the `latest` release as public content.
