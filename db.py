"""SQLite storage, HMAC-SHA256 verification, and SHA-256 hash-chained ledger."""

import hashlib
import hmac
import sqlite3
import time
import math

from config import (
    DB_PATH,
    INITIAL_INVENTORY,
    INITIAL_ORDERS,
    TELEMETRY_FRESHNESS_SECONDS,
    TRUCKS,
    get_truck_key,
)

GENESIS_HASH = "0" * 64


def get_connection(db_path: str | None = None) -> sqlite3.Connection:
    """Open a SQLite connection with row access by column name."""
    target = db_path or DB_PATH
    conn = sqlite3.connect(target, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout=5000")
    if target != ":memory:":
        conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db(db_path: str | None = None, now: float | None = None) -> None:
    """Create tables if needed and seed initial data when empty."""
    conn = get_connection(db_path)
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS trucks (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                route_name TEXT NOT NULL,
                origin TEXT NOT NULL,
                destination TEXT NOT NULL,
                progress REAL NOT NULL DEFAULT 0.0,
                speed_pct_per_sec REAL NOT NULL DEFAULT 0.0,
                last_progress_at REAL NOT NULL,
                last_update_at REAL NOT NULL,
                last_seq INTEGER NOT NULL DEFAULT 0,
                started_at REAL NOT NULL,
                last_latency_ms REAL NOT NULL DEFAULT 0.0,
                live_lat REAL,
                live_lng REAL,
                tracking_off INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS orders (
                id TEXT PRIMARY KEY,
                truck_id TEXT NOT NULL,
                destination TEXT NOT NULL,
                reams INTEGER NOT NULL,
                drop_point REAL NOT NULL,
                deadline_ts REAL NOT NULL,
                delivered_at REAL
            );

            CREATE TABLE IF NOT EXISTS ledger (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                seq INTEGER NOT NULL,
                truck_id TEXT NOT NULL,
                progress REAL NOT NULL,
                timestamp REAL NOT NULL,
                signature TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS deliveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                order_id TEXT NOT NULL UNIQUE,
                truck_id TEXT NOT NULL,
                seq INTEGER NOT NULL,
                progress REAL NOT NULL,
                timestamp REAL NOT NULL,
                recipient TEXT NOT NULL,
                signature TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS inventory (
                hub TEXT PRIMARY KEY,
                stock_reams REAL NOT NULL,
                burn_rate_per_sec REAL NOT NULL,
                reorder_point REAL NOT NULL,
                target_stock REAL NOT NULL,
                updated_at REAL NOT NULL
            );
            """
        )
        cols = {
            row["name"]
            for row in conn.execute("PRAGMA table_info(trucks)").fetchall()
        }
        if "last_latency_ms" not in cols:
            conn.execute(
                "ALTER TABLE trucks ADD COLUMN last_latency_ms REAL NOT NULL DEFAULT 0.0"
            )
        if "live_lat" not in cols:
            conn.execute("ALTER TABLE trucks ADD COLUMN live_lat REAL")
        if "live_lng" not in cols:
            conn.execute("ALTER TABLE trucks ADD COLUMN live_lng REAL")
        if "tracking_off" not in cols:
            conn.execute(
                "ALTER TABLE trucks ADD COLUMN tracking_off INTEGER NOT NULL DEFAULT 0"
            )
        existing = conn.execute("SELECT COUNT(*) FROM trucks").fetchone()[0]
        if existing == 0:
            _seed_data(conn, now=now)
        elif conn.execute("SELECT COUNT(*) FROM inventory").fetchone()[0] == 0:
            ts_inv = now if now is not None else time.time()
            for item in INITIAL_INVENTORY:
                conn.execute(
                    """
                    INSERT INTO inventory (
                        hub, stock_reams, burn_rate_per_sec, reorder_point, target_stock, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item["hub"],
                        item["stock_reams"],
                        item["burn_rate_per_sec"],
                        item["reorder_point"],
                        item["target_stock"],
                        ts_inv,
                    ),
                )
        conn.commit()
    finally:
        conn.close()


def reset_db(db_path: str | None = None, now: float | None = None) -> None:
    """Reset all trucks, orders, and ledger entries for a fresh run."""
    init_db(db_path, now=now)
    conn = get_connection(db_path)
    try:
        conn.execute("DELETE FROM ledger")
        conn.execute("DELETE FROM deliveries")
        conn.execute("DELETE FROM orders")
        conn.execute("DELETE FROM trucks")
        conn.execute("DELETE FROM inventory")
        _seed_data(conn, now=now)
        conn.commit()
    finally:
        conn.close()


def create_order(
    order_id: str,
    truck_id: str,
    destination: str,
    reams: int,
    drop_point: float,
    deadline_offset_sec: float,
    db_path: str | None = None,
    now: float | None = None,
) -> tuple[bool, int, str, dict | None]:
    """Validate and insert a new paper shipment order."""
    oid = order_id.strip().upper()
    dest = destination.strip()
    if not oid:
        return False, 400, "Order ID is required", None
    if not dest:
        return False, 400, "Destination is required", None
    if reams < 1:
        return False, 400, "Reams must be at least 1", None
    if not math.isfinite(drop_point) or drop_point <= 0 or drop_point > 100:
        return False, 400, "Drop point must be between 1 and 100", None
    if not math.isfinite(deadline_offset_sec) or deadline_offset_sec <= 0:
        return False, 400, "Deadline offset must be greater than 0 seconds", None

    ts = now if now is not None else time.time()
    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        truck = conn.execute("SELECT id FROM trucks WHERE id = ?", (truck_id,)).fetchone()
        if truck is None:
            return False, 404, f"Unknown truck: {truck_id}", None
        existing = conn.execute("SELECT 1 FROM orders WHERE id = ?", (oid,)).fetchone()
        if existing is not None:
            return False, 409, f"Order ID {oid} already exists", None

        deadline_ts = ts + float(deadline_offset_sec)
        conn.execute(
            """
            INSERT INTO orders (
                id, truck_id, destination, reams, drop_point, deadline_ts, delivered_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL)
            """,
            (oid, truck_id, dest, int(reams), float(drop_point), deadline_ts),
        )
        conn.commit()
        return True, 201, f"Shipment {oid} created", {
            "id": oid,
            "truck_id": truck_id,
            "destination": dest,
            "reams": int(reams),
            "drop_point": float(drop_point),
            "deadline_ts": deadline_ts,
        }
    finally:
        conn.close()


def update_truck_route(
    truck_id: str,
    route_name: str,
    origin: str,
    destination: str,
    db_path: str | None = None,
) -> tuple[bool, int, str]:
    """Update a truck's assigned route corridor, origin, and destination."""
    tid = truck_id.strip().upper()
    rname = route_name.strip()
    orig = origin.strip()
    dest = destination.strip()
    if not tid or not rname or not orig or not dest:
        return False, 400, "Truck ID, route name, origin, and destination are required"

    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        truck = conn.execute("SELECT id FROM trucks WHERE id = ?", (tid,)).fetchone()
        if truck is None:
            return False, 404, f"Unknown truck: {tid}"
        conn.execute(
            """
            UPDATE trucks
            SET route_name = ?, origin = ?, destination = ?
            WHERE id = ?
            """,
            (rname, orig, dest, tid),
        )
        conn.commit()
        return True, 200, f"Assigned {rname} to {tid}"
    finally:
        conn.close()


def _seed_data(conn: sqlite3.Connection, now: float | None = None) -> None:
    ts = now if now is not None else time.time()
    for truck in TRUCKS:
        conn.execute(
            """
            INSERT INTO trucks (
                id, name, route_name, origin, destination,
                progress, speed_pct_per_sec, last_progress_at,
                last_update_at, last_seq, started_at
            ) VALUES (?, ?, ?, ?, ?, 0.0, 0.0, ?, ?, 0, ?)
            """,
            (
                truck["id"],
                truck["name"],
                truck["route_name"],
                truck["origin"],
                truck["destination"],
                ts,
                ts,
                ts,
            ),
        )
    for order in INITIAL_ORDERS:
        conn.execute(
            """
            INSERT INTO orders (
                id, truck_id, destination, reams, drop_point, deadline_ts, delivered_at
            ) VALUES (?, ?, ?, ?, ?, ?, NULL)
            """,
            (
                order["id"],
                order["truck_id"],
                order["destination"],
                order["reams"],
                order["drop_point"],
                ts + order["deadline_offset_sec"],
            ),
        )
    for item in INITIAL_INVENTORY:
        conn.execute(
            """
            INSERT INTO inventory (
                hub, stock_reams, burn_rate_per_sec, reorder_point, target_stock, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                item["hub"],
                item["stock_reams"],
                item["burn_rate_per_sec"],
                item["reorder_point"],
                item["target_stock"],
                ts,
            ),
        )


def canonical_message(truck_id: str, seq: int, progress: float, timestamp: float) -> str:
    """Build canonical string signed by each truck."""
    return f"{truck_id}|{seq}|{progress:.4f}|{timestamp:.3f}"


def sign_update(
    truck_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    master_secret: str | None = None,
) -> str:
    """Compute HMAC-SHA256 hex signature using the per-truck key."""
    key = get_truck_key(truck_id, master_secret=master_secret)
    msg = canonical_message(truck_id, seq, progress, timestamp).encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def delivery_canonical_message(
    truck_id: str,
    order_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    recipient: str,
) -> str:
    return (
        f"{truck_id}|{order_id}|{seq}|{progress:.4f}|"
        f"{timestamp:.3f}|{recipient.strip()}"
    )


def sign_delivery(
    truck_id: str,
    order_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    recipient: str,
    master_secret: str | None = None,
) -> str:
    key = get_truck_key(truck_id, master_secret=master_secret)
    msg = delivery_canonical_message(
        truck_id, order_id, seq, progress, timestamp, recipient
    ).encode("utf-8")
    return hmac.new(key, msg, hashlib.sha256).hexdigest()


def verify_delivery_signature(
    truck_id: str,
    order_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    recipient: str,
    signature: str,
    master_secret: str | None = None,
) -> bool:
    expected = sign_delivery(
        truck_id,
        order_id,
        seq,
        progress,
        timestamp,
        recipient,
        master_secret=master_secret,
    )
    return hmac.compare_digest(expected, signature)


def compute_delivery_hash(
    order_id: str,
    truck_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    recipient: str,
    signature: str,
    prev_hash: str,
) -> str:
    payload = (
        f"{prev_hash}|{order_id}|{truck_id}|{seq}|{progress:.4f}|"
        f"{timestamp:.3f}|{recipient.strip()}|{signature}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_delivery(
    order_id: str,
    truck_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    recipient: str,
    signature: str,
    db_path: str | None = None,
    now: float | None = None,
) -> tuple[bool, int, str]:
    """Validate and record a signed proof-of-delivery confirmation."""
    if seq < 1:
        return False, 400, "Sequence number must be positive"
    if not recipient.strip():
        return False, 400, "Recipient name is required"
    if not math.isfinite(progress) or not math.isfinite(timestamp):
        return False, 400, "Progress and timestamp must be finite numbers"
    if not verify_delivery_signature(
        truck_id,
        order_id,
        seq,
        progress,
        timestamp,
        recipient,
        signature,
    ):
        return False, 401, "Invalid delivery HMAC signature"

    progress = max(0.0, min(100.0, float(progress)))
    current_time = now if now is not None else time.time()
    if abs(current_time - timestamp) > TELEMETRY_FRESHNESS_SECONDS:
        return False, 408, "Delivery timestamp is outside the allowed freshness window"

    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        truck = conn.execute("SELECT * FROM trucks WHERE id = ?", (truck_id,)).fetchone()
        if truck is None:
            return False, 404, f"Unknown truck: {truck_id}"
        order = conn.execute(
            "SELECT * FROM orders WHERE id = ?", (order_id,)
        ).fetchone()
        if order is None:
            return False, 404, f"Unknown order: {order_id}"
        if order["truck_id"] != truck_id:
            return False, 400, "Order is not assigned to this truck"
        existing_delivery = conn.execute(
            "SELECT 1 FROM deliveries WHERE order_id = ?", (order_id,)
        ).fetchone()
        if existing_delivery:
            return False, 409, "Proof of delivery already recorded"
        if float(truck["progress"]) < float(order["drop_point"]):
            return False, 409, "A verified truck update must reach the order drop point first"
        if seq != truck["last_seq"]:
            return False, 409, "Proof of delivery must reference the latest verified truck update"
        if abs(progress - float(truck["progress"])) > 0.051:
            return False, 400, "Proof-of-delivery progress must match verified truck progress"

        conn.execute(
            "UPDATE orders SET delivered_at = ? WHERE id = ?",
            (current_time, order_id),
        )

        last_delivery = conn.execute(
            "SELECT entry_hash FROM deliveries ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev_hash = last_delivery["entry_hash"] if last_delivery else GENESIS_HASH
        entry_hash = compute_delivery_hash(
            order_id,
            truck_id,
            seq,
            progress,
            timestamp,
            recipient,
            signature,
            prev_hash,
        )
        conn.execute(
            """
            INSERT INTO deliveries (
                order_id, truck_id, seq, progress, timestamp, recipient,
                signature, prev_hash, entry_hash
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                order_id,
                truck_id,
                seq,
                progress,
                timestamp,
                recipient.strip(),
                signature,
                prev_hash,
                entry_hash,
            ),
        )
        conn.commit()
        return True, 200, "Signed proof of delivery recorded"
    finally:
        conn.close()


def verify_signature(
    truck_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    signature: str,
    master_secret: str | None = None,
) -> bool:
    """Constant-time verification of a truck update's HMAC-SHA256 signature."""
    expected = sign_update(truck_id, seq, progress, timestamp, master_secret=master_secret)
    return hmac.compare_digest(expected, signature)


def compute_entry_hash(
    seq: int,
    truck_id: str,
    progress: float,
    timestamp: float,
    signature: str,
    prev_hash: str,
) -> str:
    """Compute SHA-256 hash linking this ledger entry to prev_hash."""
    payload = f"{prev_hash}|{seq}|{truck_id}|{progress:.4f}|{timestamp:.3f}|{signature}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def record_update(
    truck_id: str,
    seq: int,
    progress: float,
    timestamp: float,
    signature: str,
    db_path: str | None = None,
    now: float | None = None,
    lat: float | None = None,
    lng: float | None = None,
) -> tuple[bool, int, str]:
    """
    Validate signature + replay sequence, update truck/orders, and append to ledger.
    Returns (ok, http_status, message).
    """
    if seq < 1:
        return False, 400, "Sequence number must be positive"
    if not math.isfinite(progress) or not math.isfinite(timestamp):
        return False, 400, "Progress and timestamp must be finite numbers"
    if not verify_signature(truck_id, seq, progress, timestamp, signature):
        return False, 401, "Invalid HMAC signature"

    progress = max(0.0, min(100.0, float(progress)))
    current_time = now if now is not None else time.time()
    if abs(current_time - timestamp) > TELEMETRY_FRESHNESS_SECONDS:
        return False, 408, "Telemetry timestamp is outside the allowed freshness window"

    conn = get_connection(db_path)
    try:
        conn.execute("BEGIN IMMEDIATE")
        truck = conn.execute("SELECT * FROM trucks WHERE id = ?", (truck_id,)).fetchone()
        if truck is None:
            return False, 404, f"Unknown truck: {truck_id}"

        if seq <= truck["last_seq"]:
            return False, 409, f"Replayed or out-of-order seq {seq} (last_seq={truck['last_seq']})"

        old_progress = truck["progress"]
        last_progress_at = truck["last_progress_at"]
        speed = truck["speed_pct_per_sec"]

        if progress > old_progress:
            dt = max(0.2, current_time - truck["last_update_at"])
            instant_speed = (progress - old_progress) / dt
            speed = instant_speed if speed == 0.0 else (0.6 * instant_speed + 0.4 * speed)
            last_progress_at = current_time
        else:
            # No progress made; if stalled, reflect 0 instant speed when stalled threshold nears
            speed = 0.0

        latency_ms = max(0.0, round((current_time - timestamp) * 1000.0, 1))
        live_lat = lat if lat is not None else truck["live_lat"]
        live_lng = lng if lng is not None else truck["live_lng"]
        conn.execute(
            """
            UPDATE trucks
            SET progress = ?,
                speed_pct_per_sec = ?,
                last_progress_at = ?,
                last_update_at = ?,
                last_seq = ?,
                last_latency_ms = ?,
                live_lat = ?,
                live_lng = ?,
                tracking_off = 0
            WHERE id = ?
            """,
            (
                progress,
                speed,
                last_progress_at,
                current_time,
                seq,
                latency_ms,
                live_lat,
                live_lng,
                truck_id,
            ),
        )

        newly_delivered = conn.execute(
            """
            SELECT id, destination, reams
            FROM orders
            WHERE truck_id = ? AND delivered_at IS NULL AND drop_point <= ?
            """,
            (truck_id, progress),
        ).fetchall()

        conn.execute(
            """
            UPDATE orders
            SET delivered_at = ?
            WHERE truck_id = ? AND delivered_at IS NULL AND drop_point <= ?
            """,
            (current_time, truck_id, progress),
        )

        for d_order in newly_delivered:
            inv = conn.execute(
                "SELECT stock_reams, burn_rate_per_sec, updated_at FROM inventory WHERE hub = ?",
                (d_order["destination"],),
            ).fetchone()
            if inv is not None:
                elapsed = max(0.0, current_time - float(inv["updated_at"]))
                current_stock = max(
                    0.0,
                    float(inv["stock_reams"]) - float(inv["burn_rate_per_sec"]) * elapsed,
                )
                new_stock = current_stock + float(d_order["reams"])
                conn.execute(
                    "UPDATE inventory SET stock_reams = ?, updated_at = ? WHERE hub = ?",
                    (new_stock, current_time, d_order["destination"]),
                )

        last_row = conn.execute(
            "SELECT entry_hash FROM ledger ORDER BY id DESC LIMIT 1"
        ).fetchone()
        prev_hash = last_row["entry_hash"] if last_row else GENESIS_HASH
        entry_hash = compute_entry_hash(seq, truck_id, progress, timestamp, signature, prev_hash)

        conn.execute(
            """
            INSERT INTO ledger (seq, truck_id, progress, timestamp, signature, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (seq, truck_id, progress, timestamp, signature, prev_hash, entry_hash),
        )
        conn.commit()
        return True, 200, "Accepted"
    finally:
        conn.close()


def verify_ledger(db_path: str | None = None) -> dict:
    """Walk the entire ledger and verify every prev_hash link and entry_hash."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute("SELECT * FROM ledger ORDER BY id ASC").fetchall()
        expected_prev = GENESIS_HASH
        for idx, row in enumerate(rows, start=1):
            if row["prev_hash"] != expected_prev:
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Broken chain link at ledger entry #{row['id']}",
                }
            recomputed = compute_entry_hash(
                row["seq"],
                row["truck_id"],
                row["progress"],
                row["timestamp"],
                row["signature"],
                row["prev_hash"],
            )
            if not hmac.compare_digest(recomputed, row["entry_hash"]):
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Tampered record detected at ledger entry #{row['id']} ({row['truck_id']})",
                }
            if not verify_signature(
                row["truck_id"],
                row["seq"],
                row["progress"],
                row["timestamp"],
                row["signature"],
            ):
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Invalid truck signature at ledger entry #{row['id']} ({row['truck_id']})",
                }
            expected_prev = row["entry_hash"]

        return {
            "intact": True,
            "checked_entries": len(rows),
            "total_entries": len(rows),
            "broken_id": None,
            "message": f"Ledger intact ({len(rows)} verified entries)",
        }
    finally:
        conn.close()


def verify_delivery_chain(db_path: str | None = None) -> dict:
    """Verify the delivery receipt chain and each receipt's HMAC signature."""
    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            "SELECT * FROM deliveries ORDER BY id ASC"
        ).fetchall()
        expected_prev = GENESIS_HASH
        for idx, row in enumerate(rows, start=1):
            if row["prev_hash"] != expected_prev:
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Broken POD chain link at entry #{row['id']}",
                }
            recomputed = compute_delivery_hash(
                row["order_id"],
                row["truck_id"],
                row["seq"],
                row["progress"],
                row["timestamp"],
                row["recipient"],
                row["signature"],
                row["prev_hash"],
            )
            if not hmac.compare_digest(recomputed, row["entry_hash"]):
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Tampered POD detected at entry #{row['id']}",
                }
            if not verify_delivery_signature(
                row["truck_id"],
                row["order_id"],
                row["seq"],
                row["progress"],
                row["timestamp"],
                row["recipient"],
                row["signature"],
            ):
                return {
                    "intact": False,
                    "checked_entries": idx,
                    "total_entries": len(rows),
                    "broken_id": row["id"],
                    "message": f"Invalid POD signature at entry #{row['id']}",
                }
            expected_prev = row["entry_hash"]
        return {
            "intact": True,
            "checked_entries": len(rows),
            "total_entries": len(rows),
            "broken_id": None,
            "message": f"Delivery ledger intact ({len(rows)} verified POD entries)",
        }
    finally:
        conn.close()
