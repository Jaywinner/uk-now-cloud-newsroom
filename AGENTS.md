# AGENTS.md

UK NOW is an auto-publishing UK news video pipeline with a post-publish review
queue. GitHub Actions collects RSS news and renders two editions with Remotion.
Render hosts the dashboard and the `server/` Node API for login, review
decisions and job records. Videos live as assets on the `latest` GitHub
Release; dashboard JSON lives on `main`.

## Commands

```bash
# Render server, research and dispatch syntax/tests
node --check server/index.mjs
node --check server/store.mjs
node --check shared/research.mjs
node --check scripts/render_dispatch.mjs
node --test server/*.test.mjs

# Approval script tests
python -m unittest discover -s scripts -p 'test_*.py'

# Python syntax
python -m py_compile pipeline/run.py scripts/*.py

# Worker route tests (optional backend)
cd worker && npm test

# Full dashboard/API locally
ADMIN_TOKEN=dev PORT=10000 node server/index.mjs

# Frontend only
python3 -m http.server 12000 --directory frontend

# Remotion
cd remotion && npm install
npm run studio
npx remotion render src/index.jsx UKNowLandscape out/uk-now-landscape.mp4 --props=../output/landscape-props.json --crf=14 --x264-preset=slow --audio-bitrate=320k --jpeg-quality=100 --pixel-format=yuv420p --color-space=bt709
npx remotion render src/index.jsx UKNowVertical out/uk-now-vertical.mp4 --props=../output/vertical-props.json --scale=1.5 --video-bitrate=24M --x264-preset=slow --audio-bitrate=320k --jpeg-quality=100 --pixel-format=yuv420p --color-space=bt709
npx remotion still src/index.jsx UKNowThumbnailLandscape out/uk-now-thumbnail-landscape.jpg --props=../output/landscape-props.json --image-format=jpeg --jpeg-quality=92
npx remotion still src/index.jsx UKNowShortCover out/uk-now-thumbnail-vertical.jpg --props=../output/vertical-props.json --image-format=jpeg --jpeg-quality=92

# Pipeline (writes output/, no API required)
python pipeline/run.py

# Narration (Gemini TTS only; no Edge or espeak)
python scripts/generate_narration.py
```

## Locked vertical Short template

- `remotion/src/news.jsx` `VerticalIntro`, `VerticalStory` and `VerticalOutro` are the fixed vertical Short template. Only the text values change per story; do not alter the layout, margins, component order or CTA structure for individual videos.
- `pipeline/run.py` owns `VERTICAL_TEMPLATE`, `vertical_card_row()` and `assert_vertical_contract()`. `build_vertical()` must fail if a generated Short is missing a headline, detail point, why-it-matters line, source, category, intro or daily CTA.
- `scripts/test_pipeline_vertical.py::VerticalTemplateLockTests` locks the template contract and the Remotion wiring. Run the Python test suite after any vertical change.
- Render the Short at `--scale=1.5` (1620x2880) from the 1080x1920 composition. A native 1080x1920 render makes YouTube serve only a soft 1080p stream; the 1440p ladder keeps the type readable.

## Conventions

- Frontend and functions are dependency-light vanilla JavaScript. Do not add a
  framework unless explicitly requested.
- The dashboard brand is `frontend/uk-now-logo.png` plus the warm editorial
  palette in `frontend/styles.css` (paper `#f4f0e8`, ink `#111827`, red
  `#d92d3a`, navy `#0c1734`, green for approvals). Keep the old gold and dark
  navy dashboard palettes out. The manifest, favicon and theme colour use paper.
- The dashboard is a vanilla-JS single page with a split login screen, a
  two-column workspace, a searchable archive, an immediate optimistic queue
  and a one-minute silent refresh. Actions must never require a page reload.
  The dashboard run control dispatches the workflow; it is not a client-only
  placeholder. Archive rows show the edition date, time and workflow run, and
  uploaded editions carry a YouTube badge with the upload button removed so
  the same video is not sent twice.
- `frontend/config.js` selects the mode:
  - `render` (default): the Node server injects `MODE: "render"` at `/config.js`,
    serves `frontend/` and `/data/*`, and exposes the `/api/*` routes. Its
    `DATA_BASE` points at `raw.githubusercontent.com/.../frontend/data`, so
    daily data commits do not need a Render deploy. `render.yaml` ignores
    `frontend/data/**` in its build filter for the same reason. The server's
    decision store is a JSON file in `UKNOW_DATA_DIR` (default `.data/`; `/tmp`
    on the Render free plan), so free-plan approvals reset on restart.
  - `github`: static JSON + GitHub Issues approvals, no backend.
  - `worker`: optional Cloudflare Worker API; set `API_BASE`.
- `frontend/data/*.json` is the dashboard data written by the production workflow.
  The Render dashboard reads it from `raw.githubusercontent.com` on `main`; the
  Render server also exposes `/data/*` for local use.
- `shared/research.mjs` is the dependency-free Bing News RSS + article-metadata
  helper used by the Render server and the pipeline. It decodes Bing
  `apiclick.aspx` links to publisher URLs, falls back to Google News RSS, strips
  HTML/CDATA and blocks localhost/private-IP targets. Topic searches keep only
  items published today in `Europe/London`; undated items are discarded. Keep
  the Node helper and `pipeline/run.py` research collectors in sync.
- The Research desk dispatches `daily.yml` with `research_query`, `research_url`,
  `research_title` or `research_summary`. `pipeline/run.py` reads
  `UKNOW_RESEARCH_QUERY`, `UKNOW_RESEARCH_URL`, `UKNOW_RESEARCH_TITLE` and
  `UKNOW_RESEARCH_SUMMARY`. A specific URL limits the script to one story and
  one Short clip; a query uses up to three current-day stories. Never fall back
  to older articles when a query has no current-day results.
  Do not add an API key requirement for research lookup.
- `render.yaml` ignores `frontend/data/**` in its build filter. Keep that
  behavior so daily data commits do not restart the Render web service.
- The production workflow uploads the latest two MP4s to the `latest` GitHub
  Release and every edition to the `archive` Release. Do not store videos in
  `main`. The archive keeps 500 assets; the workflow prunes the oldest.
- `scripts/upload_youtube.py` is optional. It uses `YOUTUBE_CLIENT_ID`,
  `YOUTUBE_CLIENT_SECRET` and `YOUTUBE_REFRESH_TOKEN`, and skips cleanly when
  they are missing. Defaults: `landscape,vertical`, `public` from the growth
  brief, long-form at 06:00 and 18:00 UTC and Shorts at 06:00, 12:00 and 18:00
  UTC (five uploads: two long-form and three Shorts). The workflow is scheduled
  four times per slot (03:00–05:00, 09:00–11:00 and 15:00–17:00 UTC) to absorb
  GitHub scheduler delays. `scripts/render_dispatch.mjs` is an optional manual
  dispatch helper; Render no longer runs a cron job. The `prepare` job
  checks `frontend/data/videos.json` and `video-history.json` for a video with
  the same slot and today’s date and skips later attempts. The workflow targets
  the 06:00, 12:00 and 18:00 upload slots and uploads every rendered video
  immediately; the midday slot renders the Short only so nothing is created
  without publishing.
  The workflow passes the intended slot as `UKNOW_EDITION_HOUR`; the uploader also
  keeps a one-hour grace window for delayed runs. Set
  `YOUTUBE_PRIVACY_STATUS=private` to restore the human review gate. Use
  `YOUTUBE_LANDSCAPE_UPLOAD_HOURS` and `YOUTUBE_SHORTS_UPLOAD_HOURS` to change
  the separate schedules; `YOUTUBE_UPLOAD_HOURS` remains the landscape fallback.
  Set a schedule to `*` to upload every scheduled run (then
  `YOUTUBE_UPLOAD_EVERY_HOURS`, default 2, controls the cadence); keep the
  four-attempt GitHub schedule unless the YouTube quota is
  raised. The `prepare` job is the idempotency guard: it reads
  `frontend/data/videos.json` and `video-history.json` and skips a slot that
  already has a video for today. A manual dashboard upload sets
  `YOUTUBE_VIDEO_URL`, `YOUTUBE_FORMAT`, `YOUTUBE_TITLE`,
  `YOUTUBE_PRIVACY_STATUS` and optionally `YOUTUBE_METADATA_URL`; the script
  downloads the archived file and uploads that format. Archive uploads pass a
  `uk-now-metadata-<run_id>.json` sidecar with the original script and narration
  timings, so chapters, SEO metadata and the daily playlist are derived from the
  archived edition rather than the current one. Vertical titles get `#Shorts`.
  The upload sets `status.containsSyntheticMedia` and `en-GB` language metadata.
  Landscape titles lead with the top story and the date; descriptions carry
  chapters built from `remotion/public/narration-timings-landscape.json`, the
  story list, sources, UK-focused tags and hashtags. Chapters require at least
  three segments, a `00:00` start and ten seconds per chapter; otherwise they
  are omitted. The vertical does not get long-video chapters.
  The upload also finds or creates a daily playlist named
  `UK NOW Daily | <date>` and adds both formats once. Playlist creation needs
  the full `.../auth/youtube` scope; the growth agent additionally needs
  `.../auth/yt-analytics.readonly`. An upload-only refresh token still uploads
  but logs a playlist or analytics warning. Re-run `scripts/youtube_auth.py`
  to replace the token; it now requests both scopes by default. The YouTube
  Data API quota is 1,600 units per upload plus caption, thumbnail, comment and
  playlist costs, so the default project allows about six uploads/day. Shorts
  skip captions, the evergreen series playlist, the first comment and the
  post-upload description update by default to keep the five daily uploads
  inside 10,000 units. Raise those flags only after a quota increase. The
  helper `scripts/youtube_auth.py` obtains the refresh token. A manual run
  bypasses the cadence. The upload step is `continue-on-error`; a YouTube
  failure must not block the dashboard. A channel-level `uploadLimitExceeded` is
  separate from API quota; when it appears, stop manual uploads for the day and
  let the next scheduled run retry after the reset. The README also documents the Google
  OAuth 2.0 Playground as a no-PC route; that route uses a Web application
  client with the `https://developers.google.com/oauthplayground` redirect URI,
  and the refresh token must belong to the same client ID/secret. The upload
  writes `id`, `url`, `privacy` and playlist fields to `output/youtube.json`. The
  growth brief makes uploads public by default. Set `YOUTUBE_PRIVACY_STATUS=private`
  to restore the review gate; a private upload is linked to YouTube Studio in the
  dashboard because a private watch link asks the viewer to sign in.
- `scripts/sync_feedback.py` merges rejection reasons from the Render
  decisions (`UKNOW_DASHBOARD_URL` + `UKNOW_ADMIN_TOKEN`) and GitHub rejection
  issues (`GITHUB_TOKEN` + `GITHUB_REPOSITORY`) into
  `frontend/data/feedback.json`. `pipeline/run.py` reads that file and adds the
  reasons to the Gemini prompt as recent editorial rejection feedback. Keep the
  file committed so the next run sees the notes. The workflow step is
  `continue-on-error`.
- `scripts/youtube_growth.py` owns the channel analytics brief. It reads 28-day
  video analytics, traffic sources and first-seven-day analytics, excludes
  test uploads, adds a diagnosis to the best and weakest videos, and writes
  `performance_lessons` into `editorial_brief`. `pipeline/run.py` includes
  those lessons in the next Gemini prompt. Keep the diagnosis grounded in
  measured retention, engagement, views and format; never invent a reason.
- `scripts/youtube_comments.py` analyses recent comments with Gemini when
  `GEMINI_API_KEY` is set and falls back to deterministic rules otherwise. It
  auto-replies only to questions, praise and neutral comments, at most
  `YOUTUBE_COMMENT_REPLY_LIMIT` per run. Never auto-reply to abuse, spam,
  misinformation, personal, medical or legal comments; flag them in
  `comment-insights.json` with a suggested reply. Replies must be specific,
  British English and free of links, emojis, hashtags or new facts. Comment
  writes need `youtube.force-ssl`; report a scope error instead of retrying.
- `scripts/channel_report.py` combines `youtube-performance.json` and
  `comment-insights.json` into `frontend/data/channel-report.json` and emails
  it. Mark the subject `[ACTION NEEDED]` when analytics, comment access or a
  human review is blocking. Use `REPORT_EMAIL_MODE=intervention` to email only
  when action is needed. The dashboard `growthPanel` renders the same report.
- `scripts/update_newsroom.py` adds the production `slot`, `youtube_url`,
  YouTube title, thumbnail, daily/series/Shorts playlist fields, caption status
  and a `metadata_url` sidecar link to `videos.json` from `output/youtube.json`
  when an upload succeeded, appends both formats to `frontend/data/video-history.json` with the
  `archive` release URL and sidecar link, and publishes only headline, source,
  URL, date and category in `frontend/data/stories.json`. Do not republish
  publisher summaries or RSS images in the public dashboard.
- YouTube growth metadata lives in `scripts/upload_youtube.py`: the prompt
  supplies `hook`, `short_hook`, `youtube_title`, `short_youtube_title`,
  `thumbnail_text`, `short_thumbnail_text`, `thumbnail_badge` and
  `comment_question`; the uploader writes a 3-second hook, full description,
  growth search terms, promotion CTA, 5 hashtags, trend terms, `recordingDate`,
  full status flags, custom thumbnails, a first comment and
  daily/series/Shorts playlists. Captions come from YouTube automatically;
  do not upload an SRT track. YouTube clears
  `recordingDetails.locationDescription` and `location`; the description line
  `Location: United Kingdom` is the API-safe workaround. Keep the thumbnail
  render step before upload so `thumbnails.set` has a file.
- `frontend/data/covered-stories.json` is the published-story ledger. The
  pipeline drops URLs and near-identical headlines already in it, refuses to
  produce an edition with fewer than four fresh stories, and
  `scripts/update_newsroom.py` appends the stories from the formats that were
  actually published after a run. A Short-only run records the Short clips, not
  the unused landscape script. Keep the file committed; it is what stops the
  channel repeating a story.
- Remotion vertical scenes live in `remotion/src/short-v2.jsx`. Keep the
  masthead inset from the top, put the headline block in the upper-middle safe
  area so YouTube's bottom metadata does not cover it, and keep functional
  labels at 20px or larger at the 1080x1920 composition size.
- `pipeline/run.py` is UK-news-first by default. It collects BBC Sport and Sky
  Sports alongside UK news, ranks stories by category balance, engagement
  language, recency and current Google Trends demand, and caps sport at two
  stories in the editorial mix. Foreign sports sources and sports without a
  UK team are demoted, and Shorts include at most one sport clip. `scripts/trends.py` owns the public Google
  Trends GB RSS reader and needs no API key. `scripts/twitter_trends.py` adds
  X/Twitter UK trends: it uses the official X API v2 trends endpoint when
  `TWITTER_BEARER_TOKEN` is configured and otherwise reads the public Trends24
  UK fallback, so the feature degrades cleanly without a token. Both readers
  filter foreign and entertainment trends, match remaining trends to today's
  stories, and return only matched terms for titles, descriptions, tags and
  hashtags. The pipeline fetches trends again at production time, adds today's
  UK trend-linked news articles, and boosts matching stories. Keep the ranking
  conservative: a sport story must still be current and consequential, never
  invented or forced, and sport is one category rather than the default lead.
  Never keyword-stuff or attach a trend that does not describe the story.
- `scripts/youtube_growth.py` is the daily growth agent. It reads channel and
  video statistics from the Data API, optionally reads watch time and Shorts
  views from YouTube Analytics, and writes `frontend/data/youtube-performance.json`
  for the dashboard plus `frontend/data/growth-brief.json` for the pipeline.
  The brief drives priority topics, hook/thumbnail/title formulas, the
  comment-question style and rankable search terms in `gemini_script`. It also
  carries the current `trend_brief` from Google Trends GB plus X/Twitter UK,
  with separate `static_search_terms` and matched `trend_hashtags` so unrelated
  trends are not copied into every upload. Subscriber growth is the primary
  editorial goal: the agent computes a subscriber-conversion scorecard by topic
  and format, adds a `subscriber_strategy` to the brief, and the prompt requires
  one reason to follow and one ask after the payoff. It carries `upload_policy`
  (public, notify subscribers,
  United Kingdom location,
  category and language), `discovery` terms and `promotion` copy. The uploader
  reads the same brief, so growth policy controls the next upload. The agent
  computes a 14-day recent cohort against the previous 14 days, plus per-video,
  topic, format and title-pattern scorecards. Best-effort first-seven-day
  Analytics metrics are attached to up to 30 recent videos; when both windows
  have them, the trend compares like-for-like. The next prompt gets the recent
  trend and top recent topic. Do not let recent data change strategy on a low
  sample: require at least 5 recent videos, 100 average views and first-seven-day
  analytics for both windows before applying recent-topic, format or title-pattern
  advice; otherwise keep UK-news-first and test one variable. The YPP thresholds
  are 1,000 subscribers plus 4,000 public watch hours in 12 months, or 1,000
  subscribers plus 10M qualified Shorts views in 90 days. The analytics scope is
  `https://www.googleapis.com/auth/yt-analytics.readonly`; the Data API alone
  cannot prove watch hours. The `YouTube growth agent` workflow runs at 20:30
  UTC and commits the two JSON files to `main`. Missing secrets are a clean
  skip; do not make production depend on the analytics call.
- The Short intro shows `short_headline`, the first clip's real headline, and
  never appends a reaction word such as "Awkward". The spoken `short_hook` and
  `short_intro` rephrase that headline instead of reading it back; keep them on
  the lead clip and do not introduce a story that is absent from `short_clips`.
- `scripts/generate_narration.py` includes each segment's text and duration in
  `narration-timings-*.json` so the Remotion scenes stay in sync with the voice,
  including vertical Shorts whose stories differ from the landscape script.
- `scripts/notify_approval.py` runs after the dashboard commit and emails the
  new run's videos with preview, metadata, dashboard and run links.
  Configure `APPROVAL_EMAIL_TO`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`,
  `SMTP_PASSWORD` and `SMTP_FROM` as repository secrets; set
  `UKNOW_DASHBOARD_URL` so the review button points
  at the dashboard. `APPROVAL_EMAIL_HOURS` defaults to `6,18`; use `*` for every
  run. Missing SMTP settings are a clean skip. Keep the step `continue-on-error`
  so email cannot block production. `APPROVAL_EMAIL_DRY_RUN=1` prints the
  message without sending.
- `USE_RSS_IMAGES` defaults to false. The pipeline leaves `image_url` empty and
  the Remotion composition uses original category gradients, rings and
  typography. Set it to true only when the publisher images are licensed.
- The Remotion story backdrop renders an original category visual when
  `image_url` is empty, and shows an `AI-ASSISTED` label. Keep the label; the
  YouTube upload also sets the synthetic-media disclosure.
- `fallback_script` in `pipeline/run.py` uses the headline and a neutral line,
  not the RSS summary. Keep the narration original when editing the prompt or
  fallback.
- `docs/youtube-compliance.md` documents the channel, copyright, AI disclosure,
  monetisation and UK-audience rules. Keep it aligned with the code defaults.
- The Render server stores approval decisions in the local JSON store.
  Keep the API contract: `GET /api/decisions`, `POST /api/approve`,
  `POST /api/youtube` (dispatch the workflow with `upload_video_url`,
  `upload_format`, `upload_title` and `upload_privacy`),
  `POST /api/run`.
- `worker/test/worker.test.mjs` uses an in-memory fake for D1/R2. Keep the fake
  in sync with the SQL strings in `worker/src/index.js`.
- Remotion timing lives in `remotion/src/timeline.js`; `calculateMetadata` in
  `remotion/src/index.jsx` uses the exact per-segment durations from
  `narration-timings-*.json`, falling back to the narration audio duration.
- `scripts/generate_narration.py` turns the per-edition text into MP3 with Gemini
  TTS only (voice `Sulafat` by default). It tries `GEMINI_TTS_MODEL` (default
  `gemini-3.8-flash-tts`), then `gemini-3.8-flash-lite-tts`, then the legacy `gemini-2.5-pro-preview-tts`. Override
  the voice with `GEMINI_TTS_VOICE`. Narration segments from
  `output/narration-segments-*.json` are grouped into up to six per Gemini TTS
  request (`GEMINI_TTS_GROUP_SEGMENTS`, default 6) so a normal edition uses two
  or three requests instead of fifteen. Each group is resampled to 48 kHz mono
  and normalised with FFmpeg `atempo` to `NARRATION_TARGET_WPM` (default 145).
  Segment timings are recovered from the pauses between paragraphs, with a
  word-count fallback, and written to
  `remotion/public/narration-timings-*.json`. The Short is generated first so it
  gets the Gemini voice before the rate limit. Gemini requests are spaced by
  `GEMINI_TTS_DELAY` (default 7.5 seconds, minimum 7.5). The chosen model is used
  for the whole edition, so a bulletin never switches voices halfway through. If
  both Gemini models fail, the run stops; there is no Edge or espeak fallback.
- `pipeline/run.py` tries `GEMINI_MODEL`, then `gemini-flash-latest`,
  `gemini-2.5-flash`, `gemini-2.0-flash` and `gemini-1.5-flash` for the script.
  If all fail, `main()` catches the error and uses `fallback_script`.
- `pipeline/run.py` can collect story images from RSS `media:thumbnail`,
  `media:content`, enclosures or inline HTML when `USE_RSS_IMAGES=true`. The
  default is off; Remotion then uses the original category backdrop.
- The composition in `remotion/src/news.jsx` uses the UK NOW logo
  (`remotion/public/uk-now-logo.png`), the logo palette (navy `#050b2e`, red
  `#e11d2e`, blue `#2f6bff`, white), animated gradients, orbs, a grid, original
  category visuals, kinetic headlines, a ticker, a waveform, a landscape progress
  bar and animated visual intro/outro cards. The vertical composition is
  paper-style and omits the top header, briefing list, next-story tease, action
  rail, progress chrome and giant chapter numbers. Its content stays inside the
  Shorts safe area. Each chapter shows one headline, one factual detail and one
  source line, tinted with a category accent. RSS images are optional and off by
  default; when enabled, the chapter shows one focused image above the text. The
  landscape keeps the `AI-ASSISTED` label; the paper Short keeps no extra chrome.
- `gemini_script` asks for an 8-story, 7-9 minute UK-news-first landscape
  bulletin with points and a why-it-matters line, plus 3 short vertical
  summaries. The prompt requires a separate Short title, Short thumbnail text,
  badge and comment question. It leads with the strongest UK news story and
  uses sport only when it is genuinely the biggest story, with no more than two
  sport stories unless the focus explicitly asks for sport. The fallback uses 10
  headlines plus RSS summaries, keeps a broad UK news mix and compacts them for
  the Short; the Gemini path is the long-form path.
- The production workflow renders landscape at 1280x720 and vertical at native
  1080x1920; the vertical uses a 12 Mbps cap and the landscape uses CRF 14, both
  with the slow x264 preset, 320 kbps audio, quality-100
  intermediate frames and BT.709 colour metadata. Do not add `--scale` to the
  vertical render: the old 1620x2880 master was downscaled by YouTube and made
  text look soft. The bundled Inter variable font is loaded with `delayRender`
  so text is not rasterised with a fallback face. The `latest` release keeps the
  current two MP4s; the `archive` release keeps every edition up to 500 assets.
- Without `GEMINI_API_KEY`, the script can use `fallback_script` in
  `pipeline/run.py`, but narration requires Gemini TTS. The 8-10 minute
  long-form needs Gemini.
- Never commit `.dev.vars`, `output/`, `remotion/out/` or generated narration audio.
- Keep `README.md` accurate; it documents the real limitations of the MVP.
