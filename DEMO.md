# PaperTrail — Demo Runbook

Path 4: The Shipment Tracker. Real-time paper shipment tracking for
Dunder Mifflin orders across Bengaluru routes.

## The one line

Tracking maps show where a truck is. PaperTrail shows which shipment
is in trouble right now, proves the data is not faked, and tells the
manager the next action.

## Run (member laptop)

1. Terminal 1: `.\.venv\Scripts\python.exe app.py`
2. Browser: http://127.0.0.1:5000 — wait for the LIVE pill, click Reset.
3. Terminal 2: `.\.venv\Scripts\python.exe simulator.py`
4. Watch 30 seconds: WILL BE LATE, STALLED, SILENT, DELIVERED appear live.
5. Click Verify history — green intact banner.
6. Optional last: `tamper.py`, then Verify history again. Reset after.

## Why it wins marks

- Working product: Flask + SQLite + Server-Sent Events, 1-second push,
  no refresh. Signed truck telemetry, hash-chained ledger, tests.
- Checkpoint handling: alerts, data and rules are separate modules
  (`alerts.py`, `config.py`, `db.py`), so a new memo changes one module.
- Agentic layer: the dispatch agent reads each alert state and
  recommends the next action for that truck and destination, live.
- Usefulness: problem shipments sort first. A manager acts on the
  shipment in trouble, not on a map full of healthy trucks.

## SDG alignment (honest)

- SDG 9 (Industry, Innovation and Infrastructure): resilient logistics
  infrastructure for small paper/print businesses.
- SDG 12 (Responsible Consumption and Production): catching a failing
  shipment before the deadline prevents the repeat trip - double fuel,
  double time, paper stock in the wrong place. We do not claim we
  measure carbon. We claim we prevent the repeat trip that causes it.

## Honest answers

- Real vs simulated: trucks are simulated sending signed updates every
  second, exactly like a real truck device. Server, alerts, agent and
  ledger are real. A GPS device replaces the simulator.
- AI: rule-based dispatch agent today. The same alert states can feed
  an LLM or notification service next.
- AI tools were used during the event as permitted by the rules.

## Opening hook (say before starting the simulator)

"Every tracking app answers: where is my shipment? That is the wrong
question. The manager needs to know which shipment is in trouble and
what to do in the next two minutes. PaperTrail sorts shipments by
danger. Watch." Start simulator, pause 3 seconds, let it move.

Memorable moment: Truck 3 goes silent. Count the seconds out loud.
At 8 it flips to SILENT, jumps to the top, agent action appears.

Tagline, once at that moment and once at the end:
"A map shows you a dot. PaperTrail shows you a decision."

Never say: AI-powered, blockchain, real-time GPS, carbon savings,
scalable to millions. Always say: problem-first, signed telemetry,
history cannot lie. One person talks, one person clicks.
