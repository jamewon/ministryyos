# Ministry OS — Web (Phase 1 + 2 + 3)

The hosted version of your day-to-day tools, so you're never
stranded without your PC.

## READ THIS FIRST — same warning as the Cell Reporting app

This uses SQLite (`members.db`), and **Render's free/standard web
services have an ephemeral filesystem** — every restart or redeploy
silently wipes that file. This matters even more here than for the
Cell Reporting app, since this database is your entire roster (and,
as of Phase 3, your finance data too).

**Add a persistent Render Disk before you put any real data in
here.** Render Dashboard → your service → Disks → Add Disk, mount at
`/data`, then set the environment variable `DB_PATH=/data/members.db`.
This costs a few dollars a month and is not optional for real use.

## What's included so far

**Phase 1** — login, dashboard, member search/profile, add member
(three-way flow), mark Sunday/Wednesday attendance.

**Phase 2** — contact logging, follow-ups page, attendance trends,
Foundation School (teacher assignment, weekly class, auto-graduation),
Leadership Intelligence scorecards.

**Phase 3**
- Wednesday-attendance migration: first timers who've attended 2
  Wednesday services show up as eligible, with their inviter's cell
  pre-filled — migrate there or type a different cell for a special
  request
- Evaluations: score any member 1-5 on five criteria right from
  their profile
- Departments & nominations: ranked candidates by evaluation score,
  automatically excluding anyone already actively serving
- Finance: log tithes, offerings, partnership (by project type), and
  special project contributions; a dashboard with top partners, top
  cells/Senior Cells, and project budget progress; a per-member
  giving breakdown

**A note on Finance's design in this app specifically:** unlike the
local `ministry-os` project (which keeps finance data in a physically
separate `finance.db` file as an extra safeguard), this web app keeps
everything in one database. That's a deliberate difference, not an
oversight — here, the login itself is already the security boundary
for the *entire* app, so a second layer of file separation adds much
less than it does locally, where a cell leader might eventually be
handed the roster file directly for attendance purposes alone.

## What's NOT here yet (still local-only)
- The AI-written morning briefing and Telegram delivery — this needs
  its own phase, since it requires a scheduler (Render Cron Jobs or
  similar) rather than just more pages, plus managing an Anthropic API
  key and a Telegram bot token in this environment
- The Cell Reporting web app (already its own separate deployment —
  see `cell-reporting-webapp/`)

## Testing locally before you deploy
```
pip install -r requirements.txt
export ADMIN_PASSWORD="pick-something-only-you-know"
python3 app.py
```

## Deploying to Render
1. Push this folder to its own GitHub repo.
2. Render: **New → Web Service**, connect the repo.
3. Build command: `pip install -r requirements.txt`
   Start command: `gunicorn app:app`
4. Environment variables: `ADMIN_PASSWORD`, `FLASK_SECRET_KEY`,
   and `DB_PATH` (e.g. `/data/members.db`, only if you added a Disk).
5. **Add a persistent Disk** (see warning above).
6. Deploy, then visit `https://your-app.onrender.com`.

## Bringing in your existing data
Copy your existing local `members.db` in as the starting file (or to
your Render Disk's mount point) before first deploy, so you're not
re-entering 128 members by hand. Note: Phase 3 adds `finance_log` and
`projects` tables that the local project keeps in a separate
`finance.db` — if you want your local giving history included too,
you'd need to merge those tables in manually first.

## Security model, honestly
One shared admin password for the whole church. Fine for one pastor
using this personally; multiple people needing their own logins with
different permissions is a real, doable upgrade for later, not a
quick toggle.

## Phase 4 — AI briefing + Telegram delivery

`/briefing/preview` shows the raw data (birthdays, follow-ups, cell
trends, absence streaks, Foundation School status, and — Mondays
only — a partnership summary) plus, if configured, Claude's
written-up version. `/briefing/send` sends that written version to
Telegram. Neither of these being unconfigured breaks anything else —
the preview page just tells you plainly what's missing instead of
erroring out.

### Environment variables this needs
- `ANTHROPIC_API_KEY` — from console.anthropic.com
- `TELEGRAM_BOT_TOKEN` — from @BotFather (see the local project's
  README for the 2-minute setup if you haven't done this before)
- `TELEGRAM_CHAT_ID` — your chat ID with that bot
- `CRON_SECRET` — any random string you make up; this is what lets
  an automated daily job trigger the briefing without needing your
  admin password

### Automating it daily with a Render Cron Job
This app itself doesn't self-trigger on a schedule — a **separate
Render Cron Job** (pointed at the same repo) does that, by calling
this app's `/briefing/run` endpoint once a day.

1. Render Dashboard → **New → Cron Job**, connect the same repo.
2. Schedule: `0 6 * * *` (6am daily — adjust for your timezone; Render
   Cron Jobs run in UTC).
3. Command:
   ```
   curl -X POST "https://your-app.onrender.com/briefing/run?secret=YOUR_CRON_SECRET"
   ```
   That's it — no separate script or deployment needed for this part,
   just a scheduled `curl` command hitting your already-running app.

### What I could actually verify vs. what I couldn't
I don't have a real Anthropic API key, Telegram bot, or network
access in the environment I built this in — so I could not make a
live call to either service. What I *did* verify, by mocking both
APIs and inspecting exactly what would be sent:
- The Claude request uses the right endpoint, headers, model name,
  and API key
- The Telegram request uses the right endpoint, chat ID, and message
  text
- The full `/briefing/run` pipeline (gather data → call Claude →
  send Telegram) completes correctly end to end with both mocked
- Missing API keys produce a clear error message rather than a crash,
  both on the preview page and the cron endpoint

**Please do a real end-to-end test with your actual keys before
relying on this daily** — mocked tests confirm the code is *correct*,
not that Anthropic's or Telegram's live APIs will behave identically
to my mocks in every case.

## Phase 5 — closing the gaps

**Real per-user login.** No more single shared password. On first
run, if `ADMIN_PASSWORD` is set, it auto-creates an `admin` account
with that password (so existing deployments don't get locked out) —
from there, use `/users` (admin only) to add real accounts for
yourself and anyone else, each with their own username/password and
a role (`admin` can manage users; `leader` can do everything else).
Tested: the migrated admin login works, a leader account is correctly
blocked from `/users`, and an admin can't delete their own account
out from under themselves mid-session.

**Cross-app sync.** `/sync` (admin only) pulls reports directly from
your deployed Cell Reporting app into this one — no local computer
involved at all now. Set `CELL_REPORTING_URL` and
`CELL_REPORTING_ADMIN_PASSWORD` to enable it. Tested with a mocked
version of the Cell Reporting app's API; the request structure,
data storage, and idempotency all check out.

**Local ↔ web finance bridge.** If you've been logging giving locally
and want that history in the web app too, run
`finance_export_to_web.py` (in the local `ministry-os` folder) with
`MINISTRY_OS_WEB_URL` and `FINANCE_IMPORT_SECRET` set — it pushes
every local entry to `/api/finance/import` here. Verified genuinely
end-to-end: ran the real local script against a real running server
instance and confirmed the entry landed correctly; also confirmed
running it twice doesn't create duplicates.

**Strategic Calendar.** `/calendar` — add events (Global Communion,
Healing Streams, IPPC, Prayerthon, etc.) with a prep lead time in
weeks. Anything within its prep window gets a clear warning that
prep should already be underway. Tested with two events: one 3 weeks
out with a 2-week lead time (correctly not flagged yet) and one 1
week out with the same lead time (correctly flagged as overdue for
prep).

### Still open, honestly
- **No live test of the Claude/Telegram briefing calls** — I have no
  real API keys or network access in the environment I built this
  in. Phase 4's README already said to test this with real
  credentials before relying on it daily; that's still true and
  hasn't changed.
- **Media Management and personal performance analytics** from the
  original master prompt were not built in this pass — flagging
  that plainly rather than letting them quietly disappear from the
  list.

## Phase 6 — Media Management

The last untouched piece from the original master prompt.

`/media` — the dashboard: your video buffer (how many are fully
edited and ready to publish, against a target of 14), any message
quotes overdue for publishing (the 24-hour-after-service rule from
your original spec), a pipeline breakdown by content type and stage,
and a recently-published list.

`/media/add` — log any content item: video, message quote, graphic,
or social post. For quotes, set the service date — that's what
starts the 24-hour clock.

`/media/pipeline` — move anything through its stages (idea →
recording → editing → graphics → ready → published) from one place.

Tested with real boundary cases, not just happy paths: a video count
sitting one below the 14 target (correctly flagged), then exactly at
14 (correctly flips to "on target"); a quote from 3 days ago
(correctly flagged overdue) alongside one from today (correctly not
flagged, since it's still inside the 24-hour window); and confirmed
that marking a quote published moves it out of the overdue list and
into "recently published" in the same step.

### What's still genuinely open
- Live testing of the Claude/Telegram briefing calls with real
  credentials — still can't do this myself here
- Personal performance analytics (prayer consistency, delegation,
  discipline) from the original master prompt — not built anywhere

## Phase 7 — LoveWorld Ministry Programs Calendar

Your Jul'26-Feb'27 ministry calendar is now built in, with real
guidance per event, not just a date.

**Bulk import**: `/calendar` shows an import button (admin only)
that loads all 57 events from the official calendar in one click —
parsed directly from the PDF, correctly handling multi-day programs
(e.g. "Road to Healing Streams," Jul 9-23) as a single entry so you
don't get 15 separate prep-alerts for one program. Safe to click
again — already-imported events are skipped, never duplicated.

**Priority + guidance, automatically**: every event is classified by
a keyword-matching rule set (`event_intelligence.py`) — no API call,
no waiting, same answer every time. Each gets:
- A priority (High/Medium/Low)
- Specific mobilization & coordination guidance for your team/cells
- Personal preparation guidance for you

For example, an IPPC gets a 3-week prep window with guidance about
venue/delegate logistics and briefing your cell leaders before you're
away; a Global Prayer and Fasting gets guidance about cascading
fasting details and corporate prayer timing. All of it is editable
per event if you want to override the suggestion.

**The 7-day view**: `/calendar` splits events into "starting within
7 days" (full guidance shown inline) and "further out." A third
section — "past, not yet marked done" — catches anything whose date
passed without being marked done, so it doesn't just silently
disappear or show a confusing negative day count (an actual bug I
caught while testing this, fixed before shipping).

**In your daily briefing, automatically**: any program starting
within 7 days now appears in the AI-written morning briefing too —
this is your "notify me a week ahead" request, delivered through the
same Telegram pipeline as everything else, not a separate system to
check.

### What I tested before shipping
- The classifier against all 41 distinct event names in the real
  calendar — every LoveWorld-specific type (Healing Streams, IPPC,
  Global Communion, Prayer and Fasting, Rhapathon, YLWS, etc.) got a
  specific match; only one truly generic conference name fell back
  to the sensible default
- The real import route end to end: 57 events landed with correct
  priority breakdown (44 high / 10 medium / 3 low), spot-checked one
  IPPC entry's exact 3-week prep window and mobilization text
  character-for-character
- Idempotency: re-ran the import and confirmed exactly 0 new events
  the second time
- The this-week/later/past split against today's actual date — the
  one real event that's genuinely within 7 days showed up correctly,
  and I caught and fixed a real bug where an already-passed event
  displayed as "-2 days away" instead of being handled sensibly
- The full path into the AI briefing preview — confirmed the section
  appears with correct priority tags and guidance text
