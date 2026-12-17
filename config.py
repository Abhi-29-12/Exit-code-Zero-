"""Configuration, routes, and seed data for PaperTrail."""

import hashlib
import hmac
import os

# Master secret read from environment, with a clearly marked demo default.
MASTER_SECRET = os.environ.get("PAPERTRAIL_SECRET", "demo-papertrail-secret-change-in-prod")
DB_PATH = os.environ.get(
    "PAPERTRAIL_DB",
    "/tmp/papertrail.db" if os.environ.get("VERCEL") else "papertrail.db",
)

SILENT_SECONDS = 8.0
STALLED_SECONDS = 6.0
TELEMETRY_FRESHNESS_SECONDS = 30.0

# 3 trucks on Bengaluru routes.
TRUCKS = [
    {
        "id": "TRK-01",
        "name": "Kaveri Express",
        "route_name": "Peenya -> Electronic City",
        "origin": "Peenya Industrial",
        "destination": "Electronic City",
    },
    {
        "id": "TRK-02",
        "name": "Nandi Cargo",
        "route_name": "Yeshwanthpur -> Whitefield",
        "origin": "Yeshwanthpur",
        "destination": "Whitefield",
    },
    {
        "id": "TRK-03",
        "name": "Lalbagh Freight",
        "route_name": "Kengeri -> Yelahanka",
        "origin": "Kengeri",
        "destination": "Yelahanka",
    },
]

AVAILABLE_ROUTES = [
    {
        "route_name": "Peenya -> Electronic City",
        "origin": "Peenya Industrial",
        "destination": "Electronic City",
    },
    {
        "route_name": "Yeshwanthpur -> Whitefield",
        "origin": "Yeshwanthpur",
        "destination": "Whitefield",
    },
    {
        "route_name": "Kengeri -> Yelahanka",
        "origin": "Kengeri",
        "destination": "Yelahanka",
    },
    {
        "route_name": "Silk Board -> Whitefield",
        "origin": "Silk Board",
        "destination": "Whitefield",
    },
    {
        "route_name": "Majestic -> Kempegowda Airport",
        "origin": "Majestic",
        "destination": "Kempegowda Airport",
    },
    {
        "route_name": "Electronic City -> Koramangala",
        "origin": "Electronic City",
        "destination": "Koramangala",
    },
]

# 6 orders across the 3 trucks (each order has ID, truck, destination, reams, drop point %, deadline offset in seconds).
INITIAL_ORDERS = [
    {
        "id": "ORD-101",
        "truck_id": "TRK-01",
        "destination": "Electronic City Phase 1",
        "reams": 250,
        "drop_point": 50.0,
        "deadline_offset_sec": 15.0,
    },
    {
        "id": "ORD-102",
        "truck_id": "TRK-01",
        "destination": "Hosur Road Print Hub",
        "reams": 180,
        "drop_point": 100.0,
        "deadline_offset_sec": 26.0,
    },
    {
        "id": "ORD-103",
        "truck_id": "TRK-02",
        "destination": "Indiranagar Press",
        "reams": 300,
        "drop_point": 45.0,
        "deadline_offset_sec": 12.0,
    },
    {
        "id": "ORD-104",
        "truck_id": "TRK-02",
        "destination": "Whitefield ITPL",
        "reams": 400,
        "drop_point": 95.0,
        "deadline_offset_sec": 21.0,
    },
    {
        "id": "ORD-105",
        "truck_id": "TRK-03",
        "destination": "Rajajinagar Print Co",
        "reams": 150,
        "drop_point": 40.0,
        "deadline_offset_sec": 28.0,
    },
    {
        "id": "ORD-106",
        "truck_id": "TRK-03",
        "destination": "Yelahanka Paper Depot",
        "reams": 220,
        "drop_point": 90.0,
        "deadline_offset_sec": 24.0,
    },
]

# Initial warehouse/client paper inventory for Checkpoint 2 (Inventory Predictor).
INITIAL_INVENTORY = [
    {
        "hub": "Electronic City Phase 1",
        "stock_reams": 220.0,
        "burn_rate_per_sec": 6.0,
        "reorder_point": 150.0,
        "target_stock": 500.0,
    },
    {
        "hub": "Hosur Road Print Hub",
        "stock_reams": 320.0,
        "burn_rate_per_sec": 5.0,
        "reorder_point": 160.0,
        "target_stock": 500.0,
    },
    {
        "hub": "Indiranagar Press",
        "stock_reams": 140.0,
        "burn_rate_per_sec": 7.0,
        "reorder_point": 180.0,
        "target_stock": 550.0,
    },
    {
        "hub": "Whitefield ITPL",
        "stock_reams": 190.0,
        "burn_rate_per_sec": 6.5,
        "reorder_point": 200.0,
        "target_stock": 600.0,
    },
    {
        "hub": "Rajajinagar Print Co",
        "stock_reams": 160.0,
        "burn_rate_per_sec": 5.5,
        "reorder_point": 150.0,
        "target_stock": 450.0,
    },
    {
        "hub": "Yelahanka Paper Depot",
        "stock_reams": 240.0,
        "burn_rate_per_sec": 5.0,
        "reorder_point": 160.0,
        "target_stock": 500.0,
    },
]


def get_truck_key(truck_id: str, master_secret: str | None = None) -> bytes:
    """Derive a per-truck HMAC-SHA256 key from the master secret."""
    secret = (master_secret if master_secret is not None else MASTER_SECRET).encode("utf-8")
    return hmac.new(secret, truck_id.encode("utf-8"), hashlib.sha256).digest()
