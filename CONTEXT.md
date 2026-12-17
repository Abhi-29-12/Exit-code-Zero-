# CONTEXT.md — Branch Wars: Code Edition (Team Exit Code Zero)

Read this first. Everything about the event, the product, the repo and
the rules of working is here. Last updated: 17 Dec 2026, ~12:55 IST
(Day 1, Checkpoint 1 done, Checkpoint 2 memo expected later today).

## The event

- Branch Wars: Code Edition — headline hackathon of EXCEPTIONS 2026
  ("The Office Edition"), MCA dept, RV College of Engineering (RVCE),
  Bengaluru. Venue: Innovation Hub & MCA 210.
- Day 1: Thu 17 Dec 2026, 10:30 AM–6:00 PM. Day 2: Fri 18 Dec,
  9:00 AM–1:00 PM. Demo/judging on Day 2, exact time TBD at venue.
- Prizes: ₹8,000 winner / ₹3,500 runner-up. Fee ₹600 + GST per team.
- Coordinators: Abhishek Shidling +91 94814 30599,
  TG Pranav Hathwar +91 99453 22145.
- Format: each team picks ONE of 4 paths. The problem is revealed in
  stages — 4 mandatory checkpoints (2 per day). Each checkpoint memo
  adds/changes/removes requirements. Adapt the existing solution,
  never restart.
- Demos at Checkpoint 2 and Checkpoint 4: judges walk through commit
  history, changes made, what was reverted/revised when requirements
  conflicted, and a working solution.
- Judging: working product (runs end to end), checkpoint handling,
  SDG alignment, design, usefulness, demo and pitch. Weights unpublished.
- Rules that matter: Git/GitHub mandatory, commit at checkpoints,
  share repo with coordinators via the form, AI tools allowed, all
  code written during the event, no work outside the allotted
  schedule, copying = disqualification, judges' decision final.

## The team

- Pavan G, Aditya V P, Abhishek R B, Vinod S. First hackathon for
  Aditya. Three members know AI/tools, one is a general member.
- Team name / Team ID (FEST ID) / leader: confirm at venue and fill in.

## Our path — read carefully, names are swapped

- We chose **Path 4**. In the Checkpoint 1 deck, Path 4 =
  **Supply Chain Disaster, "The Shipment Tracker"**: real-time paper
  shipment tracking (Cloud, Data Science, Networks, Agentic AI).
- WARNING: the official Rules PDF swaps Path 3/4 names (PDF Path 3 =
  Supply Chain, Path 4 = Dunder Mifflinverse virtual office). The
  Checkpoint deck and coordinators win. Confirm with a coordinator
  that Path 4 = Shipment Tracker before Checkpoint 2.
- The Path Selection Google Form uses different labels again (Smart
  Infrastructure / HealthTech / AI for Social Good / ClimateTech).
  Venue form/briefing wins over every document.

## The product — PaperTrail

One line: **"A map shows you a dot. PaperTrail shows you a decision."**
Tracking maps show where a truck is. PaperTrail shows which shipment
is in trouble right now, proves the data is not faked, and tells the
manager the next action. SDG alignment: **9 + 12 only** (never claim 13).

Stack: Flask + SQLite + Server-Sent Events (1-second server push, no
refresh). Member-built core, extended during Checkpoint 1.

What it does:
- Real-time shipment tracking across Bengaluru routes, problem
  shipments sorted first.
- 5 alerts: SILENT / STALLED / WILL BE LATE / ON TIME / DELIVERED.
- Signed truck telemetry: per-truck HMAC-SHA256, replay protection.
- SHA-256 hash-chained ledger; "Verify history" proves data is intact
  and detects tampering.
- Dispatch Agent: reads each alert state and recommends the next
  action (call driver / reroute / notify customer) live on the
  dashboard. Manager clicks **Approve** and the action is recorded in
  the Dispatch Agent Action Log with time. Agent recommends, human
  approves, everything is logged — that is our agentic story.
- Search by order/truck/destination, SVG Bengaluru map,
  proof-of-delivery receipts, pytest tests.

Module map (a new memo should change ONE module):
- `app.py` — Flask app + SSE stream
- `alerts.py` — alert rules (SILENT/STALLED/WILL BE LATE logic)
- `config.py` — routes, deadlines, thresholds, labels
- `db.py` — SQLite + hash-chain ledger
- `simulator.py` — signed truck telemetry simulator (30s demo)
- `tamper.py` — demo tamper script for verify-history moment
- `templates/`, `static/` — dashboard UI
- `tests/` — pytest suite
- `backup-frontend/` — earlier frontend-only tracker, backup only,
  do not demo it as the main product.
- `DEMO.md` — demo runbook, pitch, judge answers. `EVALS.md` — 10
  eval cases + predicted Checkpoint 3/4 memo survival plan.

## How to run the demo (exact order, do not improvise)

1. Terminal 1: `.\.venv\Scripts\python.exe app.py`
2. Browser: http://127.0.0.1:5000 — wait for the LIVE pill, click Reset.
3. Terminal 2: `.\.venv\Scripts\python.exe simulator.py`
4. Talk while alerts land (~30s): WILL BE LATE first, then STALLED,
   SILENT, DELIVERED. Narrate each alert as it appears.
5. Approve one agent action live; show the action log entry.
6. Click Verify history — green intact banner.
7. Optional finisher: run `tamper.py`, Verify again — red banner
   naming the tampered entry. Reset after.
Golden rule: **Reset → simulator → talk.** Rehearse on the demo
laptop AND one backup laptop before every checkpoint demo.

## The repo

- Working repo (private): `Aditya-vp07/branch-wars-exit-code-zero-test`
  — all work happens here. Team pulls latest before demoing.
- `Abhi-29-12/Exit-code-Zero-` is Abhishek's repo: **do not push
  anything there without Aditya explicitly saying so.** It is empty.
- Commit history so far (all author ADITYA V P), tag `checkpoint-1`:
  - `526aa0f` checkpoint-1: real-time shipment tracker v1 (backup)
  - `af88871` checkpoint-1: PaperTrail real-time tracking, SSE alerts
  - `07856a2` checkpoint-1: dispatch agent recommendations, POD fix
  - `8d5f68f` docs: demo runbook, SDG alignment, judge answers
  - `ff68585` docs: pitch hook, SDG 9+12 correction, tagline
  - `58b669b` checkpoint-1: search + approvable agent actions + log
  - `19dba36` docs: eval cases, memo survival plan, agent tool names
- Never commit `.venv`, the SQLite db, or `__pycache__` (.gitignore
  covers them). The member zip contained a 28MB .venv — keep it out.

## Working rules for any AI agent helping this team

- Aditya is the decision maker. Reply fast, short, actionable.
  English or Kanglish only. No generic advice — verdicts with reasons.
- Before any commit: show files changed + commit message + test
  result, explain the change in 2 lines, and commit+push only after
  Aditya's explicit yes. After pushing, report the commit hash.
- Only Aditya's private test repo gets commits. Never Abhi's repo.
- Per checkpoint memo: state what changed (add/change/remove), make
  the smallest working change, give exact code, suggest the commit
  message, and say what NOT to build. Adapt, never restart.
- Never claim code works untested when it is testable. Run the tests
  / eval cases in EVALS.md before every demo.
- Do not add Kannada voice, WhatsApp interface, MCP or RAG now —
  evaluated and rejected for Checkpoint 1/2, they break the demo.
  Two edges are enough: human approval + audit log.
- Every team member must be able to explain the code. Keep changes
  modular and readable; every statement on its own line.
- AI use is disclosed honestly (event allows AI tools). Code was
  written during the event.

## Known dangers (fix in this order)

1. All commits show one author. Judges inspect commit history at
   Checkpoint 2 — every member should make at least one real commit
   before then.
2. Demo fragility: .venv + two terminals + exact order. Rehearse;
   keep a backup laptop ready with latest code pulled.
3. Abhi-29-12's collaborator invite to the test repo was still
   pending acceptance — he cannot see the repo until he accepts.
4. Path 4 name-swap (above) — get coordinator confirmation.
5. Unknowns to fill in: team name, Team ID, leader, path form
   submitted or not, Checkpoint 2 memo time, Day 2 demo time.

## Predicted later memos (from EVALS.md, be ready)

Customer notification, warehouse-closed reroute, manager approval
flow, audit/compliance ask, regional language/WhatsApp ask. For each,
the switch is planned in EVALS.md — the agent action log and modular
alerts/config are the hooks. Build only what the memo reveals.
