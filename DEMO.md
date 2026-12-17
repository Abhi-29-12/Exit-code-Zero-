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
- SDG 11 (Sustainable Cities): fewer wasted trips across Bengaluru
  corridors through early delay detection and rerouting.
- SDG 13 (Climate Action): catching stalled and silent trucks early
  cuts idle fuel burn and repeat delivery trips. We do not claim a
  measured carbon number; the mechanism is fewer wasted kilometres.

## Honest answers

- Real vs simulated: trucks are simulated sending signed updates every
  second, exactly like a real truck device. Server, alerts, agent and
  ledger are real. A GPS device replaces the simulator.
- AI: rule-based dispatch agent today. The same alert states can feed
  an LLM or notification service next.
- AI tools were used during the event as permitted by the rules.
