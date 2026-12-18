# UK NOW: YouTube channel and monetisation guide

This guide covers the rules that matter for an AI-assisted UK news channel: YouTube
compliance, monetisation, copyright and UK audience targeting. It is not legal advice.
YouTube's policies change; check the official pages linked at the end before you rely on a
detail.

## The three goals are separate

1. **YouTube compliance.** AI-generated news is allowed, but it must be disclosed where
   required and must not mislead, impersonate or infringe.
2. **Monetisation.** YouTube evaluates whether the channel offers original, authentic
   value. A high-volume template that rewrites articles is not enough.
3. **UK audience.** You can make the channel strongly UK-focused. You cannot make a
   normal YouTube channel viewable only in the UK.

## Key corrections

- **AI content is allowed.** YouTube does not ban AI-generated videos from monetisation.
  The problem is misleading, mass-produced or repetitive content. Disclose realistic
  synthetic media.
- **Disclosure does not automatically demonetise you.** Use YouTube's altered or
  synthetic content disclosure when the video contains realistic AI-generated scenes or a
  realistic synthetic presenter. The channel and video descriptions should also say that
  AI assists production.
- **You cannot geo-lock a normal channel.** Setting the channel country to the UK does not
  restrict viewers. Territory blocking is a rights-management feature for certain
  partners using Content Manager, not an ordinary creator setting. Target UK viewers
  through content and language, then measure the UK share.
- **Set your country of residence truthfully.** If you operate from Nigeria, select
  Nigeria. Do not claim UK residence to look British. The content can still be entirely
  UK-focused. Check the current YouTube Partner Programme availability list for your
  country.
- **The API no longer stores a recording location.** YouTube deprecated
  `recordingDetails.locationDescription` and `recordingDetails.location`; both are cleared
  on insert and update. The workflow writes `Location: United Kingdom` in the description
  and sets `recordingDetails.recordingDate`. Set the Studio location field manually if you
  need it; do not claim a location that is not true.

## What the pipeline now does

- RSS images are **off by default**. The videos use the UK NOW logo, the logo palette
  (navy, red, blue and white) and original animated category visuals: gradients, rings,
  typography and a category badge. Set `USE_RSS_IMAGES=true` only when you have the
  rights to the publisher images.
- The landscape is an 8-10 minute, 8-story bulletin with key points and a
  why-it-matters line. The vertical is the short. Both keep the `AI-ASSISTED` label.
- The public `frontend/data/stories.json` contains only the headline, source, URL, date and
  category. Publisher summaries and images are not republished on the dashboard.
- The fallback script uses the headline and a neutral line, not the RSS summary. The
  Gemini prompt asks for original British English copy, source attribution, uncertainty
  labels and no invented quotes.
- The video shows an `AI-ASSISTED` label. The YouTube upload sets
  `status.containsSyntheticMedia`, `defaultLanguage` and `defaultAudioLanguage` to
  `en-GB`, and the description carries the AI disclosure and sources.
- Google Trends GB is used to find current UK news demand, not to stuff
  unrelated keywords into every video. The pipeline adds today's news attached
  to relevant trend searches and uses a trend term only when it matches the
  selected story. Foreign and entertainment trends are excluded from the news
  brief. This keeps titles, tags and hashtags accurate and avoids misleading
  metadata.
- YouTube uploads default to **public** through the growth brief, with **two long-form
  editions** (06:00 and 18:00 UTC) and **three Shorts** (06:00, 12:00 and 18:00 UTC).
  Each rendered video uploads immediately. GitHub Actions retries each slot four
  times (03:00–05:00, 09:00–11:00 and 15:00–17:00 UTC), so no paid Render cron job
  is needed. The midday slot renders the Short only. Set
  `YOUTUBE_PRIVACY_STATUS=private` when you need a human publishing gate.

## Comments and community

The comment agent reads recent comments, identifies the likely reason the person
commented and drafts a short reply. It posts automatically only for questions,
praise and neutral comments, up to a small daily limit. It never auto-replies to
abuse, threats, hate, spam, promotional links, misinformation, personal stories,
medical, legal or financial claims, or anything it cannot classify confidently.
Those are flagged for a human with a suggested reply.

Keep replies specific to the video and the comment, in British English, with at
most one follow-up question. Do not post links, emojis, hashtags, repetitive
promotion or claims that are not supported by the video. Automated replies that
look like spam can breach YouTube's spam and deceptive practices policies and
damage trust. Review the channel report and lower `YOUTUBE_COMMENT_REPLY_LIMIT`
or set `YOUTUBE_COMMENT_AUTO_REPLY=false` if the replies stop feeling genuine.

Reading comments and posting replies needs the `.../auth/youtube.force-ssl`
scope. Without it, the analytics report still runs, but the comment step reports
a scope error and asks for a human.

## Channel setup

Create a dedicated Google account, enable two-step verification, then create the channel.

- **Name:** UK NOW
- **Handle:** choose an available UK NOW handle, for example `@UKNOWNews`.
- **Category:** News & Politics.
- **Language:** English (United Kingdom).
- **Country of residence:** your actual country. This is not an audience restriction.
- **Audience:** not made for kids, unless you deliberately target children.
- **Logo and banner:** original artwork. Do not use BBC, Sky or newspaper branding.
- **Links:** your site, contact and editorial policy.
- **Playlists:** the pipeline creates one playlist per UTC day, for example
  `UK NOW Daily | 9 December 2026`, and adds both the landscape bulletin and the
  Short. You can also add category playlists for Politics, Economy, Local News,
  Health & Public Services, Weather & Emergencies, and Technology & Business.

Suggested channel description:

> UK NOW | Britain, Informed.
>
> UK NOW brings you the latest developments in British politics, business, the economy,
> technology, public services, weather and communities, with clear explanations of what
> happened and why it matters.
>
> UK NOW uses artificial intelligence to assist with research, scriptwriting, narration
> and video production. Our news content is subject to human editorial review, source
> verification and accuracy checks before publication. Our presenters are fictional
> AI-generated characters and do not represent real journalists or public figures.
>
> We distinguish verified information, developing reports, allegations and commentary.
> Subscribe to UK NOW. Britain, informed.

Keep the AI sentence in the channel description. Do not describe the channel as fully
human-written or human-presented.

## Content strategy

Do not make the channel only politics. Use six categories:

1. UK Politics & Government.
2. UK Economy & Money.
3. UK Local News.
4. Health & Public Services.
5. Weather & Emergencies.
6. Technology & Business.

Each video should contain:

- A consistent UK NOW identity and original presentation.
- Independent research from more than one credible source for important claims.
- Original explanation: what happened, why it matters and who is affected.
- Original visuals: maps, charts, timelines, explainers or licensed footage.
- Human quality control: accuracy, context, sources, thumbnail and description.

The vertical is the **Shorts and traffic format**. The landscape is the long-form
8-10 minute bulletin with 8 stories, key points and a why-it-matters line. That is the
format that can build watch time. The default schedule is two long-form editions and
three Shorts per day, triggered by four GitHub attempts per slot for the 06:00,
12:00 and 18:00 slots. The midday slot is Short-only; the other
two render both formats, so every rendered video is uploaded immediately. Each Short
must use a different story and the same human review as the long-form. If the channel is new, reduce to one long-form and one Short until there is
an audience.

Avoid:

- Reading BBC, Sky or Guardian articles word for word.
- Uploading dozens of nearly identical AI videos from the same template.
- Making up quotes, statistics or eyewitness accounts.
- Using AI-generated footage to make an event look real when it did not happen.
- Sensational headlines that misrepresent the story.
- Treating a licence to use a clip as permission to make a minimally changed compilation.
  Copyright compliance and reused-content monetisation are separate tests.

## AI disclosure

In YouTube Studio, during upload:

1. Open the video details.
2. Find the altered or synthetic content question.
3. Select **Yes** when the video contains realistic AI-generated scenes, a realistic
   synthetic presenter, or realistic altered footage.
4. Complete the upload.

The API equivalent is `status.containsSyntheticMedia` on `videos.insert`. The pipeline sets
it by default. Do not turn it off for realistic synthetic content.

Also:

- Keep the on-screen `AI-ASSISTED` label.
- Keep the AI sentence in the video description.
- Keep the AI sentence in the channel description.
- Do not use a real journalist's name, face or voice without consent.
- Do not imply a synthetic presenter is a real person.
- If you add realistic AI imagery of a real event, label it clearly. Better still, use
  explanatory graphics instead of realistic fabricated scenes.

## Copyright

Facts are not protected by copyright; the expression is. You can report the facts, but do
not copy the article, photographs, video or audio.

| Material | What to do |
| --- | --- |
| Government announcements | Summarise the facts and link to the original. |
| BBC, Sky and newspaper articles | Research the facts and write original copy. Do not republish the article. |
| Newspaper and agency photographs | Obtain a commercial licence, or use original graphics. |
| BBC and Sky video clips | Obtain a licence. Do not use without one. |
| Government photographs | Check the specific reuse licence. |
| Stock footage | Use commercially licensed material. |
| Music | Use the YouTube Audio Library or licensed music. |
| AI-generated illustrations | Use original prompts; label realistic fabricated scenes. |

Do not rely on "fair use" as automatic protection. UK copyright law and US fair use are
not the same, and the circumstances matter. Do not assume something is free because it is
online.

The pipeline avoids RSS images by default and does not publish publisher summaries on the
dashboard. Keep it that way unless you have a licence.

## News reporting standards

- **Elections:** use verified electoral information. Do not fabricate voting claims.
- **Politics:** distinguish opinion, allegation and established fact.
- **Crime:** never describe an accused person as guilty before conviction.
- **Courts:** check the latest reporting and reporting restrictions.
- **Health:** prioritise NHS and other authoritative medical sources.
- **Emergencies:** verify with official emergency services.
- **Financial news:** attribute figures and separate forecasts from results.
- **Deaths and disasters:** verify reports and avoid sensational imagery.
- **Developing stories:** say clearly when information is unconfirmed.
- **Quotes:** never have the AI presenter invent a quote from the Prime Minister, a
  minister, a police officer or anyone else.

## Monetisation

YouTube Partner Programme thresholds, as published at the time of writing:

**Early access**

- 500 subscribers.
- Three public uploads in the last 90 days.
- 3,000 valid public watch hours in 12 months, or 3 million valid public Shorts views in
  90 days.

Early access unlocks eligible fan funding and shopping features, not automatic
advertising revenue.

**Full advertising revenue**

- 1,000 subscribers.
- 4,000 valid public watch hours in 12 months, or 10 million valid public Shorts views in
  90 days.

Full access unlocks eligibility for Watch Page ads, Shorts Feed ads and YouTube Premium
revenue, subject to the remaining requirements and review.

For UK NOW, prioritise the long-form route:

- A genuinely useful 8-12 minute news programme builds watch time.
- Shorts can introduce new viewers, but Shorts Feed watch time does not count toward the
  4,000 long-form hours.
- Do not chase 10 million Shorts views while neglecting the main broadcasts.

YouTube's inauthentic-content policy targets mass-produced and repetitive material. A
channel that uploads the same template many times a day is a monetisation risk even when
each video is technically allowed. Five uploads a day is the ceiling for this MVP: keep
the stories varied, add original analysis, and keep human review in the loop. Do not
raise `YOUTUBE_SHORTS_UPLOAD_HOURS` or add production runs without a quota increase and
a review of the inauthentic-content risk.

The daily growth agent reports both full-YPP paths and the smaller gap. It compares the
last 14 days with the previous 14 days, scores recent topics, formats and title patterns,
and attaches first-seven-day analytics to recent videos where the API returns them. It
will not change strategy on a low sample: recent-topic, format and title advice needs at
least 5 recent videos, 100 average views and first-seven-day analytics for both windows;
below that it keeps the UK-news-first default and tests one variable at a time. It
covers a broad UK news mix and treats sport as one category. Sport can lead when it is
genuinely the biggest story, and current football, cricket, rugby, F1, boxing and darts
stories can produce strong hooks, but every sport story must still be current,
consequential and sourced. Do not force a sport angle onto unrelated news, do not let
sport take over the bulletin, and do not use a misleading thumbnail or title to chase the
Shorts-view path.

## UK audience targeting

You cannot guarantee that only UK viewers see the channel. You can make it overwhelmingly
relevant to British viewers:

- British English spelling, grammar and pronunciation.
- UK politics, economy, public services, weather, business and local developments.
- UK locations: London, Manchester, Birmingham, Leeds, Liverpool, Glasgow, Cardiff,
  Belfast.
- GBP and UK local time, including GMT and BST.
- Titles that use British terminology and relevant UK places.
- UK-specific hashtags used honestly. Do not add `#UK` to unrelated videos.
- Publishing times around UK viewing habits; test 07:00 and 18:00 UK time, plus evening
  Shorts and a weekend roundup.
- Community discussion about issues affecting people in Britain.

Measure the share of views and watch time from the United Kingdom in YouTube Analytics,
not just total views. Adjust the schedule after about 30 days of data.

## Publishing workflow

1. Collect stories from approved feeds and official sources.
2. Corroborate important claims; record dates and primary evidence.
3. Generate an original script with AI assistance.
4. Check names, dates, numbers, quotes, allegations and uncertainty.
5. Render the video with original visuals and the AI label.
6. Upload to YouTube as **public** under the growth brief's `upload_policy`.
7. Review the public video, sources, thumbnail and description after upload.
8. Use `YOUTUBE_PRIVACY_STATUS=private` when you need a human gate before publishing.
9. Keep the dashboard approval record for your own audit trail.

Automatic public publishing removes the pre-publish human gate. Keep the
editorial checks, source links and synthetic-media disclosure in place, and
switch to `YOUTUBE_PRIVACY_STATUS=private` if the review process is not reliable.
YouTube's reused-content and inauthentic-content rules still apply.

## Video metadata, chapters and daily playlists

The upload script now prepares the YouTube listing before it calls the API:

- **Title:** a Gemini-written `youtube_title` that front-loads the UK keyword
  and curiosity gap, then `| UK NOW | <date>, <time> UTC` for the landscape and
  the same date/time plus `#Shorts` for the vertical. A manual `YOUTUBE_TITLE`
  override still wins.
- **Hook:** the script writes a 3-second spoken hook and a shorter Short hook;
  the pipeline prepends the hook to the narration and the Remotion intro shows
  the same line on screen.
- **Thumbnail:** a custom `1280x720` landscape and `1080x1920` vertical image
  with a 2-5 word caption, high-contrast category chip, red diagonal, UK NOW
  brand and date. Uploaded with `thumbnails.set`; the vertical falls back to
  the landscape image if YouTube rejects the vertical file.
- **Description:** the hook, intro, dated line, `Location: United Kingdom`,
  growth-promotion line, tap-to-jump chapters, the story list with
  why-it-matters notes, source URLs, subscribe CTA, rankable search-term line,
  editorial caveats, the AI disclosure and five hashtags.
- **Chapters:** built from the exact narration timings, so the timestamps match
  the rendered video. YouTube needs at least three chapters, a `00:00` first
  chapter and at least ten seconds per chapter; the script omits chapters when
  those conditions are not met. Shorts do not get long-video chapters.
- **Tags:** the growth brief's rankable search terms, UK news, British news, the
  source names, story categories, date, relevant headline keywords and current
  UK news trend terms from
  `videos.list?chart=mostPopular&regionCode=GB`, capped at YouTube's
  500-character limit.
- **Captions:** an English (UK) SRT track generated from the exact narration
  timings and uploaded with `captions.insert` when the token has the scope.
- **Engagement:** a first comment asks which story to follow next and carries
  the growth brief's subscribe CTA.
- **Playlists:** `UK NOW Daily | <date>`, the evergreen
  `UK NOW | UK News Explained` library, and `UK NOW Shorts`. The script reuses
  an existing playlist with the same title and skips duplicate video IDs, so a
  rerun does not add the same video twice.

Manual archive uploads use the same preparation. Each archive edition has a
`uk-now-metadata-<run_id>.json` sidecar with the original script, narration
timings and custom thumbnail URLs. The dashboard passes its URL as
`YOUTUBE_METADATA_URL`; the upload script downloads it and derives the title,
description, chapters, tags, custom thumbnail and playlist date from the
archived edition. Archive entries created before sidecars still upload with the
edition title and standard description/tags, but they cannot have accurate
chapters or custom thumbnails without the original assets.

Chapters, playlists, thumbnails and captions need the full
`https://www.googleapis.com/auth/youtube` scope; captions and comments also
need `https://www.googleapis.com/auth/youtube.force-ssl`. The upload-only scope
can upload videos but cannot manage playlists, captions or comments. If a step
logs a permission warning, re-run `scripts/youtube_auth.py` with
`YOUTUBE_OAUTH_SCOPE=https://www.googleapis.com/auth/youtube.force-ssl`, set
the same repository variable, and replace `YOUTUBE_REFRESH_TOKEN`. Set
`YOUTUBE_PLAYLIST_ENABLED=false` to disable daily playlists, and use
`YOUTUBE_PLAYLIST_PRIVACY` to choose `public`, `unlisted` or `private`.

## Checklist

- [ ] Channel country set truthfully.
- [ ] Language set to English (United Kingdom).
- [ ] AI disclosure in the channel description.
- [ ] AI disclosure in every video description.
- [ ] `containsSyntheticMedia` set for realistic synthetic content.
- [ ] On-screen `AI-ASSISTED` label.
- [ ] No RSS images unless licensed.
- [ ] No BBC, Sky or newspaper clips without a licence.
- [ ] No invented quotes or statistics.
- [ ] Sources listed in the description.
- [ ] Chapters start at 00:00 and match the video.
- [ ] Both formats are in the correct daily playlist.
- [ ] Human review after auto-publish, or `YOUTUBE_PRIVACY_STATUS=private` for pre-publish review.
- [ ] Two or three original long-form editions per day or week.
- [ ] Shorts used for traffic, not as the whole strategy.
- [ ] UK analytics reviewed monthly.

## Official links

- YouTube AI disclosure: https://support.google.com/youtube/answer/14328491
- Inauthentic content policy: https://support.google.com/youtube/answer/1311392
- YouTube Partner Programme: https://support.google.com/youtube/answer/72851
- Copyright basics: https://support.google.com/youtube/answer/2797466
- Community Guidelines: https://www.youtube.com/howyoutubeworks/policies/community-guidelines/
- Misinformation: https://support.google.com/youtube/answer/10834785
- Elections: https://support.google.com/youtube/answer/9777243
- Channel country settings: https://support.google.com/youtube/answer/8767248
- YouTube Data API quota: https://console.cloud.google.com/apis/api/youtube.googleapis.com/quotas
- YouTube API Services Terms: https://developers.google.com/youtube/terms/api-services-terms-of-service

When a policy and this guide disagree, follow the current official YouTube policy.
