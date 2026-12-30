# UK NOW — Cloud Newsroom MVP

A mobile-first, auto-publishing UK news production system with a post-publish review queue, running on free GitHub and Render services.

## What this does

- GitHub Actions collects UK news, drafts a script, renders a long-form landscape briefing and a vertical short, and publishes them.
- Render hosts the responsive newsroom dashboard and the Node API (`server/index.mjs`) for login, approvals, one-click production dispatch and YouTube requests.
- The Render service stores approval decisions and job records in a local JSON file at `UKNOW_DATA_DIR`; see the Render section for the free-plan caveat.
- The Research desk can search a UK publication date range, verify each publisher's own date, choose a specific story, or let Gemini rank the best stories for reach and engagement. It dispatches a focused research video with a matching Short.
- A `latest` GitHub Release holds the latest two MP4s as assets. GitHub serves them inline, with range requests.
- YouTube upload is optional. With OAuth credentials, the workflow publishes each rendered video to your channel immediately; without them, it skips the upload and keeps the dashboard and release working. Production is triggered entirely by GitHub Actions: four attempts per slot (03:00, 03:40, 04:20 and 05:00 UTC for the morning; 09:00, 09:40, 10:20 and 11:00 for midday; 15:00, 15:40, 16:20 and 17:00 for evening). The first successful trigger publishes; later attempts detect the slot and skip. The midday slot is Short-only. That is two long-form editions plus three Shorts per day, public by default and marked as synthetic media.
- The vertical Short is a clean paper-style briefing built for retention: a wry 5-12 word cold open, a short context line, up to three story chapters, and a direct comment-and-follow close. The daily Short targets 50-60 seconds and uses its own short title, thumbnail text, intro, comment question and outro instead of the long bulletin copy. It renders at 1620x2880 by scaling the 1080x1920 composition 1.5x with a 24 Mbps target, a bundled Inter typeface and no downscale, so text stays sharp after YouTube re-encodes it. Each chapter shows one story headline, one factual detail, one source line and a category accent; when story images are enabled it adds one focused image. The masthead sits just below the top edge and the headline block sits in the upper-middle safe area, clear of the bottom Shorts metadata. It deliberately omits the old briefing list, next-story tease, action rail, progress chrome and giant chapter numbers, so the viewer sees only the story being discussed.
- The daily edition is UK-news-first: current BBC News, Sky News, politics, economy, health, local, technology, weather and sport stories are ranked together, with sport capped at two stories per edition so it informs the mix without taking over. BBC Sport and Sky Sports are still collected, and Google Trends plus X/Twitter UK search demand is used to sharpen hooks and tags. The growth agent closes the loop from YouTube performance back into story selection and metadata.
- RSS images are off by default. The videos use original animated category visuals, and the public stories JSON contains headlines, sources and links only. Set `USE_RSS_IMAGES=true` only when you have the rights to the publisher images.
- The dashboard reads stories and video metadata from the `main` branch, so daily data updates do not trigger Render deploys.
- The only required Render setting is `ADMIN_TOKEN`, a password you choose.
- Gemini is preferred for the script and narration. With `GEMINI_API_KEY`, Gemini writes the script and narrates it with Gemini TTS. Narration is Gemini-only: if the TTS quota is exhausted, the run fails instead of switching to a different voice.

## Architecture

```mermaid
flowchart LR
  A[GitHub Actions<br/>daily.yml] --> B[Python pipeline<br/>RSS + optional Gemini]
  B --> C[Remotion<br/>landscape + vertical]
  C --> D[latest release<br/>MP4 assets]
  B --> E[main branch<br/>frontend/data JSON]
  E --> F[Render dashboard]
  D --> F
  F --> G[Render Node API<br/>login + approvals]
  E --> G
  G --> H[(local JSON)]
```

```text
.
├── frontend/            # static dashboard, PWA, legal pages and data JSON
├── server/              # Render dashboard/API server + local decision store
├── shared/              # research RSS/article helpers
├── pipeline/            # RSS collection + optional Gemini script
├── remotion/            # landscape + vertical compositions
├── scripts/             # data updates, approval automation and Render dispatch
├── worker/              # optional Cloudflare Worker backend
├── render.yaml          # Render Blueprint: free dashboard/API web service
└── .github/workflows/   # daily production, growth agent, approvals, CI
```

## Deploy on Render

`render.yaml` defines only the free Node web service for the dashboard, API and research desk. Production scheduling, video rendering and YouTube uploads run in GitHub Actions, so no paid Render cron job is needed.

1. Push this repository to GitHub.
2. In Render, choose **New → Blueprint**, connect the repository, and apply `render.yaml`.
3. Set `GITHUB_TOKEN` on the `uk-now-newsroom` web service. Use a fine-grained token with **Actions: write** and **Contents: read** for this repository. Add `GEMINI_API_KEY` to the web service if you want Gemini to rank research picks; without it the dashboard uses the deterministic growth score. Render generates `ADMIN_TOKEN` for the web service; copy its value from the environment settings.
4. Deploy and open the Render URL. Sign in with `ADMIN_TOKEN`.

GitHub Actions runs `daily.yml` four times per slot. The workflow's `prepare` job checks `frontend/data/videos.json` and `video-history.json` for a video with the same slot and today’s date; later attempts skip when the slot is already published. The optional `scripts/render_dispatch.mjs` helper can dispatch a slot manually with `GITHUB_TOKEN`, but Render no longer runs it.

The web service can stay on Render's free plan. There is no Render cron job and no Render scheduler charge.

Render injects a `render`-mode `config.js`; the dashboard reads JSON from `main` on GitHub, so daily data commits do not need a Render deploy. It also serves `/data/*` for local use and exposes `/api/health`, `/api/decisions`, `/api/approve`, `/api/run`, `/api/research`, `/api/research/pick`, `/api/research/run` and `/api/youtube`. The browser never sees `GITHUB_TOKEN` or `GEMINI_API_KEY`.

The Blueprint ignores `frontend/data/**` in its build filter, so daily data commits do not restart the service; code changes still deploy automatically. `UKNOW_DATA_DIR` defaults to `/tmp/uknow-data` on the free plan. That directory is ephemeral: approval decisions reset when the service restarts or redeploys. For durable decisions, attach a Render disk and set `UKNOW_DATA_DIR` to the mount path. The free service also spins down after inactivity, so the first request can be slow.

The optional overrides are `GITHUB_REPO` (default `Jaywinner/uk-now-cloud-newsroom`), `GITHUB_BRANCH` (default `main`) and `GITHUB_WORKFLOW` (default `daily.yml`).

## Research desk

Open **Research** in the dashboard. You can:

- choose a **Published from** and **Published to** date, then enter a topic and select **Find latest stories**. The search checks Bing News RSS and Google News RSS;
- select **AI pick top stories** to rank the verified results for engagement, views, watch hours and follower growth. With `GEMINI_API_KEY`, Gemini ranks the stories and writes a hook, thumbnail caption and comment prompt for each. Without it, the deterministic growth-editor score still ranks high-interest UK news first, with sport as one category;
- select **Use story** on one result, or paste a public article URL directly;
- select **Create video from AI picks** to use the ranked stories, or **Create video from story** to use one selected story.

The date range defaults to today in the UK (`Europe/London`). The desk does not trust the date printed by an aggregator. It follows Google News redirect links to the publisher, reads the publisher's own Open Graph, JSON-LD or `<time>` metadata, and drops any story whose real publication date is outside the requested range or cannot be verified. This prevents an article from yesterday being labelled as today's news. An explicit article URL is still respected because you chose that source; if you set a date range, it is checked too.

A specific article URL produces a focused 2-4 minute landscape explainer and a focused Short from that one story. A topic without a selected article produces a research briefing from the top three verified results. AI-picked stories are re-fetched and re-checked at production time, so a stale pick cannot slip into the render. The pipeline asks Gemini for research-aware narration and falls back to a headline-based draft if Gemini is unavailable.

The same controls are available as manual workflow inputs: `research_query`, `research_url`, `research_title`, `research_summary`, `research_from`, `research_to` and `research_stories` (a JSON array of `{title, url, source, summary, published_date}` objects). They set `UKNOW_RESEARCH_QUERY`, `UKNOW_RESEARCH_URL`, `UKNOW_RESEARCH_TITLE`, `UKNOW_RESEARCH_SUMMARY`, `UKNOW_RESEARCH_FROM`, `UKNOW_RESEARCH_TO` and `UKNOW_RESEARCH_STORIES` for `pipeline/run.py`. Leave them empty for the normal daily bulletin. Date verification needs no extra API key; AI ranking uses `GEMINI_API_KEY` when it is available.

The Render API authenticates the research endpoints with `ADMIN_TOKEN`. `GET /api/research` accepts `q`, `url`, `from` and `to`; `POST /api/research/pick` accepts `{results, query}` and returns ranked picks; `POST /api/research/run` accepts `research_stories`, `research_from` and `research_to` as well as the single-story fields. Article fetching rejects non-HTTP targets, localhost and private IP ranges; it still fetches public publisher pages, so review the selected source before publishing.

## Approving a video

1. Sign in to the dashboard with `ADMIN_TOKEN`.
2. Tap **Approve** or **Reject** under a video.
3. The Render server records the decision in its local JSON store.
4. Tap **Refresh**. The status and pending count update.

The API uses a timing-safe comparison and rejects requests without the token. The static page and the JSON files are public; the videos are public too. Do not use sensitive or embargoed footage in this mode.

### Email alerts for new editions

`daily.yml` can email you after it commits a new edition to the dashboard. The message includes preview links for the landscape video and Short, the production run, and a button to the review queue. The workflow runs on the retry schedule, but emails default to the 06:00 and 18:00 slots; a manual dispatch sends immediately. The step is skipped when SMTP settings are missing, so email can never block production.

Add these repository secrets under **Settings → Secrets and variables → Actions → Secrets**:

- `APPROVAL_EMAIL_TO` — your email address; comma-separate multiple recipients.
- `SMTP_HOST` — for example `smtp.gmail.com`.
- `SMTP_PORT` — usually `587` for STARTTLS or `465` for SSL.
- `SMTP_USERNAME` — the SMTP account username.
- `SMTP_PASSWORD` — the SMTP password or app password.
- `SMTP_FROM` — the sender address; defaults to `SMTP_USERNAME`.

Optional repository variables:

- `UKNOW_DASHBOARD_URL` — the Render dashboard URL used in the email and feedback sync; set it to include the approval button.
- `APPROVAL_EMAIL_HOURS` — comma-separated UTC hours; defaults to `6,18`. Set `*` to email on every scheduled run.
- `SMTP_SECURITY` — `starttls`, `ssl` or `none`. It defaults to `ssl` on port 465 and `starttls` otherwise.
- `SMTP_TIMEOUT` — connection timeout in seconds; defaults to `30`.

For Gmail, turn on two-step verification and create an app password, then use that app password for `SMTP_PASSWORD`. Do not use your normal Google password.

To preview the message without sending it:

```bash
APPROVAL_EMAIL_DRY_RUN=1 \
UKNOW_DASHBOARD_URL=https://your-dashboard.example \
GITHUB_REPOSITORY=owner/repo \
GITHUB_RUN_ID=123 \
python scripts/notify_approval.py
```

To test the real delivery path without producing a new edition, run **Actions → Test approval email → Run workflow**. It emails the current pending videos using the same repository secrets.

If YouTube OAuth is configured, the workflow uploads each rendered video immediately, before the email. The email is the review alert: record a post-publish decision in the dashboard, then review or manage the public upload in YouTube Studio. To upload only after approval, set `YOUTUBE_PRIVACY_STATUS=private`, leave the YouTube secrets unset, or set `YOUTUBE_UPLOAD_FORMATS` to `none`; use the dashboard upload button after approval.

## How the data and videos move

The production workflow:

1. Collects RSS stories and writes `output/stories.json`.
2. Drafts a script with Gemini, or with the headline fallback when no key is set.
3. Generates narration with Gemini TTS. If Gemini is rate-limited or unavailable, the run fails rather than switching voices.
4. Renders `uk-now-landscape.mp4` as an 8-10 minute long-form bulletin with 8 stories, key points and a why-it-matters line, plus `uk-now-vertical.mp4` as the short. Both use the UK NOW logo, the logo palette (navy, red, blue and white), original category visuals, a headline ticker and a waveform. RSS images are off by default. The vertical renders at 1620x2880 with a 24 Mbps target and the landscape at 1920x1080 with CRF 14, both with 320 kbps audio, quality-100 intermediate frames and BT.709 colour metadata.
5. Uploads `uk-now-landscape.mp4` and `uk-now-vertical.mp4` as assets on the `latest` GitHub Release.
6. Uploads to YouTube immediately after each edition is rendered when the OAuth secrets are configured. The 06:00 and 18:00 slots publish the landscape bulletin and Short; the 12:00 slot publishes the Short only. That is two long-form editions plus three Shorts per day, public by default and marked as synthetic media. A quota error is logged without failing the edition.
7. Writes `frontend/data/stories.json` and `frontend/data/videos.json` and commits them to `main`. The public stories JSON contains headlines, sources and links only; publisher summaries and images are not republished. The JSON includes a `youtube_url` when an upload succeeded.
8. Sends an approval email with dashboard and preview links when the SMTP secrets are configured.

The dashboard fetches:

- `https://raw.githubusercontent.com/<owner>/<repo>/main/frontend/data/stories.json`
- `https://raw.githubusercontent.com/<owner>/<repo>/main/frontend/data/videos.json`
- `https://github.com/<owner>/<repo>/releases/download/latest/uk-now-landscape.mp4`

The JSON fetch is cache-busted with a query string. The `latest` release only keeps the latest edition, so the repository does not accumulate old video files. Earlier JSON versions remain in the `main` history.

`render.yaml` sets `buildFilter.ignoredPaths` for `frontend/data/**`, so daily data commits do not restart the service or trigger a Render deploy.

## Free-plan notes

- **Render Free:** the dashboard/API web service can run on the free plan, but it spins down after inactivity. Scheduling, video rendering and YouTube uploads run in GitHub Actions, so no Render cron job or scheduler charge is needed. The videos are served by GitHub, not Render, which keeps bandwidth low. Check Render's current pricing before relying on the free plan.
- **GitHub Actions:** free for public repositories. This repository is public. Private repositories have limited included minutes.
- **GitHub Releases:** the latest two MP4s are public release assets. No extra account or storage charge. GitHub's fair-use and release limits still apply.
- **Gemini:** preferred for the script and narration. With `GEMINI_API_KEY`, Gemini writes the script and provides the natural TTS voice. The free tier has tight per-minute and daily TTS quotas, so narration segments are grouped into a few requests. If Gemini TTS is rate-limited, the run retries and then fails rather than switching to another voice.
- **YouTube Data API:** free, but the default project quota is 10,000 units per day. Each `videos.insert` upload costs 1,600 units, and captions, thumbnails, comments and playlists add a few hundred more. Production starts on the retry schedule (03:00–05:00, 09:00–11:00 and 15:00–17:00 UTC) and the workflow uploads every rendered video immediately: landscape for the 06:00 and 18:00 slots, plus Shorts for the 06:00, 12:00 and 18:00 slots. That is five uploads per day. Shorts skip captions, the evergreen series playlist, the first comment and the post-upload description update by default so the day stays inside the 10,000-unit quota. Request a quota increase in Google Cloud before increasing `YOUTUBE_SHORTS_UPLOAD_HOURS` or adding production runs.
- **`espeak-ng`:** no longer used. Narration is Gemini TTS only; there is no Edge or espeak fallback.

Free tiers change. Verify current terms before a production launch.

## Honest MVP limitations

- The dashboard and videos are public in the default Render mode. Use the optional Worker backend or a private deployment for embargoed material.
- Without `GEMINI_API_KEY`, the script uses the headline fallback, but narration cannot run. Set `GEMINI_API_KEY` for the richer 8-10 minute long-form and the Gemini voice.
- The Remotion composition uses the UK NOW logo, the logo palette (navy, red, blue and white), original animated category visuals, kinetic headlines, a headline ticker and a waveform. Stories show key points and a why-it-matters line instead of repeating the narration, and the intro and outro use visual cards rather than full paragraphs. It is not a photorealistic avatar or lip-sync.
- RSS images are off by default. Set the repository variable `USE_RSS_IMAGES=true` only when you have the rights to the publisher images; the workflow passes it to the pipeline and the vertical Short then shows one focused story image above the text. Otherwise the videos use original gradients, rings, category graphics and category accents.
- The pipeline uses RSS headlines and summaries as research notes. The public dashboard republishes only headlines, sources and links, not the publisher summaries or images.
- The YouTube upload is public by default through the growth brief and limited to two long-form editions and three Shorts per day. Each rendered video uploads immediately. Review the public upload, the sources and the AI disclosure; set `YOUTUBE_PRIVACY_STATUS=private` if you want to restore a human publishing gate.
- The vertical is the Shorts format. The landscape is the long-form 8-10 minute bulletin, which is the format that can build 4,000 watch hours. Keep the human review after publish; the long-form script is AI-assisted and must be checked. Set `YOUTUBE_PRIVACY_STATUS=private` for pre-publish review. The three-run schedule matches the five daily uploads, so no rendered video waits for a later upload window. See `docs/youtube-compliance.md`.
- YouTube does not let an ordinary channel restrict viewing to the UK. Set your country of residence truthfully; target UK viewers with British English, UK topics, GBP and UK times, then measure the UK share in YouTube Analytics. See `docs/youtube-compliance.md`.
- AI-assisted production is disclosed on screen, in the YouTube description and through the API `containsSyntheticMedia` flag. Keep the disclosure; do not describe the videos as human-written or human-presented.
- The `Start news production` button dispatches `daily.yml` through the Render server and records a job. It needs `GITHUB_TOKEN` with **Actions: write**. Production is triggered by four GitHub Actions attempts per slot; the Actions tab and the dashboard button remain available for an immediate edition.
- GitHub Actions scheduled jobs can be delayed or dropped, so production has four attempts per slot. The first successful trigger wins; later attempts skip when `videos.json` or `video-history.json` already has a video for that slot today. The workflow targets the 06:00, 12:00 and 18:00 upload slots, and the uploader keeps a one-hour grace window as a second line of defence. YouTube uploads default to long-form at 06:00 and 18:00 UTC and Shorts at 06:00, 12:00 and 18:00 UTC.
- The dashboard shows the latest edition. The `latest` release assets are replaced on every run.

## Optional modes

### GitHub-only fallback

Set `MODE: "github"` in `frontend/config.js`, enable **Settings → Pages → Deploy from a branch → `main` / `frontend`**, and use GitHub Issues for approvals. In this mode the Approve/Reject buttons open a prefilled issue; `.github/workflows/approval.yml` records the decision and closes it. Only the repository owner's issues are accepted. This mode needs no Render account, but it has no login and stores approvals in the JSON file.

### Cloudflare Worker backend

The `worker/` directory contains the original Worker API, D1 schema and route tests. It is optional and is not used by the default workflow. To use it, set `MODE: "worker"` and `API_BASE` in `frontend/config.js`, deploy the Worker, and add an upload step to `.github/workflows/daily.yml`. The Worker tests run in CI.

## Local development

Render server and research tests:

```bash
ADMIN_TOKEN=dev PORT=10000 node server/index.mjs
node --test server/*.test.mjs
```

The server serves `frontend/`, injects `render` mode and stores approvals in `.data/decisions.json` unless `UKNOW_DATA_DIR` is set.

Frontend:

```bash
python3 -m http.server 12000 --directory frontend
```

The default Render mode reads data from GitHub raw and calls `/api/decisions` on the same origin. The `ADMIN_TOKEN=dev PORT=10000 node server/index.mjs` command above serves the dashboard and API together; open `http://localhost:10000`.

Pipeline (no Worker or API needed):

```bash
python -m pip install -r pipeline/requirements.txt
python pipeline/run.py
```

Without `GEMINI_API_KEY`, the pipeline can use the headline fallback for the script. It writes `output/script.json`, `output/stories.json`, the Remotion props and the narration text. Narration requires `GEMINI_API_KEY`; there is no Edge or espeak fallback.

Generate narration from the text files:

```bash
python scripts/generate_narration.py
```

Narration uses Gemini TTS (Flash, then Pro). `GEMINI_API_KEY` and `ffmpeg` are required. Segments are grouped into up to six per request to stay inside the free-tier quota, then split back into visual timings by detected pauses, with a word-count fallback. There is no Edge, espeak or other fallback; if both Gemini models fail, the run stops.

### Gemini TTS voice

Set `GEMINI_API_KEY` in **GitHub → Settings → Secrets and variables → Actions → Secrets**. The narration step tries `GEMINI_TTS_MODEL` (default `gemini-3.8-flash-tts`), then `gemini-3.8-flash-lite-tts`, then the legacy `gemini-2.5-pro-preview-tts`, with the warm `Sulafat` voice by default. The Short is narrated first so it gets the Gemini voice before any rate limit; the long-form bulletin follows. Override it with repository variables:

- `GEMINI_TTS_VOICE`: `Sulafat` (default, warm), or `Schedar`, `Achird`, `Algieba`, `Achernar`, `Vindemiatrix`, `Charon`, `Orus`, `Kore`, `Puck`, `Aoede`, `Fenrir`, `Leda` or `Zephyr`.
- `GEMINI_TTS_MODEL`: defaults to `gemini-3.8-flash-tts`.
- `GEMINI_TTS_GROUP_SEGMENTS`: number of narration segments sent in one Gemini TTS request (default 6). Grouping keeps a full edition to two or three requests, which matters on the free tier. Lower it if a long group is rejected.
- `GEMINI_TTS_DELAY`: seconds between Gemini TTS requests (default 7.5, minimum 7.5). The preview endpoint has both per-minute and daily quotas, so the workflow paces requests and groups segments instead of sending one request per segment. Increase it further if the free tier still returns HTTP 429.
- `NARRATION_TARGET_WPM`: the normal newsreader pace target (default 145). Intro and outro run a little slower, stories a little faster, and each segment is gently time-stretched with FFmpeg `atempo` only within 0.97–1.03 so the delivery varies naturally without chipmunk or slow-motion artefacts.
- `GEMINI_MODEL`: text model for the script. The pipeline tries it, then `gemini-flash-latest`, `gemini-2.5-flash`, `gemini-2.0-flash` and `gemini-1.5-flash`.

If a model is unavailable, the pipeline tries the next Gemini model. The chosen model is used for the whole edition, so one bulletin never switches voices halfway through. If both Gemini models fail, the run stops; it does not publish a fallback voice.

### YouTube uploads

The workflow can upload the landscape video, the vertical Short, or both to a YouTube channel. It is skipped when the OAuth secrets are missing, so the dashboard and release keep working without it.

Each upload now uses the full YouTube metadata surface available to the API: an attention-led title, a separate `short_youtube_title` for Shorts, a 3-second spoken and on-screen hook, a 2-4 word thumbnail caption plus a red `thumbnail_badge`, a specific `comment_question`, a description with the hook, story list, sources, location, growth-promotion CTA, rankable search-term line, subscribe CTA and 5 hashtags, UK-focused tags plus growth search terms, Google Trends and YouTube trend terms, chapters for the long video, `en-GB` language, category 25, made-for-kids, synthetic-media, embeddable, licence and public-stats flags, and a `recordingDate`.

The workflow renders a `1280x720` landscape cover and a native `1080x1920` portrait cover for the Short, then uploads them with `thumbnails.set`. It relies on YouTube's automatic captions and does not upload an SRT track. It adds a first comment with an engagement question to the long-form video and adds each video to the daily playlist plus an evergreen `UK NOW | UK News Explained` playlist for long-form and `UK NOW Shorts` for vertical. The landscape description is updated once with the daily playlist link. The Shorts first comment, the series playlist for Shorts and the Shorts description update are off by default to stay inside the YouTube API quota; enable them with the `YOUTUBE_SHORTS_*` variables.

Each day's landscape and Short are added to a daily playlist such as `UK NOW Daily | 9 December 2026`. The playlist is reused if it already exists, so both uploads land in the same place. Daily playlists, thumbnails and comments need the `.../auth/youtube` scope; if you already have a refresh token from the upload-only setup, re-run the helper and replace `YOUTUBE_REFRESH_TOKEN` once. Comments may still return a scope warning if the refresh token was created before that feature; the upload itself continues.

### YouTube growth agent

`scripts/youtube_growth.py` runs daily at 20:30 UTC (or manually through **YouTube growth agent**). It reads channel statistics and recent videos from the YouTube Data API, reads watch time and Shorts views from YouTube Analytics when the token has `yt-analytics.readonly`, scores recent videos by reach and engagement, and writes:

- `frontend/data/youtube-performance.json` for the dashboard panel.
- `frontend/data/growth-brief.json` for the next production run.

The same workflow then writes `frontend/data/comment-insights.json` and
`frontend/data/channel-report.json`.

The brief names priority topics, a UK-news-first angle, hook and thumbnail formulas, a comment-question style, rankable search terms and the main monetisation gap. It also owns the `upload_policy` (public by default, notify subscribers, United Kingdom location, category and language), `discovery` terms and channel `promotion` copy. `pipeline/run.py` reads it before Gemini writes the next edition, so the agent's recommendations change story selection and metadata automatically. `scripts/upload_youtube.py` reads the same brief, so the next upload follows the growth policy without a separate setting. The dashboard shows subscribers, watch hours, Shorts views, the recent 14-day average, trend and confidence, monetisation progress and the current recommendations.

The growth agent also reads **Google Trends GB** on every run through `scripts/trends.py`. It stores a `trend_brief` with the current searches, their linked news headlines, recommended search terms and hashtags. `pipeline/run.py` fetches the trends again at production time, adds today's UK news articles attached to relevant trend searches, and gives those stories a ranking boost. Only trend terms that actually match a selected story are written into the title prompt, description, tags and hashtags. Foreign and entertainment trends are kept out of the news brief so the channel does not attach unrelated celebrity keywords to a UK news video. No API key is needed; the feed is Google's public GB RSS endpoint.

`scripts/twitter_trends.py` adds **X/Twitter UK trends**. Set `TWITTER_BEARER_TOKEN` to use the official X API v2 trends endpoint; `TWITTER_TRENDS_WOEID` overrides the UK WOEID (`23424975`). Without a token it reads the public Trends24 UK page, so the pipeline still gets a current X signal. X trends are search-demand signals: a term is only used when it matches a selected UK story, never to invent or force a story. Subscriber growth is the primary goal: the growth brief now includes a subscriber-conversion scorecard by topic and format, and every script must include one concrete reason to follow plus one ask after the payoff. Track the scorecard in `frontend/data/growth-brief.json` and the dashboard's growth panel.

The agent also builds a **14-day recent cohort** and compares it with the previous 14 days, so old hits do not dominate the recommendations. It publishes a per-video scorecard, topic and format scorecards, title-pattern performance, and best-effort first-seven-day analytics for up to 30 recent videos: views, watch minutes, average view duration and percentage, subscribers gained/lost, likes, comments and shares. When those first-seven-day figures are available for both windows, the trend compares like-for-like instead of lifetime totals. The next prompt receives the recent trend and top recent topic, so the next video follows what is working now rather than only lifetime channel averages. It will not change strategy on a low sample: recent-topic, format and title-pattern advice needs at least 5 recent videos, 100 average views and first-seven-day analytics for both windows. Below that, the brief says to keep the UK-news-first default and test one variable at a time.

The YPP targets encoded in the agent are the current official ones: 1,000 subscribers plus 4,000 qualified public watch hours in 12 months, or 1,000 subscribers plus 10 million qualified Shorts views in 90 days. The agent reports both paths and the smaller gap. The Data API alone cannot prove watch hours, so re-run `scripts/youtube_auth.py` after adding the analytics scope; the helper now requests both `.../auth/youtube` and `.../auth/yt-analytics.readonly` by default. The workflow skips cleanly if the YouTube secrets are missing and does not block production.

### Channel report and comment agent

The same **YouTube growth agent** workflow now runs three steps at 20:30 UTC:

1. `scripts/youtube_growth.py` reads 28-day video analytics and traffic sources, adds a diagnosis to the best and weakest videos, and writes the performance lessons into `growth-brief.json`. The next script prompt receives those lessons, so the production improves from measured results rather than guesswork.
2. `scripts/youtube_comments.py` reads recent comments, works out why the person commented, and posts a short engaging reply for safe conversational comments. It replies only to questions, praise and neutral comments, at most `YOUTUBE_COMMENT_REPLY_LIMIT` times per run (default 5). Criticism, misinformation, abuse, spam, personal stories, medical/legal issues and anything uncertain are left for a human, with a suggested reply in the report.
3. `scripts/channel_report.py` combines the performance and comment analysis, writes `frontend/data/channel-report.json`, and emails the report. The subject starts with `[UK NOW] Channel report`; if a human is needed it starts with `[UK NOW] Channel report` and includes `[ACTION NEEDED]`, with the reason at the top.

The report shows the latest channel totals, what worked, what underperformed, the lessons for the next video and the comments that need attention. The dashboard's YouTube performance panel also shows the same report. Comments are public data; the report stores the comment text, author display name, intent and suggested reply so you can act on it.

Comment replies need the `.../auth/youtube.force-ssl` scope. Re-run `scripts/youtube_auth.py` with `YOUTUBE_OAUTH_SCOPE="https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly"` and replace `YOUTUBE_REFRESH_TOKEN`. Without that scope the analytics report still runs, but the comment step reports a scope error and asks for a human. Keep the auto-reply limit low and review the report; automated replies must be genuine and specific, not repetitive promotion.

The email uses the existing `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_FROM`, `SMTP_SECURITY` and `APPROVAL_EMAIL_TO` settings. Set `REPORT_EMAIL_TO` to send the report somewhere else. `REPORT_EMAIL_MODE` is `always` by default; use `intervention` to email only when a human is needed, or `never` to disable the report email. `REPORT_EMAIL_DRY_RUN=true` prints the email without sending it.

YouTube deprecated and now clears `recordingDetails.locationDescription` and `recordingDetails.location` on insert and update. The workflow therefore writes `Location: United Kingdom` into the description and sets `recordingDetails.recordingDate`; if you need the Studio location field populated, set it manually in YouTube Studio. This is a YouTube API limitation, not a workflow setting.

1. Create a Google Cloud project and enable **YouTube Data API v3**.
2. Configure the OAuth consent screen as **External** and add your Google account as a test user. Publish the app when you are ready: while the app is in testing, refresh tokens expire after 7 days. Add the `.../auth/youtube` scope for uploads and playlists, and `.../auth/yt-analytics.readonly` for the growth agent's watch-time and Shorts-view reports. For captions and first comments as well, use `.../auth/youtube.force-ssl` and set `YOUTUBE_OAUTH_SCOPE` to that value plus `.../auth/yt-analytics.readonly` in the helper and in GitHub variables.
3. Create an OAuth client ID of type **Desktop app**.
4. Install the helper dependencies and run the helper locally:

   ```bash
   python -m pip install -r scripts/requirements-youtube.txt
   YOUTUBE_CLIENT_ID=... YOUTUBE_CLIENT_SECRET=... python scripts/youtube_auth.py
   ```

   The helper requests `.../auth/youtube` and `.../auth/yt-analytics.readonly` by default. For captions and comments as well, set `YOUTUBE_OAUTH_SCOPE` to `https://www.googleapis.com/auth/youtube.force-ssl https://www.googleapis.com/auth/yt-analytics.readonly` in that command and as the same repository variable. A space- or comma-separated list works.

   Sign in with the Google account that owns the channel. If Google shows a channel chooser, choose the **UK NOW** brand account, not your personal channel. The helper prints a refresh token.
5. Add repository secrets `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET` and `YOUTUBE_REFRESH_TOKEN` in **Settings → Secrets and variables → Actions**.
6. Add repository variables (optional):
   - `YOUTUBE_OAUTH_SCOPE`: `https://www.googleapis.com/auth/youtube https://www.googleapis.com/auth/yt-analytics.readonly` (default). Add `https://www.googleapis.com/auth/youtube.force-ssl` when you want caption and comment uploads. If you override this variable, keep the analytics scope or the growth agent cannot read watch time.
   - `YOUTUBE_PRIVACY_STATUS`: optional override: `private`, `unlisted` or `public`. The growth brief sets the default to `public`. Use `private` if you want to restore the human review gate.
   - `YOUTUBE_UPLOAD_FORMATS`: `landscape,vertical` (default; landscape full video plus vertical Short) or `landscape`.
   - `YOUTUBE_LANDSCAPE_UPLOAD_HOURS`: `6,18` (default; two long-form editions per day) or a comma list of UTC hours. `YOUTUBE_UPLOAD_HOURS` is still read as a fallback.
   - `YOUTUBE_SHORTS_UPLOAD_HOURS`: `6,12,18` (default; three Shorts per day) or a comma list of UTC hours. Set `*` to upload a Short on every scheduled run.
   - `YOUTUBE_UPLOAD_HOURS`: legacy fallback for the landscape schedule; set `*` to upload landscape on every scheduled run.
   - `YOUTUBE_UPLOAD_EVERY_HOURS`: only used when the selected format's hours are `*`; default `2`. Use `4` to reduce. Keep the four-attempt GitHub schedule unless you raise the YouTube quota; the workflow targets the 06:00, 12:00 and 18:00 upload slots and keeps a one-hour grace window for delayed runs.
   - `YOUTUBE_SYNTHETIC_MEDIA`: `true` (default). Keep it true so the upload sets YouTube's synthetic-media disclosure.
   - `YOUTUBE_PLAYLIST_ENABLED`: `true` (default). Set `false` to stop creating daily playlists.
   - `YOUTUBE_PLAYLIST_PRIVACY`: `public` (default), `unlisted` or `private`.
   - `YOUTUBE_SERIES_PLAYLIST_ENABLED`: `true` (default for landscape). Adds every video to the evergreen series playlist.
   - `YOUTUBE_SHORTS_SERIES_PLAYLIST_ENABLED`: `false` (default). Set `true` to add Shorts to the series playlist as well.
   - `YOUTUBE_SERIES_PLAYLIST_TITLE`: `UK NOW | UK News Explained` (default).
   - `YOUTUBE_SHORTS_PLAYLIST_ENABLED`: `true` (default). Adds Shorts to the Shorts playlist.
   - `YOUTUBE_SHORTS_PLAYLIST_TITLE`: `UK NOW Shorts` (default).
   - `YOUTUBE_THUMBNAIL_ENABLED`: `true` (default). Uploads the rendered custom thumbnail.
   - Captions: YouTube's automatic captions are used; no caption track is uploaded.
   - `YOUTUBE_COMMENT_ENABLED`: `true` (default for landscape). Adds a first engagement comment.
   - `YOUTUBE_SHORTS_COMMENT_ENABLED`: `false` (default). Set `true` to add a first comment to Shorts; this adds 50 quota units per Short.
   - `YOUTUBE_TRENDS_ENABLED`: `true` (default). Adds current UK news trend terms to tags via `videos.list` most-popular.
   - `YOUTUBE_TRENDS_REGION`: `GB` (default).
   - `YOUTUBE_NOTIFY_SUBSCRIBERS`: `true` (default). Notifies subscribers when the video is published.
   - `YOUTUBE_LOCATION`: `United Kingdom` (default). Written into the description; YouTube no longer accepts location metadata through the API.
   - `YOUTUBE_MADE_FOR_KIDS`: `false` (default).
   - `YOUTUBE_EMBEDDABLE`: `true` (default).
   - `YOUTUBE_PUBLIC_STATS`: `true` (default).
   - `YOUTUBE_LICENSE`: `youtube` (default) or `creativeCommon`.
   - `YOUTUBE_PUBLISH_AT`: optional RFC 3339 schedule time. Only used when privacy is `private`.
   - `YOUTUBE_CHANNEL_URL`: optional subscribe/channel link added to the description.
   - `YOUTUBE_UPDATE_DESCRIPTION_WITH_PLAYLIST`: `true` (default for landscape). Appends the daily playlist link after upload.
   - `YOUTUBE_SHORTS_UPDATE_DESCRIPTION_WITH_PLAYLIST`: `false` (default). Set `true` to append the playlist link to Shorts; this adds 50 quota units per Short.
   - `YOUTUBE_COMMENT_AUTO_REPLY`: `true` (default). Set `false` to draft replies without posting them.
   - `YOUTUBE_COMMENT_REPLY_LIMIT`: `5` (default). Maximum automatic replies per growth run.
   - `YOUTUBE_COMMENT_MAX_THREADS`: `100` (default). Maximum recent comment threads to inspect.
   - `REPORT_EMAIL_TO`: optional separate recipient list for the channel report. Defaults to `APPROVAL_EMAIL_TO`.
   - `REPORT_EMAIL_MODE`: `always` (default), `intervention` or `never`.
   - `REPORT_EMAIL_DRY_RUN`: `false` (default). Set `true` to print the report email without sending it.
7. Run the workflow manually once to test. A manual run uploads regardless of the cadence; scheduled runs upload every rendered video. The growth brief makes the upload public by default; set `YOUTUBE_PRIVACY_STATUS=private` or choose **Private** on a manual run if you want to review first.

### Dashboard YouTube controls

The dashboard has a **Publish to YouTube** panel. Choose **Private**, **Unlisted** or **Public**, then use:

- **Upload latest landscape** to upload the current long-form edition.
- **Upload latest Short** to upload the current vertical Short.
- **Upload to YouTube** on any archived edition to upload that specific file.

The dashboard sends the request to the Render server, which dispatches the GitHub workflow with the video URL, format, title, privacy and the archive metadata sidecar URL. The sidecar carries the original script, narration timings and thumbnail URLs, so manual archive uploads get the same SEO title, description, chapters, tags, custom thumbnail and daily playlist as automatic uploads. Set `GITHUB_TOKEN` in Render (a fine-grained token with **Actions: write** and **Contents: read**) so the server can dispatch the workflow and start productions. `GITHUB_REPO` and `GITHUB_WORKFLOW` are optional overrides.

Archived editions also have a **Watch** button that opens the video in a player, and **Open video** remains for a direct download.
When a daily playlist was created, the card also shows a **Daily playlist** link.

### Editorial feedback

When you reject a video with a reason, the reason is stored. The workflow syncs recent rejection notes before writing the next script and includes them in the Gemini prompt under **Recent editorial rejection feedback**, so the same mistake is not repeated.

- In Render mode, the reason is stored with the decision in the server's local JSON file. Add the Render URL as the repository variable `UKNOW_DASHBOARD_URL` and the admin token as the secret `UKNOW_ADMIN_TOKEN` so `scripts/sync_feedback.py` can read it. Without those values the feedback sync skips and rejection notes stay local.
- In GitHub mode, the rejection issue body is parsed. The workflow uses its own `GITHUB_TOKEN`; no extra secret is needed.
- The dashboard **Rejection notes** panel shows the saved reasons.

#### No-PC alternative: Google OAuth 2.0 Playground

If you cannot run the helper locally, you can get the refresh token in a browser. You do not need the repository or Python for this route.

1. In the same Google Cloud project, create another OAuth client of type **Web application**. Add `https://developers.google.com/oauthplayground` as an authorised redirect URI. Copy its client ID and client secret.
2. Open <https://developers.google.com/oauthplayground/>.
3. Open the settings gear and tick **Use your own OAuth credentials**. Paste the Web client ID and secret.
4. In Step 1, find **YouTube Data API v3**, select `https://www.googleapis.com/auth/youtube` and `https://www.googleapis.com/auth/yt-analytics.readonly`, then click **Authorize APIs**.
5. Choose the Google account and the **UK NOW** channel, then allow the scope. If Google says the app is unverified, use **Advanced → Go to …**.
6. In Step 2, click **Exchange authorization code for tokens**. Copy the `refresh_token` value.
7. In GitHub, use the **Web client's** ID and secret for `YOUTUBE_CLIENT_ID` and `YOUTUBE_CLIENT_SECRET`, and the copied value for `YOUTUBE_REFRESH_TOKEN`.

The refresh token must belong to the same client ID and secret that you put in GitHub. A Web client works with the upload script; it does not have to be the Desktop client used by the helper.

#### Running the helper without cloning the repository

The helper is a single file. Download it directly:

<https://raw.githubusercontent.com/Jaywinner/uk-now-cloud-newsroom/main/scripts/youtube_auth.py>

Then run:

```bash
python -m pip install google-auth-oauthlib
python youtube_auth.py
```

The helper prompts for the Desktop client ID and secret, opens the browser, and prints the refresh token. The rest of the repository is not required.

The default YouTube quota allows about six uploads per day. The five-upload default (two long-form, three Shorts) is deliberately close to the limit; Shorts skip captions, the evergreen series playlist, the first comment and the post-upload description update to stay under it. The workflow produces only at the three upload slots, so every rendered video publishes immediately instead of waiting for a later window. If a run hits the quota, the log shows a warning and the dashboard edition still publishes. A separate channel upload limit can return `uploadLimitExceeded` even when API quota remains; wait for the daily reset and avoid extra manual uploads that day. Request a quota increase in Google Cloud before adding more Shorts or production runs. The five-upload default is deliberate: YouTube's inauthentic-content policy treats mass-produced, repetitive uploads as a monetisation risk. The growth brief makes videos public by default. Set `YOUTUBE_PRIVACY_STATUS=private` if you want a review gate; a private watch link asks the viewer to sign in, so the dashboard links it to **YouTube Studio**. See `docs/youtube-compliance.md` for the editorial and monetisation rules.

### Video archive and dashboard history

Every run now uploads the landscape and vertical MP4s plus a `uk-now-metadata-<run_id>.json` sidecar to the `archive` GitHub Release and appends both editions to `frontend/data/video-history.json`. The dashboard's **Video history** panel shows the full history with a Watch player and a per-edition YouTube upload button; the GitHub archive holds the media. Each row includes its date, time and workflow run, and editions already on YouTube show a red YouTube badge instead of an upload button. Each entry includes the YouTube link when an upload succeeded and a `metadata_url` for fully optimised manual uploads. Older archive entries created before sidecars still upload with the edition title, tags and description, but chapters require a sidecar.

- The `archive` release keeps 500 assets. At two editions per day that is about 250 days; at twelve a day it is about 41 days. The oldest assets are pruned.
- The `latest` release still holds the current landscape and vertical files used by the dashboard player.
- The previous editions from before this change were pruned by the old `latest` release and overwritten in `videos.json`. They are not in the archive. If a run is within the 7-day Actions artifact window, download `uknow-production-<run_id>` from the run; otherwise the YouTube upload is the only copy.

Update dashboard data locally:

```bash
GITHUB_REPOSITORY=owner/repo GITHUB_RUN_ID=local python scripts/update_newsroom.py
```

Approval script tests:

```bash
python -m unittest discover -s scripts -p 'test_*.py'
```

Worker tests and optional dispatch helper syntax:

```bash
cd worker && npm test
node --check scripts/render_dispatch.mjs
```

Remotion:

```bash
cd remotion
npm install
npm run studio
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json --crf=14 --x264-preset=slow --audio-bitrate=320k --jpeg-quality=100 --pixel-format=yuv420p --color-space=bt709
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json --scale=1.5 --video-bitrate=24M --x264-preset=slow --audio-bitrate=320k --jpeg-quality=100 --pixel-format=yuv420p --color-space=bt709
```

## Dashboard look

The dashboard uses the UK NOW logo at `frontend/uk-now-logo.png` with a warm editorial palette: paper `#f4f0e8`, ink `#111827`, red `#d92d3a`, navy `#0c1734` and soft green for approvals. The tokens live at the top of `frontend/styles.css`. The layout is a responsive two-column newsroom: a large serif headline, compact stats, a production composer, an editorial queue, an archive with search, and a right-hand YouTube/stories/feedback rail. The login screen is a split brand panel and token form. Approvals update the queue immediately and sync in the background; the desk also refreshes quietly every minute.

## Video look

The landscape composition uses a dark navy, red and blue newsroom palette, animated gradient orbs and a grid, RSS story images with a slow Ken Burns move, a word-by-word headline reveal, a source chip, a waveform, a scrolling "more headlines" ticker, a landscape progress bar and animated visual intro/outro cards. The vertical composition is a clean paper card with story-only text, category accents and an optional focused story image; it keeps text inside the Shorts safe area and has no briefing list, next-story tease, action rail, progress bar or repeated intro. The pipeline validates image URLs before rendering and upgrades BBC thumbnails to 1280px.

## How video timing works

`scripts/generate_narration.py` writes `narration-timings-<format>.json` with the
exact duration of the intro, every story and the outro. `remotion/src/timeline.js`
uses those per-segment durations when present, so each visual segment matches its
own voice segment and the pacing stays even. Without timings, it falls back to a
word-count estimate scaled to the total narration duration.

Each edition has its own narration file:

- `remotion/public/narration-landscape.mp3` for `UKNowLandscape`
- `remotion/public/narration-vertical.mp3` for `UKNowVertical`

The pipeline writes `output/narration-landscape.txt`,
`output/narration-vertical.txt`, and `output/narration-segments-*.json`;
`scripts/generate_narration.py` turns each into MP3 with Gemini TTS and writes
`remotion/public/narration-timings-*.json`.

## Security

- Keep `ADMIN_TOKEN` and `GEMINI_API_KEY` private. Never commit `.env`, `.dev.vars` or credentials.
- Use a long random admin token and rotate it if it is exposed.
- The Render server compares tokens in constant time and rejects unauthenticated requests.
- The default dashboard is public. Do not put sensitive footage in a public repository.
- The GitHub-only mode accepts approval issues only from the repository owner.
- The release assets are public by design. Treat the `latest` release as public content.
