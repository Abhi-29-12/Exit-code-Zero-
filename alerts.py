"""Alert classification and problem-first ordering for PaperTrail."""

from config import SILENT_SECONDS, STALLED_SECONDS

ALERT_PRIORITY = {
    "SILENT": 0,
    "STALLED": 1,
    "WILL BE LATE": 2,
    "ON TIME": 3,
    "DELIVERED": 4,
}


def compute_order_status(order: dict, truck: dict, now: float) -> dict:
    """Compute alert, ETA, and display metadata for a single order."""
    progress = float(truck["progress"])
    drop_point = float(order["drop_point"])
    deadline_ts = float(order["deadline_ts"])
    elapsed = max(1.0, now - float(truck["started_at"]))
    avg_speed = progress / elapsed
    anomaly = None

    if order["delivered_at"] is not None or progress >= drop_point:
        alert = "DELIVERED"
        eta_delta = 0.0
        delay_risk_pct = 0
        reason = "Dropped off"
    else:
        since_update = max(0.0, now - float(truck["last_update_at"]))
        since_progress = max(0.0, now - float(truck["last_progress_at"]))
        speed = float(truck["speed_pct_per_sec"])
        remaining_pct = max(0.0, drop_point - progress)

        if since_update >= SILENT_SECONDS:
            alert = "SILENT"
            eta_delta = None
            delay_risk_pct = 95
            anomaly = "Telemetry blackout"
            reason = f"No signal for {since_update:.0f}s"
        elif since_progress >= STALLED_SECONDS:
            alert = "STALLED"
            eta_delta = None
            delay_risk_pct = 85
            anomaly = "Zero-velocity stall"
            reason = f"No movement for {since_progress:.0f}s"
        else:
            if avg_speed > 1.0 and speed < (0.4 * avg_speed):
                anomaly = "Sudden slowdown"
            # Estimate ETA from recent speed; if truck hasn't moved yet, use elapsed time check
            if speed > 0.0:
                eta_ts = now + (remaining_pct / speed)
                eta_delta = eta_ts - deadline_ts
                if eta_ts > deadline_ts:
                    alert = "WILL BE LATE"
                    delay_risk_pct = min(99, max(60, int(round(65 + eta_delta * 2))))
                    reason = f"ETA +{eta_delta:.0f}s past deadline"
                else:
                    alert = "ON TIME"
                    margin = deadline_ts - eta_ts
                    delay_risk_pct = max(5, min(55, int(round(50 - margin * 3))))
                    reason = f"ETA {max(0.0, eta_ts - now):.0f}s"
            else:
                eta_delta = None
                if now > deadline_ts:
                    alert = "WILL BE LATE"
                    delay_risk_pct = 90
                    reason = "Past deadline"
                else:
                    alert = "ON TIME"
                    delay_risk_pct = 15
                    reason = "Starting route"

    seconds_to_deadline = deadline_ts - now
    return {
        "id": order["id"],
        "truck_id": order["truck_id"],
        "truck_name": truck["name"],
        "route_name": truck["route_name"],
        "destination": order["destination"],
        "reams": order["reams"],
        "drop_point": drop_point,
        "truck_progress": round(progress, 1),
        "tracking_off": bool(truck.get("tracking_off", 0)),
        "deadline_in_sec": round(seconds_to_deadline, 1),
        "alert": alert,
        "reason": reason,
        "is_problem": alert in ("SILENT", "STALLED", "WILL BE LATE"),
        "priority": ALERT_PRIORITY[alert],
        "eta_delta_sec": round(eta_delta, 1) if eta_delta is not None else None,
        "delay_risk_pct": delay_risk_pct,
        "anomaly": anomaly,
    }


def build_dashboard_state(
    trucks_rows: list,
    orders_rows: list,
    now: float,
    deliveries_rows: list | None = None,
) -> dict:
    """Assemble full dashboard payload with problem orders sorted first."""
    trucks_by_id = {row["id"]: dict(row) for row in trucks_rows}
    deliveries_by_order = {
        row["order_id"]: dict(row) for row in (deliveries_rows or [])
    }
    enriched_orders = [
        compute_order_status(dict(o), trucks_by_id[o["truck_id"]], now)
        for o in orders_rows
    ]
    for order in enriched_orders:
        delivery = deliveries_by_order.get(order["id"])
        if delivery:
            order["pod"] = {
                "recipient": delivery["recipient"],
                "timestamp": delivery["timestamp"],
                "verified": True,
            }
        else:
            order["pod"] = None
    enriched_orders.sort(key=lambda o: (o["priority"], o["deadline_in_sec"], o["id"]))

    # Determine each truck's worst active alert for schematic map colouring
    trucks_out = []
    for tid, truck in trucks_by_id.items():
        truck_orders = [o for o in enriched_orders if o["truck_id"] == tid]
        if truck_orders:
            worst = min(truck_orders, key=lambda o: o["priority"])
            truck_alert = worst["alert"]
        else:
            truck_alert = "ON TIME"
        tracking_off = bool(truck.get("tracking_off", 0))
        if tracking_off:
            truck_alert = "SILENT"

        trucks_out.append(
            {
                "id": tid,
                "name": truck["name"],
                "route_name": truck["route_name"],
                "origin": truck["origin"],
                "destination": truck["destination"],
                "progress": round(float(truck["progress"]), 1),
                "speed_pct_per_sec": round(float(truck["speed_pct_per_sec"]), 2),
                "alert": truck_alert,
                "tracking_off": tracking_off,
                "last_seq": truck["last_seq"],
                "last_latency_ms": round(float(truck.get("last_latency_ms", 0.0)), 1),
                "lat": truck.get("live_lat"),
                "lng": truck.get("live_lng"),
                "since_update_sec": round(max(0.0, now - float(truck["last_update_at"])), 1),
                "since_progress_sec": round(max(0.0, now - float(truck["last_progress_at"])), 1),
                "drop_points": [
                    {"id": o["id"], "drop_point": o["drop_point"], "alert": o["alert"]}
                    for o in truck_orders
                ],
            }
        )

    counts = {k: 0 for k in ALERT_PRIORITY}
    for o in enriched_orders:
        counts[o["alert"]] += 1

    return {
        "server_time": now,
        "orders": enriched_orders,
        "trucks": trucks_out,
        "counts": counts,
    }
