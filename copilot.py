"""Agentic AI Dispatch Co-Pilot for PaperTrail.

Watches live shipment state and generates actionable triage plans when
orders enter SILENT, STALLED, or high-risk WILL BE LATE states.
"""


def generate_recommendations(
    orders: list[dict],
    approved_ids: set[str] | None = None,
) -> list[dict]:
    """Build ranked dispatch recommendations for at-risk orders."""
    approved = approved_ids or set()
    recs: list[dict] = []

    for o in orders:
        alert = o["alert"]
        risk = int(o.get("delay_risk_pct", 0))
        if alert not in ("SILENT", "STALLED", "WILL BE LATE") and risk < 70:
            continue

        action_id = f"{o['id']}:{alert}"
        if action_id in approved:
            continue

        if alert == "SILENT":
            severity = "HIGH"
            diagnosis = (
                f"{o['truck_id']} lost telemetry ({o['reason']}). "
                f"{o['id']} ({o['destination']}, {o['reams']} reams) has {risk}% delay risk."
            )
            suggested_action = (
                f"Trigger backup cellular ping for {o['truck_id']} & alert {o['destination']}."
            )
            action_label = "Ping Backup & Alert"
        elif alert == "STALLED":
            severity = "HIGH"
            diagnosis = (
                f"{o['truck_id']} is stalled ({o['reason']}). "
                f"{o['id']} ({o['destination']}) is blocked at {o['truck_progress']}%."
            )
            suggested_action = (
                f"Dispatch driver check-in on {o['truck_id']} & prepare backup courier for {o['id']}."
            )
            action_label = "Dispatch Check-In"
        else:
            severity = "MEDIUM"
            diagnosis = (
                f"{o['id']} ({o['destination']}) is projected late ({o['reason']}, {risk}% risk)."
            )
            suggested_action = (
                f"Send automated ETA delay notice to {o['destination']} & prioritize unload slot."
            )
            action_label = "Notify & Prioritize"

        recs.append(
            {
                "id": action_id,
                "order_id": o["id"],
                "truck_id": o["truck_id"],
                "alert": alert,
                "severity": severity,
                "risk_pct": risk,
                "diagnosis": diagnosis,
                "suggested_action": suggested_action,
                "action_label": action_label,
            }
        )

    return recs[:4]
