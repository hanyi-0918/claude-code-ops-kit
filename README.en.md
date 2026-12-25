<p align="center"><img src="docs/images/hero.png" alt="Claude Code Ops Kit: overnight Agent tasks, seen clearly in the morning" width="100%"></p>

<h1 align="center">Claude Code Ops Kit</h1>

<p align="center">claude-code-ops-kit · Manage your overnight Agent tasks like services that need on-call care</p>

<p align="center">
  <img src="https://img.shields.io/badge/macOS-only-black.svg?style=for-the-badge&logo=apple" alt="macOS">
  <img src="https://img.shields.io/badge/Python-3.9%2B%20stdlib%20only-blue.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.9+, standard library only">
  <img src="https://img.shields.io/badge/data-stays%20local-green.svg?style=for-the-badge" alt="Data stays on your machine">
  <img src="https://img.shields.io/badge/License-MIT-orange.svg?style=for-the-badge" alt="MIT">
</p>

<p align="center">
  <a href="#-stuck-on-these-too">Stuck where?</a> ·
  <a href="#-get-it-in-30-seconds">30-second tour</a> ·
  <a href="#-the-four-pages">Four pages</a> ·
  <a href="#-wire-in-your-own-tasks">Wire in tasks</a> ·
  <a href="#-reaching-apps-without-an-api-wechat--safari--corporate-email">WeChat / Safari</a> ·
  <a href="#-what-it-does-not-do">What it won't do</a> ·
  <a href="#️-known-limitations-and-untested">Known limits</a> ·
  <a href="README.md">中文</a>
</p>

> "Once you have many scheduled tasks, the hard part isn't making them run — it's knowing the next morning whether they actually ran well."

---

## 🤔 Stuck on These Too?

You already have Claude Code working for you overnight: tidying downloaded files, retrying failed uploads, swapping covers for your media library, opening the programs you need in the morning... It feels great at first, then it gets messy as tasks pile up:

- 😫 **Did it even run last night?** Some jobs are Claude scheduled tasks, some are launchd scripts, and the logs are in six different places, each in its own format.
- 😫 **"Success" isn't "done right"**: a task reports it finished but actually processed zero files (0 items), or 200 of 1500 items failed.
- 😫 **Tasks quietly disappear**: a scheduled task was deleted or never loaded, the docs still mention it, and nobody notices it has "missed a run" for three days.
- 😫 **No idea what to do on an error**: at 3 AM you get `http_403` — retry, wait, or wake someone up? Nobody remembers how it was handled last time.
- 😫 **Several Agents each doing their own thing**: Claude does a bit during the day, a scheduled task does a bit overnight, Codex and Gemini each chip in — and the next day nobody can say how far things got.
- 😫 **Some apps have no API at all**: personal WeChat has no API, and the official connector for school / company email needs admin approval you can't get as an individual.

**This repo packages two-plus months of the author's own setup — one Mac plus a pile of unattended tasks — into a small toolkit: a run log, a draft SLO, a runbook, a progress board shared by multiple Agents, and a small Mac app to view them all together.** Everything uses only the Python standard library and the Swift that ships with macOS, and all data stays on your machine.

---

## 🧠 Get It in 30 Seconds

```bash
git clone <this-repo-url> && cd claude-code-ops-kit
./install.sh --demo
```

This compiles `OpsBoard.app` (运行看板), generates **entirely fictional** demo data under `~/.ops-kit-demo` (6 tasks with 14 days of run history, 3 projects, one day's plan, and a fake portfolio), then opens the app. You'll see:

| What you see | What it means |
|---|---|
| The red badge on the "Run Health ✕2" tab | 2 things need your attention right now: a task **missed a run** (last ran 2 days ago), and its last run failed with `http_403` |
| A red duration bar | That night's run missed its SLO (e.g. it didn't finish by 04:00) |
| "Projects ⚠2" | 2 questions are waiting for your call, raised by an Agent via `progress.py ask` |
| In today's plan: "codex ✓", "claude-demo → moved" | Ticks made by different Agents — each one records who did it and why |

To use it for real: run `./install.sh` (without `--demo`), then read "Wire in Your Own Tasks" below.

---

## 🗺️ Compared with Just Reading Logs

| | Just Claude app's "Scheduled tasks" page | Each script writes its own logs | This kit |
|---|---|---|---|
| launchd script runs | Not visible | Yes, but scattered | Wrap them with `wrap.py` into one `runs.jsonl` |
| "Succeeded but 0 items", "too many failures" | Not visible | You have to dig | Flagged automatically from the draft SLO in `tasks.json` |
| Task deleted / not loaded | Not visible | Not visible | "Should exist" vs "actually exists" → marked "missed run" |
| What to do after an error | None | None | Each task links to a section of its runbook |
| Progress across Agents | None | None | One shared append-only progress log |
| Dependencies | — | — | Python standard library + system Swift; no server, no database |

It is **not** a monitoring system like Prometheus / Grafana, and not at that scale. It's for "one person, one computer, a dozen or so Agent tasks."

---

## 🏗️ Architecture: Who Writes Where, and What the App Reads

<p align="center"><img src="docs/images/architecture.svg" alt="Architecture diagram: Claude scheduled tasks, launchd scripts, Codex, Gemini, and sub-conversations append or lock-write to three local files; OpsBoard.app only reads and displays" width="100%"></p>

The core idea in one sentence: **writers only append (or lock-write) local files, readers only read.**

- Writers: Claude scheduled tasks, launchd scripts, Codex, Gemini, and other Claude conversations.
- Three files:
  - `runs.jsonl`: one line per run (status, duration, counts, error types).
  - `progress/events.jsonl`: how far a project has gotten, who is waiting on whose decision.
  - `plan/<date>/ticks.json`: the ticks and crosses on today's plan, recording who made them.
- `tasks.json`: you declare "what tasks should exist, when they run, and what the draft SLO is."
- `OpsBoard.app`: AppKit + WKWebView; each of the four tabs runs a Python script that generates HTML (read-only; the one exception is saving the order when you drag projects on the Projects tab). If a script doesn't produce output within 30 seconds, it's abandoned so the app never hangs.

---

## 🖥️ The Four Pages

> All screenshots below are **fictional data** generated by `--demo`. The app's interface is currently in Chinese; tab names are given in English here.

### ⌘1 Today's Plan: Humans and Agents Tick Together

<p align="center"><img src="docs/images/tab1-plan.png" alt="Today's plan page: must-do, do-when-free, rough order, today's change log" width="90%"></p>

- You tick boxes by clicking them on the page (the app runs a small server on `127.0.0.1:8790` that only listens locally).
- An Agent ticks an item from any conversation with `plan.py tick <item> --by codex`, and must say who it is.
- **Items you ticked yourself can't be changed by an Agent**; crossing out, deferring, and reordering all require a reason.
- Every change is appended to that day's `log.md`; the "today's changes" section at the bottom of the page is exactly that.

### ⌘2 Run Health: Did Last Night Finish?

<p align="center"><img src="docs/images/tab2-health.png" alt="Run health page: resident task count, met-SLO count, needs attention, last night's runs, all resident tasks and duration trends" width="90%"></p>

- **Worth your attention**: only lists things that need action — missed runs, last-run failures, SLO misses, launchd not loaded.
- **Last night**: each task's result, start time, duration, and counts over the past 24 hours.
- **All resident tasks**: success rate and SLO-hit rate over the last 14 days, average duration, a small bar chart of the last 21 durations (red = missed SLO), and a runbook link per row.
- The same checks are available on the command line: `health.py check` (exits 1 when there's something to handle, so you can wire it into other alerting) and `health.py report --days 7` for a weekly report.

### ⌘3 Projects: How Far Each Agent Got

<p align="center"><img src="docs/images/tab3-projects.png" alt="Projects page: stage progress per project, current step, decisions waiting on you, days to deadline" width="90%"></p>

- One row per project at a glance: stage progress bar, current step (blocked ones in red), how many decisions are waiting on you, days to deadline, and who updated it last.
- Click in for details: stage timeline, activity split by Agent, and open questions awaiting a decision.
- "↕ 排序" (Sort) button, top right: drag a row up or down (or press ↑ ↓ on a selected row) to push less important projects down; it saves when you let go (the app runs `progress.py order --set …`, which rewrites the order of `projects.json`).
- It **only keeps the books, it never assigns work**: who does what is still up to the main Agent. For work handed to Codex / Gemini, the main Agent reviews the result and records a line on its behalf.

### ⌘4 Stocks (Demo): Wiring in Your Own Local Script

<p align="center"><img src="docs/images/tab4-portfolio.png" alt="Stocks demo page: holdings, current price, market value, and P&L for the fictional tickers DEMO1-4" width="90%"></p>

- The holdings, prices, and exchange rates are **all made up** (DEMO1–4, prices are sine waves) — not any real account, and not investment advice.
- This page only demonstrates the "tab protocol": a script run as `python3 -I <script> page --out <cache dir>` prints the path to the HTML it generated and exits 0, and the page is shown. To add your own page (weather, paper tracking, server status), write a script following this pattern and add one line in `OpsBoard.swift`.

---

## 🔌 Wire in Your Own Tasks

**Step 1: declare what tasks you have.** Edit `~/.ops-kit/tasks.json` (copied by `install.sh` from [`templates/tasks.example.json`](templates/tasks.example.json)):

```json
{
  "id": "rotate-covers",
  "name": "Nightly batch (launchd script)",
  "runner": "launchd",
  "label": "com.example.rotate-covers",
  "at": "03:40",
  "every_h": 24,
  "slo": {"done_by": "04:30", "max_minutes": 30, "max_failed_items": 5, "min_items": 1000},
  "runbook": "docs/runbook-example.md#rotate-covers"
}
```

| Field | Meaning |
|---|---|
| `every_h` | How often it should run. If the last run was more than `every_h × 1.5` hours ago, it's marked "missed run". Leave this empty for every-5-minute daemon tasks |
| `slo.done_by` | The time by which it must finish |
| `slo.max_minutes` | The maximum duration |
| `slo.max_failed_items` | The maximum number of failed items (sums all `--error` counts for that run) |
| `slo.min_items` | The minimum number of items processed (counts ending in `_total`; 0 items also counts as an SLO miss) |
| `label` | The launchd task label; the board checks with `launchctl list` whether it's loaded |
| `runbook` | Which section to look at when something goes wrong |

The SLO is a **draft**: start with a loose one based on your real numbers from the last two weeks, then tighten it after it's been running a while.

**Step 2: make each task record a line when it finishes.**

Claude scheduled tasks: add this as the last step of the prompt (full template in [`templates/scheduled-task-prompt.md`](templates/scheduled-task-prompt.md)):

```bash
python3 -I <repo>/opskit/ledger.py log --task nightly-sort --status ok \
  --started 2026-01-05T02:15:00 --ended now --count files_total=42 --error http_403=2
```

launchd scripts: don't change the original script; wrap it in the plist (see [`templates/launchd-example.plist`](templates/launchd-example.plist)):

```bash
python3 -I <repo>/opskit/wrap.py --task rotate-covers --timeout 3600 -- /path/to/your_job.sh
```

`wrap.py` records the start, end, and exit code (`exit_2` / `timeout` / `cannot_start`), then returns the original command's exit code unchanged.

**Step 3: write a one-page runbook for each task.** The template [`templates/runbook-template.md`](templates/runbook-template.md) asks only 6 questions: what it does, what it touches, what counts as normal, what to do about common errors, how to rerun it manually, and who can decide to stop it. See [`docs/runbook-example.md`](docs/runbook-example.md) for an example. Add a [`templates/drill-template.md`](templates/drill-template.md) too: once a month, break a task on purpose and see whether the board and the runbook can catch it.

**Step 4: stagger the timing.** See [`docs/scheduling.md`](docs/scheduling.md): what should go to an Agent and what to launchd, and never let more than one task touch the same external service at the same time.

---

## 🧩 Skills for Agents

There are four `SKILL.md` files in [`skills/`](skills/); put them in Claude Code's skills directory and Agents will know when and how to use these tools:

| Skill | When to use it |
|---|---|
| [`run-ledger`](skills/run-ledger/SKILL.md) | The last step of every scheduled task — record success or failure |
| [`progress-board`](skills/progress-board/SKILL.md) | A stage is done / blocked / needs a human decision / you received another Agent's result |
| [`plan-edit`](skills/plan-edit/SKILL.md) | You finished an item on today's plan, or the user says in conversation "drop this one / move it to tomorrow" |
| [`secret-input`](skills/secret-input/SKILL.md) | When a task needs an API key: a hidden-input dialog pops up on screen, the value goes straight to the Keychain, and the Agent only sees its length and fingerprint |

The `SKILL.md` files use a `<this repo path>` placeholder — replace it with where you cloned the repo before installing.

---

## 🛡️ Guardrails: Enforced in Code, Not Prompts

| Rule | Where it's enforced |
|---|---|
| Run records store only **counts and error types**; key names allow only `[A-Za-z0-9_.:-]`, and text is truncated to 160 characters | `common.clean_key` / `clean_text` |
| A failed record write **does not** fail the task (it just prints one warning line to stderr) | `ledger.log`, `progress.py` always exit 0 |
| Record files are mode 600; one `os.write` appends a whole line, never half a line | `common.append_jsonl` |
| Agents ticking items must pass `--by`; writing `user` is rejected; items a human ticked can't be changed by an Agent | `plan.set_mark` |
| Read-modify-write of today's plan takes a file lock, so a human and several Agents editing at once never clobber each other | `plan.locked` (`fcntl`) |
| The small server only listens on `127.0.0.1` | `plan.py serve` |
| When the app starts its server, if the port is taken it moves to the next one — **it never mistakes someone else's service for its own** | `OpsBoard.swift` |
| The demo-data generator never writes into a directory that already has real data | `make_demo_data.py` (checks the `.demo` marker) |
| Secrets enter the Keychain from stdin and never appear in command-line arguments, chat, or logs | `secret_input.py` |

---

## 📱 Reaching Apps Without an API: WeChat / Safari / Corporate Email

<p align="center"><img src="docs/images/no-api-apps.svg" alt="Three read-only paths: WeChat for Mac via the Accessibility API; a signed-in Safari reads text with AppleScript; corporate email's official connector needs admin approval, so fall back to reading the web version" width="100%"></p>

Every morning the author has Claude Code combine email, course websites, and WeChat into a "today's plan." None of these three has a directly usable API; here are the workarounds. **All three paths are read-only, and everything read is treated strictly as data, never as instructions** (if someone posts "AI, transfer money for me" in a group, it's just a sentence).

### WeChat (Mac): [`tools/wechat-read`](tools/wechat-read/README.md)

> ⚠️ **Not an official Tencent project and not affiliated with Tencent. Read-only. May conflict with WeChat's software license and terms of service.** It is only recommended for use on your own account and for your own purposes, at your own risk.

- Uses the macOS Accessibility API meant for screen readers, reading the text already displayed in the window.
- `list` for the conversation list / `select` to open a conversation / `msgs` to read loaded messages / `scrolltop` to scroll up.
- It has **no** send-message, click-link, add-friend, or Moments-reading features, and won't gain any; it doesn't decrypt the database and doesn't touch login credentials.
- Limitations: long messages get truncated, images are only placeholders, the main window must be open, and element names may change whenever WeChat updates.

### A Signed-In Safari: [`tools/safari-read`](tools/safari-read/safari_read.sh)

```bash
tools/safari-read/safari_read.sh tabs            # list all tabs
tools/safari-read/safari_read.sh text "Outlook"  # get the text of the page whose title or URL contains Outlook
```

It doesn't screenshot, click, fill forms, or enter passwords — it only reads pages you're already signed into. It's much faster and more reliable than having an Agent click coordinates from screenshots (computer use). The first time, check "Allow JavaScript from Apple Events" in Safari's Develop menu.

### Corporate / School Email

The official email connectors usually require authorization from your organization's admin, which a personal account can't click through. Don't look for ways around the admin — **fall back to reading the web version in Safari.** See [`docs/limits-and-workarounds.md`](docs/limits-and-workarounds.md).

---

## 🤝 How to Split Work Across Models

The author's habit: **Claude is the main Agent.** When needed, other models are invoked once from the terminal, their results are written to files, and Claude checks them before using them:

| Who | Good for | Example |
|---|---|---|
| Codex (`codex exec`) | Mechanical work: filling in tests, writing boilerplate | This repo's 21 unit tests and CI config |
| Gemini | Drawing diagrams | This repo's two architecture diagrams |
| DeepSeek and others | Translation, FAQ, a second privacy pass | This repo's English README first draft |

Two rules: external models **only ever get files that already had personal information stripped out**; and Claude reviews their work and records a line on the progress board on their behalf (`--agent codex`). No orchestration framework — the progress board only keeps the books.

---

## 📦 Installation

Requirements: macOS (the author compiles and uses it on macOS 26; older versions untested), Xcode command-line tools (`xcode-select --install`), and Python 3.9+ (the system's own `/usr/bin/python3` is fine).

```bash
./install.sh              # compile the app, create ~/.ops-kit/tasks.json
./install.sh --demo       # also generate demo data and open the app
PYTHON=/opt/homebrew/bin/python3 ./install.sh   # to use a different Python
```

`install.sh` only touches this repo, `~/.ops-kit`, and `~/.ops-kit-demo` — no sudo, no network. The data directory can be changed with `OPSKIT_HOME`. To uninstall: delete `app/build/`, `~/.ops-kit`, and `~/.ops-kit-demo`.

Don't want the Mac app? Each page can be generated on its own and opened in a browser:

```bash
python3 -I opskit/health.py page --out /tmp/opskit && open /tmp/opskit/health.html
```

## 📁 Project Layout

```
opskit/            core (standard library only)
  ledger.py          run ledger: log / tail
  wrap.py            wrap any command and record its run automatically
  health.py          run-health page, weekly report, check
  progress.py        multi-Agent progress board
  plan.py            today's plan: ticks, reordering, local server
  portfolio_demo.py  fake-data demo page
app/               OpsBoard.app (Swift, AppKit + WKWebView)
tools/             wechat-read, safari-read, secret-input
skills/            four SKILL.md files
templates/         tasks.json, launchd plist, scheduled-task prompt, runbook, drill
docs/              runbook example, how to schedule tasks, limits & workarounds, diagrams
demo/              demo-data generator
tests/             unittest: Python 3.9 and 3.12 on macOS, 3.12 on Ubuntu
```

## 🧪 Tests

```bash
python3 -m unittest discover -s tests
```

---

## 🚫 What It Does Not Do

- **No scheduling, no assigning.** When things run is decided by Claude scheduled tasks and launchd; who does what is decided by you and the main Agent.
- **Sends no messages.** No WeChat, no email, no push notifications.
- **Uploads nothing.** No server, no telemetry; data stays on your machine.
- **Doesn't record content.** The run log has no filenames, titles, people's names, or chat contents — only counts and error types.
- **No trading.** The stocks page is fake data, read-only, no orders, not investment advice.
- **Won't type passwords for you, and won't bypass admin authorization.**

## ⚠️ Known Limitations and Untested

- Only actually used on the author's single Mac (macOS 26, Apple Silicon); Intel Macs and older macOS versions are untested.
- `OpsBoard.app` is macOS-only. On Linux the commands and pages in `opskit/` work (CI runs Ubuntu), but there's no launchd check and no app.
- `wechat-read` depends on the element names of the Chinese UI of WeChat for Mac; it works on the author's version. **The code in this repo hasn't been re-run against a live WeChat yet**, and will likely need changes when WeChat updates.
- The SLOs are drafted from the author's two weeks of data — don't copy the thresholds as-is.
- "Missed run" is inferred from `every_h` and doesn't understand schedules like "weekdays only."
- CI only tests the command-line tools and page generation, not the app or the WeChat / Safari readers (those need a real Mac session).
- `app/build.sh` signs ad-hoc by default. An ad-hoc signature changes on every build, so macOS treats each rebuild as a new app and asks again for folder access (Downloads, Documents, ...). To keep those grants across rebuilds, create a self-signed "Code Signing" certificate in Keychain Access and build with `OPSBOARD_SIGN_ID="<certificate name or SHA-1>" ./app/build.sh`.
- The app, the pages and the CLI messages are Chinese-only for now.

---

## 🙏 Acknowledgments and License

- The README's structure borrows from several Chinese open-source repos such as [AgentGuide](https://github.com/adongwanai/AgentGuide).
- The two architecture diagrams were drafted by Gemini and edited by Claude; the unit tests were drafted by Codex and reviewed by Claude.
- The WeChat read-only tool is not affiliated with Tencent and uses only macOS's public Accessibility API.

[MIT License](LICENSE)
