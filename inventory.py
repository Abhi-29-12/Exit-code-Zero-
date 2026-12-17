"""Real-time paper inventory shortage predictor and restock recommender (CP2)."""


INVENTORY_PRIORITY = {
    "STOCKOUT": 0,
    "SHORTAGE PREDICTED": 1,
    "LOW STOCK": 2,
    "HEALTHY": 3,
}


def compute_inventory_state(
    inventory_rows: list,
    enriched_orders: list[dict],
    now: float,
) -> list[dict]:
    """Project live stock levels, predict shortages, and recommend restock quantities."""
    active_by_hub: dict[str, list[dict]] = {}
    for order in enriched_orders:
        if order["alert"] != "DELIVERED":
            active_by_hub.setdefault(order["destination"], []).append(order)

    results: list[dict] = []
    for row in inventory_rows:
        hub = row["hub"]
        burn = float(row["burn_rate_per_sec"])
        reorder_pt = float(row["reorder_point"])
        target_stock = float(row["target_stock"])
        elapsed = max(0.0, now - float(row["updated_at"]))
        projected_stock = max(0.0, float(row["stock_reams"]) - burn * elapsed)
        stockout_in_sec = (projected_stock / burn) if burn > 0.0 else None

        incoming = active_by_hub.get(hub, [])
        incoming_reams = sum(int(o["reams"]) for o in incoming)
        blocked_incoming = [
            o for o in incoming if o["alert"] in ("SILENT", "STALLED", "WILL BE LATE")
        ]

        if projected_stock <= 0.0:
            status = "STOCKOUT"
            reason = "Out of paper stock"
        elif stockout_in_sec is not None and stockout_in_sec <= 20.0:
            status = "SHORTAGE PREDICTED"
            if blocked_incoming:
                b = blocked_incoming[0]
                reason = f"Empty in {stockout_in_sec:.0f}s; {b['id']} ({b['alert']})"
            else:
                reason = f"Empty in {stockout_in_sec:.0f}s at {burn:.1f}/s"
        elif blocked_incoming and projected_stock <= reorder_pt:
            status = "SHORTAGE PREDICTED"
            b = blocked_incoming[0]
            reason = f"Below {reorder_pt:.0f}r & {b['id']} is {b['alert']}"
        elif projected_stock <= reorder_pt:
            status = "LOW STOCK"
            reason = f"Below reorder point ({reorder_pt:.0f}r)"
        else:
            status = "HEALTHY"
            reason = (
                f"{stockout_in_sec:.0f}s buffer"
                if stockout_in_sec is not None
                else "Stable"
            )

        needed = max(0, int(round(target_stock - projected_stock - incoming_reams)))
        if status in ("STOCKOUT", "SHORTAGE PREDICTED") and needed == 0 and blocked_incoming:
            needed = max(100, int(round(reorder_pt)))

        results.append(
            {
                "hub": hub,
                "stock_reams": round(projected_stock, 1),
                "burn_rate_per_sec": round(burn, 1),
                "reorder_point": round(reorder_pt, 1),
                "target_stock": round(target_stock, 1),
                "stockout_in_sec": round(stockout_in_sec, 1)
                if stockout_in_sec is not None
                else None,
                "incoming_reams": incoming_reams,
                "incoming_orders": [o["id"] for o in incoming],
                "status": status,
                "priority": INVENTORY_PRIORITY[status],
                "reason": reason,
                "recommended_reams": needed,
            }
        )

    results.sort(key=lambda item: (item["priority"], item["stock_reams"], item["hub"]))
    return results
