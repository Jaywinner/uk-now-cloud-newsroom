# UK NOW — Cloud Newsroom MVP

A mobile-first, approval-gated UK news production system.

## What this release does

- Mobile dashboard served by Cloudflare Pages.
- Cloudflare Worker API protected by an admin bearer token.
- Cloudflare D1 stores stories, production jobs, videos and approval decisions.
- Cloudflare R2 stores rendered MP4 files.
- GitHub Actions runs the daily news pipeline and supports manual runs.
- RSS collection, Gemini-assisted script generation, Remotion rendering and FFmpeg validation.
- Two editions per run: a landscape briefing and a vertical short, each with its own narration.
- Videos remain unpublished until an authenticated human approval.

## Honest MVP limitations

This is a deployable foundation, not a finished premium AI newsroom:

- The Remotion composition uses a branded studio layout, headlines, lower thirds and narration audio. It does not animate a photorealistic talking avatar or lip-sync.
- `remotion/public/presenter.png` is reserved for a future static presenter portrait. The current composition does not reference it yet.
- Narration uses `espeak-ng` (free, offline, British English). It is intelligible but robotic. Piper or a hosted TTS provider can replace it later.
- The workflow refuses to queue a video with no audio track; it does not publish silent videos.
- The pipeline collects RSS metadata and uses Gemini to draft scripts. It does not bypass paywalls or copy complete articles.
- `POST /api/run` records a production job in D1 but does not call GitHub Actions. The Worker has no GitHub token, so trigger the workflow manually (or add a repository-dispatch integration).
- TikTok direct publishing is not included. Approved vertical MP4s can be downloaded for manual upload. TikTok API access requires app approval.
- The `/media/` endpoint is public by object key so the dashboard can preview drafts in a new tab. Treat draft URLs as unlisted, not private. Add signed URLs or an authenticated proxy before handling sensitive footage.
- Free quotas are limited and can change. GitHub Actions scheduled jobs may be delayed. Cloudflare and Gemini free tiers are not unlimited.

## Architecture

- `frontend/`: static mobile-first dashboard (Cloudflare Pages)
- `worker/`: Cloudflare Worker API
- `worker/schema.sql`: D1 schema
- `worker/test/`: Worker route tests (`node --test`)
- `pipeline/`: RSS collection, script generation and upload
- `remotion/`: landscape and vertical video compositions
- `.github/workflows/daily.yml`: scheduled and manual production

## How video timing works

`remotion/src/timeline.js` estimates each segment from its narration word count
(about 2.5 words per second, matching `espeak-ng -s 148`). `calculateMetadata`
then reads the real narration duration with `getAudioDurationInSeconds` and
scales every segment proportionally to that duration. The composition length
therefore matches the voice track instead of leaving a silent tail or cutting
the narration off.

Each edition has its own narration file:

- `remotion/public/narration-landscape.mp3` for `UKNowLandscape`
- `remotion/public/narration-vertical.mp3` for `UKNowVertical`

The pipeline writes `output/narration-landscape.txt` and
`output/narration-vertical.txt`; the workflow turns each into MP3.

## Deployment

### 1. Create Cloudflare resources

Create a Cloudflare account, then:

1. Create a D1 database named `uk-now-db`.
2. Create an R2 bucket named `uk-now-media`.
3. Create a Worker named `uk-now-api`.
4. Create a Pages project for the `frontend` directory.

Install Wrangler locally:

```bash
npm install -g wrangler
wrangler login
```

### 2. Configure the Worker

Edit `worker/wrangler.toml` and replace the D1 database ID with your actual ID.

Apply the schema:

```bash
cd worker
wrangler d1 execute uk-now-db --remote --file=schema.sql
```

Set secrets:

```bash
wrangler secret put ADMIN_TOKEN
wrangler secret put GEMINI_API_KEY
```

`GEMINI_API_KEY` is optional in the Worker; the pipeline uses its own GitHub secret.

Deploy:

```bash
wrangler deploy
```

Copy the deployed Worker URL.

### 3. Deploy the dashboard

In Cloudflare Pages:

- Connect the GitHub repository.
- Set the root directory to `frontend`.
- Build command: leave empty.
- Output directory: `/` (or use direct upload of the folder).

This is a static site with no build step, so edit `frontend/config.js` and set
`API_BASE` to your Worker URL before deploying, e.g.
`https://uk-now-api.YOUR-SUBDOMAIN.workers.dev`. A Pages environment variable is
not injected into static JavaScript automatically.

Open the Pages URL on your phone. Sign in using the same `ADMIN_TOKEN` set on the Worker. Add the page to your Android home screen using Chrome > menu > Add to Home screen.

### 4. Configure GitHub Actions

Push this project to a GitHub repository. The workflow must live at
`.github/workflows/daily.yml` in the repository root. In repository
Settings > Secrets and variables > Actions, add:

- `UKNOW_API_URL`: deployed Worker URL
- `UKNOW_ADMIN_TOKEN`: same value as Worker `ADMIN_TOKEN`
- `GEMINI_API_KEY`: Gemini API key (free tier, subject to quotas)

Enable GitHub Actions. The workflow runs daily at 06:00 UTC (06:00 UK in winter; 07:00 BST in summer). Change the cron if desired. You can also run it from Actions > UK NOW Daily Newsroom > Run workflow.

For a private repository, GitHub Actions minutes are limited by the account plan. Public repositories have different hosted-runner terms. Check current GitHub usage policies before relying on daily rendering.

### 5. Presenter image and voice

- The composition currently uses a branded studio graphic, not a presenter portrait.
- `remotion/public/presenter.png` is reserved for a future static portrait. Do not use a real person's likeness without permission.
- Narration uses `espeak-ng`. To use Piper or a hosted TTS provider, replace the narration step in `.github/workflows/daily.yml` and keep the output filenames.
- Without a narration file, the render falls back to text timing and omits audio. The workflow's FFmpeg validation then fails, so a silent video is never queued.

### 6. Human approval

The dashboard lists videos as `pending`. Open a video, review it and approve it. Approval is recorded in D1. This MVP does not automatically publish to social platforms. The approved video can be downloaded from the dashboard.

## Security

- Keep `ADMIN_TOKEN` and API keys private.
- Do not commit `.env` files, `.dev.vars`, credentials or voice models.
- Use a long random admin token.
- The dashboard keeps the token in session storage, not local storage.
- Rotate the token if it is exposed.
- The `/media/` endpoint is public by object key. Anyone with a draft URL can view that draft. Use unguessable ids (the workflow adds a timestamp) and do not treat the URL as a secret.
- For a public production launch, add stronger user authentication, rate limiting, audit logging and platform-specific publishing review.

## Local development

Worker routes (no Cloudflare account needed):

```bash
cd worker
npm test
```

Worker against local D1/R2:

```bash
cd worker
cp .dev.vars.example .dev.vars   # edit ADMIN_TOKEN if you like
npm install
npx wrangler dev
```

Remotion:

```bash
cd remotion
npm install
npm run studio
```

The Studio works without narration files; it falls back to text-based timing.

Pipeline:

```bash
python -m pip install -r pipeline/requirements.txt
UKNOW_API_URL=http://127.0.0.1:8787 UKNOW_ADMIN_TOKEN=dev-token python pipeline/run.py
```

To render locally with voice, generate narration first:

```bash
espeak-ng -v en-gb -s 148 -f output/narration-landscape.txt -w /tmp/narration-landscape.wav
ffmpeg -y -i /tmp/narration-landscape.wav remotion/public/narration-landscape.mp3
espeak-ng -v en-gb -s 148 -f output/narration-vertical.txt -w /tmp/narration-vertical.wav
ffmpeg -y -i /tmp/narration-vertical.wav remotion/public/narration-vertical.mp3
cd remotion
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json
```
