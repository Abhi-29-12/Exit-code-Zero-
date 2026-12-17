# PaperTrail

Real-time paper shipment tracking system built with **Python, Flask, SQLite, Server-Sent Events (SSE), and plain HTML/CSS/JavaScript**.
Designed to highlight **which shipments are in trouble** (not just where they are), while securing telemetry with **per-truck HMAC-SHA256 signatures** and a **SHA-256 hash-chained ledger**.

## Setup

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Optionally set a custom HMAC secret (defaults to a clearly marked demo secret in `config.py`):

```powershell
$env:PAPERTRAIL_SECRET = "your-secret-here"
```

## Run

1. **Start the server**:
   ```powershell
   .\.venv\Scripts\python.exe app.py
   ```
2. **Open the dashboard**:
   Visit `http://127.0.0.1:5000` in your browser.
3. **Run the 30-second simulator** (in a second terminal):
   ```powershell
   .\.venv\Scripts\python.exe simulator.py
   ```
   Within 30 seconds, the dashboard will demonstrate all 5 alerts: `SILENT`, `STALLED`, `WILL BE LATE`, `ON TIME`, and `DELIVERED`.
4. **Verify & tamper demo**:
   - Click **Verify history** in the dashboard to confirm the SHA-256 ledger is intact.
   - Run `.\.venv\Scripts\python.exe tamper.py` to alter one ledger record, then click **Verify history** again to see tamper detection.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

## Architecture

- `config.py`: Reads `PAPERTRAIL_SECRET`, derives per-truck HMAC keys, and defines the 3 Bengaluru trucks and 6 paper orders.
- `db.py`: SQLite schema (`trucks`, `orders`, `ledger`, `deliveries`, `inventory`), HMAC-SHA256 signature verification, sequence-based replay protection, and SHA-256 hash-chain verification.
- `alerts.py`: Classifies each order (`SILENT >= 8s`, `STALLED >= 6s`, `WILL BE LATE`, `ON TIME`, `DELIVERED`) and sorts problem orders first.
- `app.py`: Flask HTTP API and SSE stream (`/api/stream`) with a 1-second tick so silence/stall timers update live.
- `inventory.py`: Checkpoint 2 inventory predictor — projects stock cover, discounts unreliable incoming shipments, and recommends restocking before a shortage.
- `copilot.py`: Dispatch co-pilot — rule-based recommendations per alert with manager approval and an action log.
- `templates/`, `static/`: Live dashboard with KPI strip, real Leaflet Bengaluru street map (OpenStreetMap tiles), problem-first order table, driver GPS page (`/driver`), routes and new-shipment pages.
- `simulator.py`: Sends signed 1-second truck updates for 30 seconds covering all alert states.
- `tamper.py`: Modifies one `ledger` row in SQLite to demonstrate hash-chain tamper detection.
- `Deliveries`: Provides signed proof-of-delivery receipts, a separate hash chain, and dashboard verification.

## Design Contribution

PaperTrail combines live shipment-risk classification with authenticated telemetry and verifiable delivery records:

- **Data integrity:** Truck telemetry is accepted only with a valid per-truck HMAC-SHA256 signature. A POD can only reference a recent verified truck update that has reached the order's drop point.
- **Tamper evidence:** Telemetry and POD records are protected by SHA-256 hash chains and checked by the history verification endpoint.
- **Accountability:** Each POD records the order, recipient name, timestamp, truck, and verified telemetry sequence.
- **Replay resistance:** Increasing truck sequence numbers and a 30-second freshness window reject reused or stale telemetry.
- **Operational value:** Managers can identify delivery risks and review tamper-evident POD receipts in the dashboard.

For this prototype, the server creates the POD signature after checking the truck's authenticated telemetry; the browser is not a trusted truck device. Recipient names are entered by the dashboard operator and are not independently identity-verified. A production deployment should collect the POD directly from an authenticated driver device and verify recipient identity or capture a recipient signature.

## Limitations & Next Steps

- **Single-process SQLite & in-memory SSE**: Works great for a single-node demo; production would use PostgreSQL + Redis pub/sub for horizontal scaling.
- **Route coordinates**: Real Bengaluru map with corridor waypoints; routes are not road-snapped routing. Map tiles need internet.
- **Proof of delivery**: Current POD is a server-issued, tamper-evident receipt tied to recent authenticated truck telemetry, not a recipient-signed receipt.
- **Driver GPS**: The `/driver` phone page is not authenticated in this prototype; the server signs its updates. Production would authenticate the driver device.
- **Next steps**: Webhook/SMS notifications on `SILENT`/`STALLED`, and exportable signed proof-of-delivery receipts.
