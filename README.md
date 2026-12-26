# Social ViewBot Lab

A local lab for studying automated video traffic. It serves two mock video platforms, sends simulated viewers to them in real browser sessions, and scores every session for bot likelihood with an explanation you can read.

![Overview page with session timelines](docs/images/overview.jpg)

**It only works against itself.** The automation engine refuses any target that is not the lab's own mock platform on this machine. It cannot be pointed at Instagram, YouTube or any other site. See [Ethical considerations](#ethical-considerations).

## What it does

| Part | What you get |
| --- | --- |
| Instagram simulator | "Shortloop", a mock vertical feed with a player, view counter and session tracking |
| YouTube simulator | "Longview", a mock video page with channel details, playback controls and event tracking |
| Automation engine | Isolated Playwright browser contexts, eight viewer profiles, seeded and bounded randomness, pause, resume and stop |
| Bot detection | Seven signals combined into a 0 to 100 score, each with its contribution and reason |
| Dashboard | Live monitoring, traffic charts, people-versus-scripts comparison, accuracy, history, CSV export, error log |

You can also watch the mock videos yourself. Those visits are stored as *manual* sessions and scored like any other.

## Installation

You need Python 3.11 or newer and Node.js 22 or newer.

```bash
python3 -m venv .venv
```

```bash
source .venv/bin/activate
```

On Windows, use `.venv\Scripts\activate` instead.

```bash
pip install -r requirements-dev.txt
```

```bash
playwright install chromium
```

On a bare Linux server, `playwright install --with-deps chromium` also installs the system libraries Chromium needs.

```bash
npm --prefix frontend ci
```

```bash
npm --prefix frontend run build
```

### Environment setup

The defaults work without configuration. To change them, copy `.env.example` to `.env`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LAB_DATABASE_PATH` | `data/lab.db` | SQLite file |
| `LAB_TARGET_URL` | `http://127.0.0.1:8000` | Where the engine finds the mock platform. Loopback addresses only |
| `LAB_ALLOWED_HOSTS` | `localhost,127.0.0.1,testserver` | Host names the server answers to |
| `LAB_CHROMIUM_PATH` | unset | Use a specific Chromium binary |
| `LAB_HEADLESS` | `true` | Set to `false` to watch the browsers work |

If you run the server on another port, set `LAB_TARGET_URL` to match.

## Running the application

```bash
uvicorn backend.main:app --port 8000
```

Open <http://127.0.0.1:8000>. API documentation is at <http://127.0.0.1:8000/docs>.

To work on the dashboard with hot reload, keep that server running and start Vite in a second terminal. It proxies to the server:

```bash
npm --prefix frontend run dev
```

## Running experiments

1. Open **Experiment control** and pick a preset or set your own values.
2. Select **Start experiment**. The page becomes a live monitor where you can pause, resume or stop.
3. Follow the link to the results when it finishes. **Experiment history** keeps every run.

One experiment runs at a time. Watching happens in real time, so 40 sessions of up to 10 seconds, five at once, take about a minute.

- **Seed.** The same seed and settings produce the same plan: profiles, watch times, actions and arrival times. Measured results still vary slightly with the machine.
- **Time limit.** When it is reached, sessions already open finish and the rest are skipped. Paused time does not count.
- **Pause.** Open sessions finish, and no new ones start.

Experiments can also be started over the API:

```bash
curl -X POST http://127.0.0.1:8000/api/experiments -H "Content-Type: application/json" -d '{"name": "From the API", "session_count": 20, "bot_percent": 50}'
```

### Viewer profiles

| Profile | Type | Behaviour |
| --- | --- | --- |
| Casual scroller | Human-like | Watches part of the video, moves the pointer and scrolls |
| Engaged viewer | Human-like | Watches most of it, pauses and skips |
| Skimmer | Human-like | Glances and leaves |
| Background viewer | Human-like | Never touches the page. Looks like a bot |
| Fixed timer | Automated | Waits a fixed time, reports a headless user agent |
| Synthetic clicker | Automated | Dispatches the same scripted clicks each time |
| Page refresher | Automated | Reloads to collect plays |
| Rotating script | Automated | Varies watch time and user agent. The hardest to catch |

The background viewer and rotating script are there to make the detector fail sometimes. Without them its accuracy would look better than it is.

## How bot detection works

The detector compares each session with the batch it arrived in: its experiment, or for manual visits, other manual visits within ten minutes. It never sees the profile or the true type of a session. A test enforces that.

| Signal | Weight | Fires when |
| --- | --- | --- |
| Identical viewing pattern | 55 | Three or more sessions do the same steps within 0.35 s and watch equally long within 0.4 s |
| Repeated session behaviour | 30 | One fingerprint (user agent and window size) repeats an event order three or more times |
| Unusually consistent watch time | 40 | Four or more sessions from one fingerprint vary by less than 15% |
| Suspicious request frequency | 65 | A session loads the page three or more times, at over 12 loads per minute |
| Missing interaction | 45 | At least 2.5 s watched with no real pointer, scroll, click or key input. Scripted events do not count |
| Repeated user agent | 30 | One user agent exceeds 25% of a batch of five or more, or names itself headless |
| Abnormal session timing | 30 | One fingerprint arrives at near-even intervals, or a visit lasts under 1.2 s |

Each signal has a strength from 0 to 1. They combine as:

```
score = 1 - product(1 - weight × strength)
```

So a weight is the score a signal produces on its own at full strength, and independent signals reinforce each other. Each signal's contribution is its share of the combined evidence, and the contributions add up to the score.

From 35 a session **needs review**; from 60 it is **suspicious**. Weights and thresholds can be changed in Settings, which rescores every stored session.

Accuracy compares verdicts with the true type of simulated sessions. Only "suspicious" counts as flagged. Manual sessions have no known truth and are left out.

## Sample results

Measured runs with seed 7, both platforms, 2 to 9 seconds watch time, eight sessions at once and default weights:

| Experiment | Sessions | Automated | Accuracy | Bots caught | People wrongly flagged |
| --- | --- | --- | --- | --- | --- |
| Balanced mix | 40 | 50% | 85.0% | 15 of 20 | 1 of 20 |
| Bot flood | 60 | 90% | 80.0% | 43 of 54 | 1 of 6 |
| People only | 30 | 0% | 100% | n/a | 0 of 30 |

In the balanced mix, all five missed bots were rotating scripts and the one false alarm was a background viewer. Results move by several points between runs: with six sessions at once instead of eight, the same balanced mix reached 92.5%.

The balanced run's export is in [docs/sample-report.csv](docs/sample-report.csv).

## Tests

```bash
pytest -m "not browser"
```

```bash
pytest -m browser
```

The first set covers detection, planning, the local-only guard, the API, validation and CSV export in a few seconds. The second launches Chromium against a live local server and takes about 40 seconds.

## Architecture

```
React dashboard ──/api──▶ FastAPI ──▶ SQLite
                            │  ▲
         starts experiments │  │ telemetry (/mock/api)
                            ▼  │
        Playwright engine ──▶ mock platforms (/mock)
```

| Folder | Contents |
| --- | --- |
| `frontend/` | React, TypeScript, Tailwind CSS and Recharts dashboard |
| `backend/api/` | API routes |
| `backend/db/` | Database models and sessions |
| `backend/services/` | Tracking, scoring, analytics, reports, experiment control |
| `automation/` | Local-only guard, profiles, planner, Playwright runner |
| `detection/` | Features, signals and scoring. Pure functions, no database or web server |
| `test_environment/` | Mock platforms: pages, telemetry script and generated clips |
| `tests/` | Unit, API and browser tests |
| `docs/` | [Architecture notes](docs/architecture.md), [deployment](docs/deployment.md), sample report |

## Limitations

- **Simulated people are not people.** The human-like profiles are random actions within bounds. Accuracy here says nothing about accuracy on real traffic.
- **The signals are simple and hand-weighted.** Nothing is learned from data, and a script that varies its behaviour gets through, as the rotating script shows.
- **Small batches are weak evidence.** Most signals need at least three to five sessions to compare.
- **Everything comes from one address**, so IP reputation, network and TLS signals are out of scope.
- **The automation flag is recorded, not scored.** Playwright sets `navigator.webdriver` in every simulated session, human-like ones included, so scoring it would only detect the simulator.
- **Telemetry comes from the page.** A real platform would have to assume clients can forge it.
- **There is no login.** The lab is meant for one person on one machine.

## Ethical considerations

Inflating views on real platforms deceives advertisers, creators and audiences, and breaks the platforms' terms. This project exists to show how such traffic is recognised, and is built so it cannot be used to create it:

- The target must be a loopback address. This is checked at startup and before each run, there is no override, and the API does not accept a target.
- The server at that address must identify itself as this lab's mock platform.
- Every browser context drops requests that leave that address, and Chromium cannot resolve any other host name.
- There is no code for logins, CAPTCHAs, proxies, rate limits or hiding automation.

Please keep these limits if you extend the project. To study traffic on a system you run, bring its logs to the detector rather than sending bots to it.

The mock platforms use invented names and content and are not affiliated with Instagram or YouTube. All clips are generated by FFmpeg (`python -m test_environment.generate_media`). The Archivo typeface is used under the SIL Open Font License.
