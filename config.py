"""Configuration, routes, and seed data for PaperTrail."""

import hashlib
import hmac
import os

# Master secret read from environment, with a clearly marked demo default.
MASTER_SECRET = os.environ.get("PAPERTRAIL_SECRET", "demo-papertrail-secret-change-in-prod")
DB_PATH = os.environ.get("PAPERTRAIL_DB", "papertrail.db")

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


def get_truck_key(truck_id: str, master_secret: str | None = None) -> bytes:
    """Derive a per-truck HMAC-SHA256 key from the master secret."""
    secret = (master_secret if master_secret is not None else MASTER_SECRET).encode("utf-8")
    return hmac.new(secret, truck_id.encode("utf-8"), hashlib.sha256).digest()
