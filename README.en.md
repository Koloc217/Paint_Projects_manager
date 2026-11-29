# Project Hub

[Русский](README.md) · **English**

A local tracker for hobby projects (3D printing and miniature painting). Built for a Raspberry Pi 5, but it also runs on a regular Windows or Linux machine.
Web UI, Telegram bot, scheduled notifications and a "token" system: starting a new project costs tokens,
finishing one earns a reward. The idea is to finish what you start instead of piling up unpainted models.

> Status: a personal project. Single user, data stays local.
> **Documentation:**
> [Logic and API](docs/PROJECT_OVERVIEW.en.md) ([Русский](docs/PROJECT_OVERVIEW.md)) ·
> [Theme guide](docs/THEMES_GUIDE.en.md) ([Русский](docs/THEMES_GUIDE.md)) ·
> [Plans](PLANS.md) (in Russian)

## Features

**Projects and tasks**
- Project cards: status, stage (printing, sanding, assembly, priming, painting, finishing), priority, deadline, photo.
- Search in the active list and in the Hall of Fame: by name, id, status, stage, notes and task names; in the active list matches are highlighted, and the filters (status, stage, priority, overdue) and sorting are remembered in the browser.
- Tasks with deadlines, statuses, postponing and editing.
- Wall of shame: a counter of deadline postponements (the bot's "+2 days" and a later date in the web editor; a
  vacation doesn't count). A ⏳×N badge on the task, a block in Analytics (total, last 30 days, record holders), a line
  in the Friday and monthly digests. Text only, no tokens are taken.
- General tasks without a project: tidy the paint shelves, service the airbrush, anything not tied to a model.
  Created in the same "+ Task" dialog ("No project"), listed as their own group in "All tasks", included in the
  calendar, digests, vacation and the photo frame; they have no tokens or stages, and the deadline is optional.
- References: images attached to a project, with a full-screen viewer.
- Progress photos: shots taken along the way, with date and stage; a timeline in the project card and a shared "Feed" tab.
- Activity journal on the Feed tab: by day, what happened to projects and tasks (statuses, stages, new and closed
  tasks, deadline moves), from the web and from the bot.
- Trash: a deleted project stays in the trash for 30 days and can be restored.
- Deadline calendar: a month grid with task and project deadlines.
- Deadlines to a phone calendar (an option, off by default: Settings → General → Deadlines to phone calendar): as an
  `.ics` file (the "To phone" button on the Calendar tab or `/calendar` in the bot) or as a subscription that updates by itself.
- Project notes right in the project card: paint recipes, ratios, ideas, anything.
- Pipeline templates: "3D print" (7 steps) and "kit model" (5 steps) by default; they can be edited in the settings
  and you can add your own. Before the tasks are created, a deadline window opens: every step gets its own date,
  a step can be skipped, and dates can be spread evenly up to the project deadline. Steps the project already has
  are not created again.
- Vacation: up to 30 days without notifications; deadlines of unfinished projects and tasks move by the same amount.
- Time spent (optional): per task when editing it (`90`, `1:30`, `1.5h`, `1h 30m`) and per project "outside tasks".
  The project card shows "about ~N h", for how many tasks the time is given and a breakdown by stage.
  Does not affect tokens.

**Tokens and motivation**
- Token balance: starting a project costs tokens, finishing it pays a reward.
- Hall of Fame: finished projects, statistics and charts (stage funnel, tasks and projects closed over 6 months).
- DEV MODE for testing and balance corrections.

**Telegram bot**
- Linked to one chat with a pairing code; the bot answers only that chat.
- Commands and buttons: project list, the current task, closing and postponing tasks, changing status and stage.
- `/help` lists all commands and features. `/task` (or the "Task" button) creates a task step by step: project (or "No project"), name, deadline. `/general` (or the "General" button) shows the general tasks with "Start" and "Done" buttons.
- After a task is closed, the bot asks how long it took: buttons 15 min…2 h, your own value or "Skip"
  (turned off in Settings → Telegram).
- `/calendar` sends the deadlines as an `.ics` file for a phone calendar (when calendar export is on in the settings).
- Photos: send the bot a picture (the caption becomes the note) and it lands in the project timeline. `/photo` shows
  the latest photos and lets you flip through them. `/myphotos`: pick a project, then its progress photos or paint
  references. If a photo could not be saved, the bot tells you.
- Evening digest, Friday plan, monthly report, stagnation warning. `/summary` sends the digest right away, without
  waiting for the schedule; `/weekly` and `/monthly` do the same for the Friday digest and the monthly report.
- The chat stays tidy: old digests remove themselves (the latest stays; mode in Settings → Telegram), and `/clear` wipes
  the whole chat for the last 48 hours (Telegram does not let a bot delete anything older).
- The schedule is set per weekday in the UI.

**Look and language**
- A standard theme plus eight more: Cyberpunk, Hammer, SCP Dossier, Workbench, Synthwave, JRPG (FFVII),
  Model Manual, Hardware PCB. Charts follow the theme colors. How to add your own: [THEMES_GUIDE.en.md](docs/THEMES_GUIDE.en.md).
- Language of the UI, the bot and notifications: Russian or English. All texts live in one file, `locales.json`.
- Date format with the year: `21.03.2027` or `03/21/2027`.
- Phone layout (tabs at the bottom of the screen) and installation on the home screen as an app (PWA), see "Phone".

**Security**
- Optional password login, off by default. Turn it on in Settings → Access.
  The first login is `admin` / `123456`, then the app requires a password change.
- The password never travels in plain text (the client sends a hash, the server stores scrypt).
- Basic HTTPS: the line `HTTPS=1` in `.env` turns on encryption and the certificate is created automatically
  (see "HTTPS" below). Without HTTPS an intercepted hash can be replayed, so never expose the app to the internet
  without it.

**Backups and reliability**
- Data archive: Settings → Backup → "Download archive" — the database, settings and all photos in one zip file.
  Restore in the same place ("Restore from archive") or from the console: `python tools/archive_tool.py restore archive.zip`.
  The login password, `.env` and certificates are not included; the settings go in whole (with the proxy address,
  the device key and the calendar subscription address), so keep the archive private.
- If the app was off when a push was due, the missed run is done after start-up.
- SQLite in WAL mode: the web app, the bot and the scripts write to it concurrently without lock errors.
- Versioned schema migrations (`hub/core/migrations.py`, version in `PRAGMA user_version`): each step runs once, in a
  transaction; before migrating, a copy of the database goes to `backups/tracker-before-v<N>-<date>.db` (last 5 kept).
- Foreign keys: tasks, references and progress photos cannot point to a project that does not exist.
- Photos no row points to are moved to `orphans/<date>/` every 6 hours and erased after 30 days (files younger
  than an hour and files with foreign names are never touched; photos of projects in the trash are kept).
- Restore check: `python tools/check_backup.py` (see "Checks").

**Archive: moving to another server and restoring**

```
python tools/archive_tool.py create                     # project-hub-<date>.zip here (same as the button in Settings)
python tools/archive_tool.py check   archive.zip        # check an archive, nothing is changed
python tools/archive_tool.py restore archive.zip        # replace the database and settings, add the photos
python tools/archive_tool.py restore archive.zip --no-config   # keep the current config.json
```

Creating or checking an archive verifies that it contains the original photos referenced by the database snapshot.
Restore checks the archive and stages the database, migrations and files in a temporary directory. The current database
is saved to `backups/tracker-before-restore-<date>.db` (last 3 kept). On a write error, photos and settings are rolled
back before replacing the live database. Older archives are migrated and newer ones are rejected. The regular check
moves extra photos to `orphans/` later. On a new server: install the app, restore the
archive, set up `.env` (bot token) and start.

## Stack

Python 3.10+, FastAPI, SQLAlchemy + SQLite, Jinja2, httpx, Tailwind, Chart.js, Telegram Bot API.

The interface does not need internet access: Tailwind CSS, Chart.js and the theme fonts live in `static/vendor/` and
`static/fonts/`. After adding new Tailwind classes to templates or JS: `python tools/build_assets.py css` (needs Node.js,
only on the machine where you build).

## Getting started

```bash
git clone https://github.com/Koloc217/Paint_Projects_manager.git
cd Paint_Projects_manager
python3 -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env          # set TELEGRAM_BOT_TOKEN
python app.py                 # web app, bot and scheduler in one process
```

The UI opens at `http://<device address>:8000`. The files `tracker.db`, `config.json`, `auth.json` and the `photos/`
folder are created on the first start and are not committed to git.

On its first visit a new installation asks how to start: with a starting token balance (it pays for the first
projects) or in DEV MODE (projects are free, automatic notifications stay silent). Both can be changed later:
DEV MODE and the project price in the settings, the starting balance is `INITIAL_TOKENS` in `config.json`.

### Port and address

The default port is 8000. If it is taken or you want another one, set it in `.env` and restart the app:

```
PORT=8080
HOST=0.0.0.0        # optional: 0.0.0.0 = reachable from the whole network (default), 127.0.0.1 = this machine only
```

For a single run you can skip `.env`: `python app.py --port 8080` (and `--host 127.0.0.1`); the options win over `.env`.
On start the console prints the address and port the app listens on. HTTP and HTTPS use the same port.
When the app runs as a systemd service, the port is also taken from `.env`: no need to edit `ExecStart`, just
`sudo systemctl restart tracker`. `tools/deploy.sh` reads `PORT` from the same `.env`.

Linking the bot: Settings → Telegram, get a code and send it to the bot from the chat you want to use.

A proxy for Telegram is optional. If Telegram is not reachable directly, turn it on in the same place (Settings →
Telegram → "Proxy for Telegram"): SOCKS5 or HTTP, a "Check connection" button, applied without a restart.
The old way still works: `PROXY_URL` in `.env` is used until a proxy is configured in the app.

### Autostart

**Linux (systemd).** The file `/etc/systemd/system/tracker.service` (put your own user and paths; `tools/deploy.sh`
expects the name `tracker`):

```ini
[Unit]
Description=Project Hub
After=network-online.target
Wants=network-online.target

[Service]
User=pi
WorkingDirectory=/home/pi/Paint_Projects_manager
ExecStart=/home/pi/Paint_Projects_manager/.venv/bin/python app.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now tracker     # start now and on every boot
journalctl -u tracker -f                # what the app prints
```

**Windows (Task Scheduler).** "Create Task": trigger "At log on" (or "At startup"), action "Start a program":
program `C:\path\Paint_Projects_manager\.venv\Scripts\python.exe`, arguments `app.py`, start in
`C:\path\Paint_Projects_manager`. To avoid a console window, choose "Run whether user is logged on or not" on the
General tab. The same as one command (starts at log on, with a console window):

```bat
schtasks /Create /TN "Project Hub" /SC ONLOGON /TR "\"C:\path\Paint_Projects_manager\.venv\Scripts\python.exe\" \"C:\path\Paint_Projects_manager\app.py\""
```

## Updating on the device

If the app is installed as a git clone and runs as a systemd service, one command deploys the latest version of any branch:

```bash
tools/deploy.sh                          # main
tools/deploy.sh feature/branch-name      # try a branch before merging
tools/deploy.sh --rollback               # go back to what was deployed before the last deploy
```

The script copies the database into `backups/` (keeps the last 10), fetches the branch from GitHub, installs
dependencies if `requirements.txt` changed, restarts the service and checks that the server answers. Data
(`tracker.db`, `photos/`, `config.json`, `.env`) is not touched. If project files have local edits, the script stops.
Settings through variables: `VENV` (venv path), `SERVICE` (default `tracker`), `PORT` (default: from `.env`, otherwise 8000).
Leftovers of older versions (files neither in git nor in `.gitignore`) are cleaned by `tools/clean.sh`: it shows
the list and, after confirmation, moves them into the sibling folder `<project>-leftovers-<date>`.
The scripts are for Linux with systemd only; on Windows update by hand: `git pull` and a restart.

## HTTPS

By default the app serves plain HTTP. To turn encryption on, add to `.env`:

```
HTTPS=1
```

and restart the app. On the first start a self-signed certificate is created automatically
(`certs/server.crt` and `certs/server.key`, valid for 825 days). It covers `localhost`, the device name and its network
address, and everything listed in `TLS_NAMES` (for example `TLS_NAMES=hub.local,192.168.1.50`). The port stays the same
(`PORT` in `.env`, 8000 by default, see "Port and address"); only the address now starts with `https://`. The `openssl` tool is required
(Raspberry Pi OS has it).

- **Browser warning.** The certificate is self-signed, so every device shows "connection is not private" once.
  Click "Advanced → Proceed". To get rid of the warning, add `certs/server.crt` to the device's trusted certificates.
- **If the device address changed**, re-create the certificate: `python -m hub.web.tls cert --force`
  (or add the new address to `TLS_NAMES`).
- **Your own certificate** (for example from mkcert or Let's Encrypt): set both paths, `SSL_CERTFILE` and `SSL_KEYFILE`.
- **Check:** `python -m hub.web.tls status` shows the mode, the port and how many days the certificate has left.
  The "Access" tab in the settings shows which connection the page was opened with.
- Never share `certs/server.key`; the `certs/` folder is not committed to git.

## Phone

On screens narrower than 640 px the page rearranges itself: the tabs move to a bottom bar, the header takes two rows
(logo, theme, settings and tokens on top, "+ Project" and "+ Task" below), task rows stack vertically, and modals take
almost the whole screen. The "edit" and "delete" buttons that appear on mouse hover on a computer are always visible on
touch screens. The styles live in `static/mobile.css` and change nothing on desktop.

**Installing on the home screen (PWA).** A hint for the current browser: Settings → General → "App on your phone".

- **iPhone and iPad (Safari):** "Share" → "Add to Home Screen". The page opens without the address bar.
- **Android (Chrome):** if the page is opened over trusted HTTPS, an "Install" button appears in the settings
  (or Chrome offers the installation itself). Otherwise: menu ⋮ → "Add to Home screen".

**What depends on HTTPS.** The browser enables the service worker (the "No connection" offline page, caching of the
interface files, full installation in Chrome) only on `https` with a certificate the device trusts, or on `localhost`.
Over plain `http` in a home network an icon can still be added, but on Android it is a shortcut that opens in a browser
tab. To make the phone trust the certificate:

- the most reliable way: a certificate from [mkcert](https://github.com/FiloSottile/mkcert) (`SSL_CERTFILE`,
  `SSL_KEYFILE` in `.env`), with its root certificate `rootCA.pem` installed on the phone
  (Android: Settings → Security → Encryption & credentials → Install a certificate → CA certificate;
  iPhone: open the file, install the profile, then General → About → Certificate Trust Settings);
- iPhone accepts the self-signed `certs/server.crt` the same way (profile + trust); Android may refuse to install it
  as a CA certificate.

Project data is not cached: everything comes from the server, and without a connection an offline page with a "Retry"
button is shown. App files are requested from the server first, so new versions arrive right after an update.
Password login does not break installation: `/sw.js` and `/manifest.webmanifest` are available without logging in.

## Configuration

| What | Where |
|---|---|
| Port and address (`PORT`, `HOST`), secrets (bot token, proxy), HTTPS | `.env` (template: `.env.example`), see "Port and address" |
| Language, date format, project cost (editable in DEV MODE), deadlines to phone calendar, schedule, notifications | Settings in the UI, stored in `config.json` |
| API for external devices (`DEVICE_API`) | `config.json`, see "External devices" |
| Password | Settings → Access; reset from the console: `python -m hub.web.auth reset` |
| Theme background images | `static/backgrounds/`: `workbench_bg.jpg`, `synthwave_bg.jpg`, `pcb_bg.jpg` ship with the repository, `hammer_bg.jpg` you add yourself (without an image the theme draws its own background), see [static/backgrounds/README.en.md](static/backgrounds/README.en.md) |

## External devices

The e-ink photo frame and other screens (ESP32 and the like) use a separate API, `/api/v1/`. The app only hands out
data; the device does the layout itself (font, colors, clipping long names to its own width).
Off by default, turned on in `config.json`:

```json
"DEVICE_API": {"enabled": true, "key": "", "hot_days": 3}
```

- `enabled`: without it `/api/v1/` answers 404;
- `key`: optional key. When set, a device sends it in the `X-Device-Key` header or as `?key=...`.
  When password login is on, the key is required: without one `/api/v1/` stays closed;
- `hot_days`: a task with a deadline within this many days (or overdue) is hot.

**`GET /api/v1/hot?limit=2`**: what a small screen should show.

1. Hot tasks: overdue first (oldest first), then close deadlines, at most `limit` (up to 5).
2. No hot tasks: the single nearest task with a deadline, however far away.
3. No tasks with a deadline: an empty list and a ready phrase in the app's language.

Tasks without a deadline do not count. Closed tasks, finished and paused projects and the trash are left out.

```json
{"mode": "hot", "today": "2026-11-03", "message": "",
 "tasks": [{"id": "TSK-…", "name": "Prime", "project": "Knight", "project_id": "PRJ-…",
            "deadline": "2026-11-02", "days_left": -1, "overdue": true}]}
```

`mode`: `hot` | `nearest` | `empty`; `message` is filled only for `empty`. Example for the frame:
`curl -s http://<pi-address>:8000/api/v1/hot -H "X-Device-Key: <key>"`.

**`GET /api/v1/project?id=PRJ-…`**: one project for a screen that shows a project rather than a task list. Without `id`
(or when no unfinished project has that `id`) the project in focus is returned, picked as in the bot: "In work" first,
then priority, then the nearest deadline. Access and the key are the same as for `/hot`.

```json
{"mode": "focus", "today": "2026-11-03", "message": "",
 "project": {"id": "PRJ-…", "name": "Knight", "status": "in_work", "stage": "painting", "priority": "High",
             "deadline": "2026-11-20", "days_left": 17, "overdue": false, "tasks_open": 3, "tasks_total": 5,
             "next_task": {"id": "TSK-…", "name": "Prime", "deadline": "2026-11-05", "days_left": 2}}}
```

`mode`: `project` (the one asked for) | `focus` | `empty` (no projects: `project` is `null`, `message` has a ready phrase).
`deadline` and `days_left` are `null` when there is no date; `next_task` is the open task with the nearest date (tasks
without a date come last) or `null`.

## Layout

```
app.py                                               launcher: web, bot and scheduler in one process
hub/paths.py                                         code and data folders (BASE_DIR, DATA_DIR) in one place
hub/web/                                             server.py (app assembly, formerly app.py), lifespan, auth, tls, ics,
                                                     devices, schemas (request bodies), validation, static, templating
hub/web/routes/                                      the API by area: projects, tasks, photos, trash, settings, telegram,
                                                     backup, calendar_feed, device_api, journal, pipeline_templates, pages, data
hub/bot/                                             bot (commands, polling), callbacks (buttons), bot_api, telegram, bot_views, bot_photos,
                                                     bot_tasks, tgproxy, tgclean
hub/jobs/                                            scheduler (schedule, subprocesses), notify (notifications)
hub/core/                                            appconfig (config), constants, convert, formatting, queries, pairing, lifecycle (statuses), imagestore (pictures), photofiles, trash, database, migrations, i18n, logs, storage, archive,
                                                     progress, pipeline, vacation, activity, integrity, spent
locales.json                                         all texts of the UI, the bot and notifications
templates/                                           page, login, components (nav, tabs, modals, toasts, pwa_head)
static/app.js, i18n.js, auth.js, dateinput.js        UI core, translations, password hashing, date fields
static/cards.js, photos.js, settings.js, analytics.js   cards and tasks, cover and references, settings, charts
static/main.js, themes.js                            page start-up, the theme registry and switcher
static/calendar.js, progress.js, templates.js, trash.js   calendar, progress photos, templates and vacation, trash
static/dropzone.js, dropzone.css                        drag and drop of images (cover, references, progress)
static/themes.css, mobile.css, card-tab.css          themes, phone layout, card in a separate tab
static/sw.js, manifest.webmanifest, pwa.js, icons/, offline.html   PWA: service worker, manifest, install, icons, offline page
static/backgrounds/                                  theme background images
static/vendor/, static/fonts/                        Tailwind CSS, Chart.js and fonts (built by tools/build_assets.py)
tools/                                               check_locales.py, check_theme.py, build_assets.py, deploy.sh, clean.sh,
                                                     check_backup.py, check_data.py, make_thumbs.py, archive_tool.py
logs/                                                app.log, notify.log (created automatically)
PLANS.md                                             postponed ideas and decisions (in Russian)
docs/                                                PROJECT_OVERVIEW, THEMES_GUIDE (ru and en)
```

## Checks

```bash
python tools/check_locales.py      # translation keys: what is used, what is missing
python tools/check_theme.py        # every theme in the registry (or one: theme-name)
python tools/build_assets.py css   # rebuild Tailwind CSS after new classes (without css: also fonts and Chart.js)
python tools/check_backup.py       # does the newest copy in backups/ restore (or: check_backup.py FILE)
python tools/check_data.py         # rows without a project, rows without a file, files without a row (--fix: to orphans/)
python tools/make_thumbs.py        # once: previews for older covers and older Telegram photos (needs pillow)
```

`check_backup.py` changes nothing: it copies the backup to a temp folder, checks the SQLite file, runs the migrations
on the copy, reads it with the app's models and compares the numbers with the live database. To restore a copy that
passed: stop the app, put the file in place of `tracker.db` (and delete `tracker.db-wal`, `tracker.db-shm`), start it.
The full archive is checked separately: `python tools/archive_tool.py check archive.zip`.

Browser caching: pages link to `/static/file?v=<stamp>`; such files and photos (`/photos/...`, every upload gets a new
name) are kept by the browser for a year without asking again; the stamp changes by itself after an app update.

### Tests

```bash
pip install -r requirements-dev.txt   # once: pytest
python -m pytest                      # all tests, about 2 seconds
python -m pytest tests/test_tasks.py  # one file
```

The tests use an empty temporary data folder (`PROJECT_HUB_DATA_DIR`): they never see or change the real
`tracker.db`, `config.json`, photos or `.env` (the bot token). Covered: projects and tokens, tasks, the trash,
pipeline templates, status codes, translation completeness, vacation, catch-up of
missed runs, the token balance through the trash and reopening, `config.json` checks, every bot command against a fake
Telegram.

Checking the migration on a copy of your own database (the file itself is not changed):

```bash
PROJECT_HUB_TEST_DB=/path/to/tracker.db python -m pytest tests/test_real_db.py
```

In PowerShell: `$env:PROJECT_HUB_TEST_DB="C:\path\tracker.db"; python -m pytest tests/test_real_db.py`.

### Data folder and the IDE

All data (`tracker.db`, `config.json`, `.env`, `auth.json`, `photos/`, `logs/`) lives next to the code. The
`PROJECT_HUB_DATA_DIR` environment variable moves it to another folder; the tests and the IDE run do that.
`tools/deploy.sh` expects the data next to the code.

IntelliJ IDEA (with the Python plugin) or PyCharm: File → Open → the project folder, pick a Python interpreter
(Settings → Project → Python Interpreter, preferably a separate venv) and run `pip install -r requirements-dev.txt`.
Two shared run configurations from the `.run/` folder appear in the run list:

- **Tests: all** — every test, with debugging (breakpoints in the code work);
- **Project Hub (dev data)** — the app on separate data in `.devdata/`. There is no `.env` there, so the bot
  does not start and does not interfere with the production bot on the Pi.

## Known limitations

- One user, no roles or permissions.
- HTTPS is off by default and the certificate is self-signed: traffic is encrypted, but every device shows a warning
  once. There is no automatic certificate renewal.
- No redirect from HTTP to HTTPS: there is one port, serving either HTTP or HTTPS.
- The archive is made by hand only (button or script); there is no scheduled archive.
- Without trusted HTTPS the PWA is limited (a shortcut instead of an app, no offline page).
- Catching up missed runs is limited: pushes within 3 hours on the same day, only the latest run.
- The database runs in WAL mode: do not copy `tracker.db` while the app is running (stop the app or use
  `sqlite3 tracker.db ".backup copy.db"`).
- Task names created from a template are stored in the language that was active at creation time.

## License

This project is licensed under the [GNU GPL v3.0](LICENSE). You are free to use, modify and redistribute it, but any
modified version you distribute must stay open source under the same license.
