# Dunder Mifflin Shipment Tracker

Branch Wars: Code Edition, Checkpoint 1, Path 4: The Shipment Tracker.

A real-time shipment tracking system for Dunder Mifflin paper shipments
across branches.

## Run locally

```bash
python -m http.server 8000
```

Open http://localhost:8000

## Features

- Live shipment dashboard with status, route, progress and ETA
- Simulated real-time updates every 4 seconds
- Search and filter by status
- Shipment detail view with delivery timeline
- Delay-risk prediction for every shipment
- Branch network health panel
- Agent check that scans delayed shipments and offline branches,
  then recommends actions
- Add a new shipment

## Structure

- `index.html` - page structure
- `style.css` - design
- `data.js` - branches, statuses and shipment data (edit here first
  when a checkpoint memo changes requirements)
- `app.js` - tracking logic, live simulation and agent checks

## Team

Pavan G, Aditya V P, Abhishek R B, Vinod S

AI tools were used during the event as permitted by the hackathon rules.
