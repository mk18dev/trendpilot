<p align="center">
  <img src="docs/brand/banner.svg" alt="TrendPilot - ترند داغ، با شاهد و عدد">
</p>

<div align="center">

# TrendPilot

*Daily trend radar for content creators: public sources in, cited post ideas out.*

[English](README.md) · [فارسی](README.fa.md)

![tests](https://img.shields.io/badge/tests-271-23D4D4?style=flat-square)
![version](https://img.shields.io/badge/version-0.2.0-23D4D4?style=flat-square)
![live](https://img.shields.io/badge/live-online-23D4D4?style=flat-square)
![license](https://img.shields.io/badge/license-MIT-8C9B9F?style=flat-square)

</div>

Every morning TrendPilot reads public Telegram channels, YouTube uploads, Reddit, Hacker News, GitHub, Google Trends, Google News, RSS feeds, and the public profiles of X, LinkedIn and Instagram. It clusters the posts into topics, scores each topic from engagement velocity, recency, cross-source corroboration and niche fit, and writes a digest of post ideas with a hook, an angle, a format and the evidence behind each one. The CLI runs on Python 3.11+ with zero runtime dependencies beyond the standard library and SQLite, and the same digest feeds a React app and an installable PWA.

## 📊 Status

| | | |
|---|---|---|
| 📦 Version | `0.2.0`, the value in [`VERSION`](VERSION) | one number |
| 🧪 Tests | 271 tests, all passing | `python -m pytest -q` |
| 🐍 Runtime | Python 3.11+ with zero runtime dependencies (standard library and SQLite); the React app needs Node 22.12+ only to build | one language |
| ⚡ Entry point | `python -m trendpilot init`, then `collect` and `digest --print` | one command |
| 📥 Input | Public posts and feeds from eleven source types; browser session cookies stay on the machine that runs the home runner and are never sent to the server or written to the database | local SQLite or cached JSON |

📌 **What is not claimed here:** a trend score is not a forecast of reach, and a card without a public quote, URL and date is not counted as evidence.

## 🌐 Live

[![trendpilot-eight.vercel.app](docs/brand/live.svg)](https://trendpilot-eight.vercel.app)

🌐 **Live** · [trendpilot-eight.vercel.app](https://trendpilot-eight.vercel.app) · the React app published from the daily digest; the static GitHub Pages mirror is [mk18dev.github.io/trendpilot](https://mk18dev.github.io/trendpilot/).

The published snapshot for 2026-12-25 holds 36 ideas across 8 topics, all 36 with a URL, a distinct quote and a date, and 4 topics covered by more than one platform. That is one day's reading, not a constant; the pipeline rebuilds it daily and the live page always shows the latest accepted digest.

## 🧭 What it is

<p align="center">
  <img src="docs/brand/about.png" alt="TrendPilot home screen: today's picks, topics and score gauge">
</p>

TrendPilot is a local-first daily radar for people who publish on social platforms. It collects what public sources already show, groups posts that talk about the same story, scores each topic with a formula you can read in this file, and prints post ideas with the source sentence, link and date behind every card. It runs unattended on a laptop, on a VPS with Docker, or in GitHub Actions, and the same pipeline publishes both the static site and the React app.

It refuses to dress a guess as a measurement. Sources without public counters stay at a neutral lift and show news coverage instead of an invented multiplier, missing engagement is never filled in, a failed source is reported as degraded or blocked, and the feedback ranker applies no multiplier until at least five real posts have been recorded.

- 🧩 **Pieces** · collectors in `trendpilot/collectors/`, the scoring engine in `trendpilot/engine/`, delivery in `trendpilot/delivery/`, the API and installable PWA shell in `trendpilot/api/`, the React app in `web/`, and the publishing and guard scripts in `scripts/`.
- 🔁 **Loop** · every day at 03:00 UTC (06:30 Tehran) three GitHub cron attempts collect, score, build and verify the digest, publish the Pages site and deploy the React app; `scripts/needs_run.py` makes the later attempts no-ops once today's digest is already healthy and published.
- 🚫 **Refusal** · it never turns missing data into a number: a source without public engagement keeps `lift = 1.0` and shows coverage, an idea without a quote or URL is dropped before publishing, and a digest with yesterday's date or too few fresh sources fails the publish gate.

### Architecture

```text
Collectors (one plugin per source)
   telegram_web | youtube | reddit | hackernews | github
   google_trends | google_news | rss
   x | instagram | linkedin  ──► jobs queue ──► home runner
        │
        ▼
Normalizer: RawItem (platform, external_id, text, created_at, engagement)
        │
        ▼
SQLite  ── items, jobs, digests, feedback, sources, runs
        │
        ▼
Engine
   topics.py   tokenize + tf-idf
   cluster.py  greedy overlap over rare shared terms, time window
   trend.py    velocity ÷ platform baseline, corroboration, recency, niche
   ranker.py   calibrate platform/format lift from real post feedback
   ideas.py    format library + hooks (fa/en)
   llm.py      optional rewrite through any OpenAI-compatible endpoint
        │
        ▼
Delivery: digests/YYYY-MM-DD.md + JSON + Telegram + dashboard
        │
        ▼
Feedback: thumb in the app → local queue → JSON export → `python -m trendpilot feedback --file`
```

### Why word-based clustering, not embeddings

A local embedding model means a 100 to 500 MB download and a GPU question. Overlap of rare shared terms inside a time window is weaker, but it is explainable: each cluster can say exactly which words formed it. For a digest that a person is asked to trust, that advantage matters more.

### Trend score formula

```text
velocity   = engagement_value / max(age_hours, 1)
baseline   = median(velocity) per platform over 7 days
lift       = 1 + velocity / baseline        # 1.0 means "same as usual", never zero
audience   = 0.6×max(platform_weights) + 0.4×mean(platform_weights)
score      = lift^0.6 × (1 + √platforms) × 0.5^(newest_age/18h) × (0.5 + niche) × audience × 25
```

The score is capped at 100. Platform weights live in `[ranking.platform_weights]`: X, Instagram and LinkedIn sit above 1 while Reddit and Google News sit below 1, so a topic from a platform you publish on can stand level with a news topic of the same size. `engagement_value` is defined in `trendpilot/models.py` as views + 3×likes + 4×comments + 5×shares + votes.

**Number transparency:** RSS, Google News and similar feeds carry no public engagement counter. For them `lift` stays at 1.0 and the digest shows news coverage and the number of sources instead of a made-up multiplier. A high score therefore means either a real engagement jump or multi-source coverage, never a number pulled from thin air.

### Calibration with real feedback

Every idea in the digest has an id (`#42`). Performance after publishing can be recorded in two ways: with the app's «useful / weak» button and the «record post performance» form (impressions, likes, comments, shares) plus «export feedback», imported with `feedback --file`; or from the command line:

```bash
python -m trendpilot feedback --idea-id 42 --platform x --impressions 12000 --likes 240
```

Importing the same file twice does not create duplicate rows. `ranker.py` compares the weighted engagement rate (`likes + 2×comments + 3×shares ÷ impressions`) with the median of all posts rather than raw impressions, so a larger account with lower engagement cannot win by size alone. If only impressions are recorded with no interactions, it falls back to `reach` so that not every platform is declared "exactly average".

- Below 5 posts: no multiplier is applied and confidence stays `low`.
- At 5 posts: groups with at least 2 samples get a multiplier and confidence becomes `medium`.
- At 20 posts: when both platform and format have evidence, confidence becomes `high`.
- Each group's multiplier is clamped between 0.7 and 1.5 and pulled toward the median.
- «Useful / weak» votes count too: a format with 4 matching votes adds or removes at most ±10% of the score; one lonely vote changes nothing.
- When impressions are hidden, an approximate signal is built from likes, comments and shares (20 / 50 / 80).

### Evidence without repetition

When six outlets cover one story the digest shows one piece of evidence, not six copies. Two headlines count as one narrative when their words overlap heavily, or when they share one rare word (such as `sabotage`) plus one more common word. Evidence must also contain at least two of the topic's three main words, so unrelated news never slips into the evidence block.

## ⚙ How it works

Five stages move a day's posts from public sources to a verified digest. Each stage writes a durable artifact (SQLite rows, a Markdown and JSON digest, a static site, a React build) so a failure can be inspected after the run instead of guessed at. The model is optional: when no compatible endpoint is configured, the local composer still writes every idea and marks it `engine`; when a model is configured, one request is sent per topic so a shuffled numbering cannot attach an idea to the wrong subject.

| Step | File | What it decides |
|---|---|---|
| 1️⃣ | `trendpilot/collectors/` | Each source is one plugin with a shared contract; a broken source marks itself degraded or blocked and never stops the others. |
| 2️⃣ | `trendpilot/models.py`, `trendpilot/db.py` | Normalizes posts into `RawItem` and stores deduplicated rows in SQLite (WAL) across `items`, `jobs`, `digests`, `feedback`, `sources` and `runs`. |
| 3️⃣ | `trendpilot/engine/topics.py`, `cluster.py`, `trend.py` | Tokenizes, clusters posts by rare shared terms in a time window, and scores topics from velocity, platform baseline, corroboration, recency and niche fit. |
| 4️⃣ | `trendpilot/engine/ideas.py`, `llm.py`, `ranker.py` | Produces three angles per topic, checks citations and prose, and calibrates platform and format lifts from recorded post feedback. |
| 5️⃣ | `trendpilot/delivery/digest.py`, `scripts/check_digest.py`, `scripts/site_build.py`, `web/` | Writes Markdown and JSON, validates date, topics, fresh sources and citations, then publishes the Pages mirror and the React app. |

### Sources and what each one really gives

| Source | Method | Key needed | From a datacenter IP | When the network blocks it |
|---|---|---|---|---|
| Telegram | `t.me/s/<channel>` | No | Usually works | `translate.goog` bridge |
| YouTube | Channel RSS, then channel HTML (`ytInitialData`) | No | Yes | Bridge plus HTML parsing |
| Reddit | Public JSON, then Arctic Shift | No | Yes (with a proper user agent) | Arctic Shift, a public mirror |
| Hacker News | Firebase API, with RSS fallback | No | Yes | RSS |
| GitHub | Search API | Optional (token raises the limit) | Yes | No fallback |
| Google Trends | Daily RSS | No | Yes | No fallback |
| Google News | Search RSS | No | Yes | No fallback |
| RSS | Any feed | No | Yes | No fallback |
| X (public) | Guest profile, microdata inside `<article>` | No | Through the bridge | `translate.goog` bridge |
| LinkedIn (public) | Profile JSON-LD graph | No | Yes | No fallback |
| Instagram (public) | Public RSSHub mirror plus oEmbed | No | Yes | Another RSSHub mirror |
| X / Instagram / LinkedIn (session) | Browser plus home runner | Session cookie | **No** | A session is required |

`needs_session = True` means the collector only queues a job; it never reads a page by itself.

### Public path: three platforms without a session

What an anonymous visitor can see is what TrendPilot reads, and it is enough for the digest:

| Platform | What actually arrives | What never arrives |
|---|---|---|
| X | Post text, exact time, views, likes, replies, reposts, author display name | Impressions, saves, audience demographics |
| LinkedIn | Long-form post title, publish date, like count | Page views, comment breakdown, impressions |
| Instagram | Full caption, post link and publish date from RSSHub, confirmed with oEmbed | Likes, saves, views, impressions |

X renders every public profile with microdata (`itemid="https://x.com/<user>/status/<id>"`) and the same block carries `interactionStatistic`, so like and repost counts are real numbers rather than estimates. The author's follower counter sits in the same article and is separated from post interaction by `interactionType`. LinkedIn exposes a JSON-LD graph per profile whose `Article` nodes are the person's own posts: title, `datePublished` and `LikeAction`. Instagram is the hardest of the three: the network itself is unreachable, the Google proxy answers 400 or 429, and public viewers return 403, 429 or a JavaScript shell. The open door is a public RSSHub mirror that turns a profile into RSS with the full caption, post link and publish date in one request per account; when a mirror is cold or returns 503 the source is marked degraded and retried once.

### The `translate.goog` bridge

When `t.me` or `youtube.com` is blocked on your network, the request is automatically sent through Google's `*.translate.goog` reader (`https://t-me.translate.goog/s/durov?...`). It needs no key and no account: Google fetches the same page and TrendPilot parses it. It can be turned off with `network.bridge = false`, and it is on by default (`network.bridge = true`). Any host that rejects a request once is not tried directly for 30 minutes so the run does not stall.

### Source health has four states

| State | Meaning |
|---|---|
| `healthy` | Data arrived with no errors |
| `degraded` | Data arrived but some targets failed (or a mirror answered 429) |
| `blocked` | No data arrived because of the network, a captcha or a block |
| `empty` | The request succeeded but no posts came back |

When the network blocks `t.me` or `youtube.com`, the source is marked `blocked` and the rest of the system keeps going; the same day's digest says so plainly. Run it on a VPS or set a proxy under `[network]` if that happens on your machine. A second path is ready for five common sources and comes back green without any key: Telegram over the `t-me.translate.goog` bridge, YouTube over the bridged channel page, Reddit over `arctic-shift.photon-reddit.com`, X over the guest profile microdata, LinkedIn over the profile JSON-LD graph, and Instagram over a public RSSHub mirror.

### Home runner

On a machine with a residential IP and a browser session:

```bash
pip install playwright
playwright install chromium
python -m trendpilot runner --login x
python -m trendpilot runner --server http://VPS:8080 --token XXX
```

The browser profile stays in `data/runner-profile`, so sign-in is not repeated. If the runner is offline, only those three session sources update later; the rest of the system keeps working.

### Configuration

Copy `config.example.toml` to `config.toml` (or run `init`). The most important keys:

| Key | Meaning |
|---|---|
| `app.output_language` | `fa` or `en` for hooks and digest prose |
| `app.calendar` | `jalali` (default) for Persian dates in Telegram and the dashboard, or `gregorian` for ISO dates |
| `app.niche_exploration` | Share of topics from outside the defined niches (default 0.15) |
| `niches` | Weight of each niche; edit this table to leave AI engineering without touching code |
| `collectors.*.enabled` | Turn each source on or off |
| `collectors.x_public.accounts` | X accounts read without a session |
| `collectors.linkedin_public.people` | LinkedIn profiles for the public path |
| `collectors.instagram_public.accounts` | Instagram accounts read through RSSHub mirrors |
| `collectors.instagram_public.rsshub` | RSSHub mirror addresses tried in order |
| `collectors.instagram_public.topics` | Topics searched to find Instagram post links |
| `digest.topics` | Number of topics in the output |
| `digest.exploration_slots` | How many topics outside your niches may enter a digest (default 1) |
| `ranking.platform_weights` | Platform weight in the score; above 1 for platforms you publish on |
| `llm.enabled` | Turn on model rewriting of hooks and ideas |
| `network.proxy` | Outbound proxy when your network blocks Telegram, YouTube or Reddit |
| `delivery.telegram.enabled` | Send the digest to Telegram |
| `delivery.telegram.proxy` | Proxy just for delivery; falls back to `network.proxy`. A `socks5h://` proxy is sent through `curl` |

Keys are also read from the environment: `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`, `TELEGRAM_PROXY`, `OPENAI_API_KEY` or `OPENROUTER_API_KEY`, and `TRENDPILOT_TOKEN`.

### Output language and Telegram

`output_language = "fa"` produces Persian hooks; `"en"` produces English. The analysis itself (score, evidence, platforms) is language-independent. Manual send: `python -m trendpilot digest --send`. The bot must be an admin in the channel or group; `chat_id` can be `@username` or a numeric id. The Telegram format lives in `trendpilot/delivery/telegram_format.py`: one HTML message with an emoji title, three picks with their hooks, and per topic a score line, one hook and a short source link. The whole digest fits in one message (3600-character cap) and no block is split across two messages. Set `delivery.telegram.dashboard_url` for the dashboard link.

### API commands

| Method | Path | What it does |
|---|---|---|
| GET | `/` | The mobile-first PWA |
| GET | `/app.js`, `/style.css`, `/sw.js`, `/manifest.webmanifest`, `/content.json`, `/icons/*`, `/fonts/*` | The app shell |
| GET | `/api/health` | Health and counts |
| GET | `/api/digest?day=YYYY-MM-DD` | A stored digest |
| GET | `/api/feeds` | Count per source |
| GET | `/api/feed/<key>?limit=40` | Latest items of one source |
| POST | `/api/compose` | Draft a post (no token, same-origin only) |
| POST | `/api/translate` | Translate a post to Persian (no token, same-origin only) |
| POST | `/api/rate` | Record useful / weak for an idea (no token, same-origin only) |
| GET | `/api/jobs/next?platform=x` | Next job for the home runner |
| POST | `/api/jobs/<id>/result` | Record a runner result |
| POST | `/api/jobs/<id>/fail` | Record a runner failure |
| POST | `/api/run` | Run the full pipeline (token required) |
| POST | `/api/feedback` | Record real post metrics (token required) |

On the static build the same read routes are files (`api/digest`, `api/feeds`, `api/feed/<key>`, `api/content`, `api/health`); `api/compose` and `api/translate` do not exist there because the app calls the model directly from the browser.

### Security

- The server token is accepted only in the `Authorization` header.
- HTML responses carry `Content-Security-Policy` (no inline script, no frames), `X-Frame-Options: DENY`, `Referrer-Policy: same-origin` and `Permissions-Policy`; the same CSP is a meta tag in `index.html` so it also applies on GitHub Pages.
- Tokenless writes (`/api/compose`, `/api/translate`, `/api/rate`) are accepted only when `Origin` equals `Host`, and they are rate-limited.
- Session cookies are never sent to the server; they stay in the browser profile on the runner machine.
- Evidence output is links, not injected HTML; the dashboard writes with `textContent`.
- The Telegram bot token lives in the config file or the environment, never in the database.

## ⚡ Quickstart

Requires **Python 3.11 or newer**. The CLI has no runtime dependencies to install.

```bash
python -m trendpilot init
python -m trendpilot collect
python -m trendpilot digest --print
```

`init` copies `config.example.toml` to `config.toml` and creates the SQLite database. `collect` fetches every enabled source, and `digest --print` scores the topics and prints today's Markdown digest; a real sample of the output is kept in [`examples/digest-sample.md`](examples/digest-sample.md). To see the whole path without the internet:

```bash
python -m trendpilot demo
```

The demo data is marked `[SAMPLE DATA]` and sets `meta.demo=true`. For the dashboard and API on the same machine:

```bash
python -m trendpilot serve
```

That listens on `http://127.0.0.1:8080` and serves the installable PWA shell. To run the daily job at a fixed local time instead of by hand:

```bash
python -m trendpilot scheduler --at 08:00
```

### Hosted version and daily publishing

Every day at 03:00 UTC (06:30 Tehran) `.github/workflows/daily.yml` runs; two extra crons (04:40 and 06:00 UTC) only act if the first run is late or incomplete. The fixed static address is `https://mk18dev.github.io/trendpilot/` and the React app is `https://trendpilot-eight.vercel.app`.

- GitHub's scheduler is best-effort; `scripts/needs_run.py` asks whether today's digest is already healthy and published before collecting, so later attempts do nothing.
- The SQLite database survives between runs through `actions/cache` so the 72-hour topic window does not empty out.
- Before publishing, `scripts/check_digest.py` requires today's date in Tehran time, enough topics, at least three sources that really returned data in the last 12 hours, and citations that match the digest; a half-finished collection is not published.
- A failure opens one issue with the `digest-failure` label per outage, and a green run closes it with a link to the run.
- Model ideas get one request per topic; the translation cache is keyed by text, not URL, because Google Trends entries share a URL.
- The static site is built with `python scripts/site_build.py _site`; because it is served over HTTPS, Add to Home Screen on a phone gives a real installable PWA. Manual build: Actions → daily → Run workflow (use `reason = force` for an explicit rebuild).

### VPS and Docker

```bash
git clone https://github.com/mk18dev/trendpilot.git
cd trendpilot
cp config.example.toml config.toml
docker compose up -d --build
```

Two services run: `api` (dashboard and API) and `scheduler` (daily job); the database is in `./data`. Without Docker, run `python -m trendpilot serve --host 0.0.0.0 --port 8080` under systemd and `python -m trendpilot scheduler --at 08:00`. For outside access put a reverse proxy with TLS in front and set `server.token`; writes stay closed without a token.

### Mobile app (PWA)

The same server serves an installable app at `/`: a mobile-first shell with five tabs («Today / Angles / Sources / Studio / Settings»), a glass bottom dock, light and dark themes, offline cache and its own icons. The files live in `trendpilot/api/web/` with no build step and no Node.

- **Today:** the top pick as a hero card with a score gauge and confidence badge, two more picks on a horizontal rail, daily stats and hot topics with post and source counts.
- **Angles:** each topic with three angles (analytical, practical, narrative); if the model returns fewer than three for a topic, the structural layer fills the gap (test `test_an_rss_topic_still_fills_three_angles`). Picking an angle takes it to the studio, and each angle has a useful / weak button.
- **Sources:** eleven grouped sources (networks, communities, technical, news) with healthy / stale / blocked state; each source opens a page of its posts with Persian translation and a «draft a post» button.
- **Studio:** choose source, angle, target platform, tone and length, and get native text for that platform. A quick local scaffold appears first, then the model text replaces it; a `DRAFT` or `MODEL` badge says which is shown. A character counter shows each platform's limit (X, LinkedIn, Telegram, Instagram) with a copy button.
- **Settings:** source health, last run date, model status, theme, feedback count, JSON export, the record-performance form, and install help. On GitHub Pages there is no server write, so feedback queues in `localStorage` and is imported with the same JSON file; on the local server the same tap posts straight to `/api/rate`.
- **Install:** on Android use the «install app» button or the browser menu; on iPhone use Share → Add to Home Screen. Install and offline cache work only over HTTPS or `localhost`, because a service worker does not register on plain HTTP.
- **Same Wi-Fi test:** `python -m trendpilot serve --host 0.0.0.0 --port 8080` prints the LAN address; open `http://<lan-ip>:8080` on the phone. For a stable install, use an HTTPS tunnel or a VPS.
- **Offline:** the shell is cached by `sw.js` and the latest digest by `app.js`; when the server is unreachable the same copy appears with an «offline» badge.
- **Icons:** `python scripts/make_icons.py` (standard library only, no Pillow).

There is no push notification; the daily Telegram message is the reminder. «Draft a post» calls `POST /api/compose`, which needs no operator token but is accepted only from the same origin (`Origin` must equal `Host`) because it only spends model quota and changes no data. When the model is unreachable, the local scaffold comes back with the `DRAFT` badge.

### Windows task without a server

```powershell
python -m trendpilot collect
python -m trendpilot digest
```

To automate it, register a daily Scheduled Task (08:00 in this example):

```powershell
$py = (Get-Command python).Source
$wd = "C:\path\to\trendpilot"
$act = New-ScheduledTaskAction -Execute "cmd.exe" `
  -Argument "/c cd /d `"$wd`" && `"$py`" -m trendpilot collect >> data\collect.log 2>&1 && `"$py`" -m trendpilot digest >> data\collect.log 2>&1" `
  -WorkingDirectory $wd
Register-ScheduledTask -TaskName "TrendPilot Daily" -Action $act `
  -Trigger (New-ScheduledTaskTrigger -Daily -At 08:00) -Force
```

The log lands in `data/collect.log` and the digest in `data/digests/YYYY-MM-DD.md`.

### React app and Vercel

The app readers open at `/today` is a React + Vite + TypeScript bundle in `web/`; it reads one frozen JSON snapshot from `public/data/`. A push that changes `web/**` runs `web.yml`: lint, contrast tokens, typecheck, vitest with coverage, build, bundle budget, PWA shell check, Playwright, then a production deploy and a live smoke test. When `daily.yml` finishes, its `web` job pulls the published JSON, expands every topic to a full angle set, rebuilds, commits the data snapshot and deploys the same artifact. Both workflows share the `vercel-production` concurrency group so two deploys cannot race for the alias. Publishing uses `VERCEL_TOKEN` and `web/scripts/deploy-vercel.mjs`; no Vercel CLI is needed, and a deployment reported as `ERROR` fails the run.

```bash
python -m pip install -e .
npm --prefix web ci
npm --prefix web run build
```

## 🚫 Limits and non-claims

| Not claimed | Why it matters |
|---|---|
| ❌ A trend score predicts views | The score measures how hot a topic is from public signals; it is not a reach forecast. Calibration stays `low` below 5 recorded posts, and the shipped snapshot records none. |
| ❌ Every public path is complete | Without a session, X, LinkedIn and Instagram give text and public counters only; impressions, saves and demographics are not available, and Instagram depends on a public RSSHub mirror. |
| ❌ Word clustering understands irony | Shared rare words do not understand humour, sarcasm or metaphor; a cluster can join two posts that use the same word differently. |
| ❌ Telegram private groups or global YouTube search | Telegram collects public channels only; YouTube reads uploads of configured channels, and global search needs a Data API key. |
| ❌ Every source is always up | Each source reports `healthy`, `degraded`, `blocked` or `empty`; when Telegram or YouTube is blocked on the network the digest says so, and a proxy or the `translate.goog` bridge is needed. |
| ❌ A model writes every idea | With no model endpoint configured, ideas come from the local composer and carry `confidence: low`; the model is an optional rewriter, not a requirement for the pipeline to run. |
| ❌ A scheduled GitHub run is guaranteed | GitHub cron is best-effort (the 04:00 UTC run on 2026-12-04 started at 13:51 UTC); three attempts and `workflow_dispatch` exist, and `scripts/needs_run.py` skips a repeat. |
| ❌ The hosted API is multi-user hardened | It is a personal dashboard: tokenless writes are same-origin only and rate-limited, but there is no account system, no per-user isolation and no claim of an independent penetration audit. |

## 🧪 Tests

The Python suite is network-free and holds 271 tests: 269 project tests plus 2 README contract tests (the contract counts every `TestCase` method in `tests/test_*.py`). The project tests run with either pytest or unittest, and CI runs the same suite on every push with coverage, lint, format, types, dependency audit and the CSS contrast audit.

```bash
python -m pytest -q
npm --prefix web test
```

The React app adds 159 vitest tests in 16 files, covering the pure logic (citations, slots, titles, facts, today HTML), the state store and the components. Its browser suite has 10 Playwright test declarations across 3 spec files (`npm --prefix web run e2e`), covering the five-tab dock, cited angle cards, the quoted source and date on a card, studio drafts, source health in settings, the keyboard skip link, axe at three widths, rating persistence, the offline shell and the static today page. The banner, social card and live card are rendered by `palette/brand.py` from `palette/tokens.json` and `palette/project.json`.

The README pair is held to the tree by [`palette/contract.py`](palette/contract.py) and [`tests/test_readme.py`](tests/test_readme.py): the version must equal [`VERSION`](VERSION), the test count must equal the count in `tests/test_*.py`, headings must follow the token order, bash blocks must match between the two languages, every relative link and asset must exist, badge numbers must match, and the banned words in [`palette/tokens.json`](palette/tokens.json) are rejected. Run it alone with `python palette/contract.py --root .`, which prints `OK: 271 tests, version 0.2.0`. After editing a tagline or token:

```bash
python palette/tools/make_fonts.py --root .
python palette/brand.py --root .
```

### Repository layout

```text
trendpilot/          CLI, config, database, HTTP client, models, pipeline, enrich
trendpilot/collectors/  one plugin per source, plus the session queue
trendpilot/engine/   topics, clustering, trend score, ranker, ideas, LLM
trendpilot/delivery/ Markdown/JSON digest and Telegram formatter
trendpilot/api/      server.py and web/ (PWA shell, report, icons, fonts)
trendpilot/runner/   home runner for session sources
tests/               project tests and the README contract test
scripts/             site_build, check_digest, needs_run, smoke_live, smoke_web,
                     uptime_check, watchdog_state, a11y_audit, make_icons, package
web/                 React + Vite app, e2e specs, scripts, public/data snapshots
palette/             Readme Palette tokens, project voice, fonts, brand renderer, contract
docs/brand/          generated banner.svg, banner-static.svg, social.svg, live.svg, about.svg, hero.jpg
examples/            digest-sample.md and digest-sample.json
deploy/              systemd units, install script, check scripts, tunnel helper
.github/workflows/   ci.yml, daily.yml, web.yml, uptime.yml, watchdog.yml
config.example.toml  documented configuration template
VERSION              single version number for badges, banner and contract
```

## ⭐ Star history

[![Star History Chart](https://api.star-history.com/svg?repos=mk18dev/trendpilot&type=Date)](https://star-history.com/#mk18dev/trendpilot&Date)

## 📄 License

Code is MIT; see [`LICENSE`](LICENSE).

<p align="center">
  <img src="docs/brand/hero.jpg" alt="MK18.Dev">
</p>

<p align="center">
  📮 <a href="mailto:mk18.dev@gmail.com">mk18.dev@gmail.com</a> · 🧰 part of the MK18.Dev shelf
</p>
