# PaperTrail — Evals and Memo Survival Plan

## 10 eval cases (run before every checkpoint demo)

| # | Input / situation | Expected behaviour | Pass if |
|---|---|---|---|
| 1 | Simulator starts, TRK-01 healthy | ORD-101 ON TIME then DELIVERED | Status flips live, no refresh |
| 2 | TRK-02 moves at 2%/s, deadline 12s | WILL BE LATE in first seconds | Alert + agent notify action shown |
| 3 | TRK-02 heartbeats, no movement 6s | STALLED | Alert + reroute action shown |
| 4 | TRK-03 silent 8s | SILENT, jumps to top | Agent call-driver action shown |
| 5 | Fake truck update, wrong signature | Server rejects 401 | Dashboard unchanged |
| 6 | Replayed old update, same sequence | Rejected | Progress does not go backwards |
| 7 | Search "Whitefield" | Only matching orders | Table filters, stream keeps running |
| 8 | Approve agent action | Action log entry with time | Log visible under table |
| 9 | Verify history after normal run | Ledger intact | Green banner |
| 10 | Tamper one ledger row, verify | Tamper detected | Red banner naming the entry |

## Predicted Checkpoint 3/4 memos and our switch

1. "Notify the customer" — agent action log already records the
   approved notification; next slice adds a customer message view
   reading the same log. No backend change needed first.
2. "New branch / warehouse closed, reroute" — trucks and orders live
   in config.py; add a branch there and a reroute action in the agent
   table. Map coordinates are the only manual part.
3. "Manager approval before action" — already built: agent
   recommends, manager approves, action is logged with a timestamp.
4. "Prove it works / audit" — Verify history + hash-chained ledger +
   this eval table.
5. "Regional language / WhatsApp" — alert states are five fixed
   strings; translate those strings and agent actions in one place.

## Agent tools (names judges can follow)

- get_shipment_status(order_id) -> alert, progress, deadline
- classify_risk(order) -> SILENT / STALLED / WILL BE LATE / ON TIME
- recommend_action(alert, truck, destination) -> next action text
- approve_action(order_id, action) -> timestamped action log entry
- verify_history() -> ledger intact or tampered entry
