"""Flask server and Server-Sent Events stream for PaperTrail."""

import json
import math
import os
import queue
import threading
import time

from flask import Flask, Response, jsonify, render_template, request

from alerts import build_dashboard_state
from config import AVAILABLE_ROUTES, DB_PATH, TRUCKS
from copilot import generate_recommendations
from db import (
    create_order,
    get_connection,
    init_db,
    record_delivery,
    record_update,
    reset_db,
    sign_delivery,
    sign_update,
    update_truck_route,
    verify_delivery_chain,
    verify_ledger,
)
from inventory import compute_inventory_state


class Broadcaster:
    """Thread-safe pub/sub for pushing live dashboard updates to SSE clients."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: list[queue.Queue] = []

    def subscribe(self) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=1)
        with self._lock:
            self._subscribers.append(q)
        return q

    def unsubscribe(self, q: queue.Queue) -> None:
        with self._lock:
            if q in self._subscribers:
                self._subscribers.remove(q)

    def notify(self) -> None:
        with self._lock:
            for q in list(self._subscribers):
                try:
                    q.get_nowait()
                except queue.Empty:
                    pass
                try:
                    q.put_nowait("update")
                except queue.Full:
                    pass


def create_broadcaster() -> Broadcaster:
    """Return in-memory Broadcaster (swap for Redis Pub/Sub when REDIS_URL is set)."""
    # Production scaling hook: if os.environ.get("REDIS_URL"), return RedisBroadcaster(...)
    return Broadcaster()


def create_app(db_path: str | None = None) -> Flask:
    """Create and configure the Flask application."""
    app = Flask(__name__)
    target_db = db_path or DB_PATH
    app.config["DB_PATH"] = target_db
    broadcaster = create_broadcaster()
    events_lock = threading.Lock()
    last_alerts: dict[str, str] = {}
    live_events: list[dict] = []
    approved_actions: set[str] = set()

    init_db(target_db)

    def push_event(alert: str, message: str, ts: float) -> None:
        live_events.insert(0, {"alert": alert, "message": message, "timestamp": ts})
        del live_events[15:]

    def current_state(now: float | None = None) -> dict:
        ts = now if now is not None else time.time()
        conn = get_connection(target_db)
        try:
            trucks = conn.execute("SELECT * FROM trucks ORDER BY id ASC").fetchall()
            orders = conn.execute("SELECT * FROM orders ORDER BY id ASC").fetchall()
            deliveries = conn.execute("SELECT * FROM deliveries ORDER BY id ASC").fetchall()
            inventory_rows = conn.execute("SELECT * FROM inventory ORDER BY hub ASC").fetchall()
        finally:
            conn.close()
        state = build_dashboard_state(trucks, orders, ts, deliveries)
        state["inventory"] = compute_inventory_state(inventory_rows, state["orders"], ts)
        with events_lock:
            for o in state["orders"]:
                prev = last_alerts.get(o["id"])
                if prev is not None and prev != o["alert"]:
                    push_event(
                        o["alert"],
                        f"{o['id']} ({o['truck_id']}) -> {o['alert']}: {o['reason']}",
                        ts,
                    )
                last_alerts[o["id"]] = o["alert"]
            state["events"] = list(live_events)
            state["copilot"] = generate_recommendations(state["orders"], approved_actions)
        return state

    @app.get("/")
    def index():
        return render_template("index.html")

    @app.get("/shipments/new")
    def new_shipment_page():
        return render_template("new_shipment.html", trucks=TRUCKS)

    @app.get("/driver")
    def driver_page():
        state = current_state()
        return render_template("driver.html", trucks=state["trucks"])

    @app.get("/routes")
    def routes_page():
        state = current_state()
        return render_template(
            "routes.html",
            trucks=state["trucks"],
            routes=AVAILABLE_ROUTES,
        )

    @app.get("/api/state")
    def api_state():
        return jsonify(current_state())

    @app.post("/api/orders")
    def api_create_order():
        payload = request.get_json(silent=True) or {}
        try:
            order_id = str(payload.get("order_id") or "").strip()
            if not order_id:
                order_id = f"ORD-{int(time.time()) % 10000:04d}"
            truck_id = str(payload["truck_id"])
            destination = str(payload["destination"])
            reams = int(payload["reams"])
            drop_point = float(payload["drop_point"])
            deadline_offset_sec = float(payload["deadline_offset_sec"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"ok": False, "error": "Missing or invalid shipment fields"}), 400

        ok, status, message, order = create_order(
            order_id=order_id,
            truck_id=truck_id,
            destination=destination,
            reams=reams,
            drop_point=drop_point,
            deadline_offset_sec=deadline_offset_sec,
            db_path=target_db,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        with events_lock:
            push_event(
                "ON TIME",
                f"NEW SHIPMENT: {order['id']} ({truck_id} -> {order['destination']}, {reams} reams)",
                time.time(),
            )
        broadcaster.notify()
        return jsonify({"ok": True, "message": message, "order": order}), 201

    @app.get("/api/orders/<order_id>")
    def api_get_order(order_id: str):
        target = order_id.strip().upper()
        state = current_state()
        order = next((o for o in state["orders"] if o["id"].upper() == target), None)
        if order is None:
            order = next(
                (
                    o
                    for o in state["orders"]
                    if o["id"].upper() == f"ORD-{target}" or target in o["id"].upper()
                ),
                None,
            )
        if order is None:
            return jsonify({"ok": False, "error": f"Shipment {target} not found"}), 404
        truck = next((t for t in state["trucks"] if t["id"] == order["truck_id"]), None)
        return jsonify({"ok": True, "order": order, "truck": truck})

    @app.post("/api/update")
    def api_update():
        payload = request.get_json(silent=True) or {}
        required = ("truck_id", "seq", "progress", "timestamp", "signature")
        missing = [k for k in required if k not in payload]
        if missing:
            return jsonify({"ok": False, "error": f"Missing fields: {', '.join(missing)}"}), 400

        try:
            truck_id = str(payload["truck_id"])
            seq = int(payload["seq"])
            progress = float(payload["progress"])
            timestamp = float(payload["timestamp"])
            signature = str(payload["signature"])
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid field types"}), 400

        if not math.isfinite(progress) or not math.isfinite(timestamp):
            return jsonify({"ok": False, "error": "Progress and timestamp must be finite numbers"}), 400

        lat = payload.get("lat")
        lng = payload.get("lng")
        if lat is not None or lng is not None:
            try:
                lat = float(lat)
                lng = float(lng)
            except (TypeError, ValueError):
                return jsonify({"ok": False, "error": "Invalid lat/lng"}), 400
            if not math.isfinite(lat) or not math.isfinite(lng):
                return jsonify({"ok": False, "error": "lat/lng must be finite"}), 400

        ok, status, message = record_update(
            truck_id=truck_id,
            seq=seq,
            progress=progress,
            timestamp=timestamp,
            signature=signature,
            db_path=target_db,
            lat=lat,
            lng=lng,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        broadcaster.notify()
        return jsonify({"ok": True, "message": message}), 200

    @app.post("/api/reset")
    def api_reset():
        reset_db(target_db)
        with events_lock:
            last_alerts.clear()
            live_events.clear()
            approved_actions.clear()
        broadcaster.notify()
        return jsonify({"ok": True, "message": "Simulation state reset"})

    @app.post("/api/copilot/approve")
    def api_copilot_approve():
        payload = request.get_json(silent=True) or {}
        action_id = str(payload.get("action_id", "")).strip()
        summary = str(payload.get("summary", "")).strip() or f"Approved {action_id}"
        if not action_id:
            return jsonify({"ok": False, "error": "Missing action_id"}), 400
        with events_lock:
            approved_actions.add(action_id)
            push_event("ON TIME", f"CO-PILOT EXECUTED: {summary}", time.time())
        broadcaster.notify()
        return jsonify({"ok": True, "message": f"Executed: {summary}"}), 200

    @app.post("/api/inventory/restock")
    def api_inventory_restock():
        payload = request.get_json(silent=True) or {}
        hub = str(payload.get("hub", "")).strip()
        if not hub:
            return jsonify({"ok": False, "error": "Hub is required"}), 400
        try:
            reams = int(payload.get("reams", 250))
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid reams"}), 400
        if reams < 1:
            return jsonify({"ok": False, "error": "Reams must be positive"}), 400

        state = current_state()
        truck_id = payload.get("truck_id")
        if not truck_id:
            healthy_trucks = [
                t for t in state["trucks"] if t["alert"] in ("ON TIME", "DELIVERED")
            ]
            chosen = healthy_trucks[0] if healthy_trucks else state["trucks"][0]
            truck_id = chosen["id"]

        order_id = f"RST-{int(time.time() * 10) % 10000:04d}"
        ok, status, message, order = create_order(
            order_id=order_id,
            truck_id=str(truck_id),
            destination=hub,
            reams=reams,
            drop_point=85.0,
            deadline_offset_sec=30.0,
            db_path=target_db,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        with events_lock:
            push_event(
                "ON TIME",
                f"RESTOCK DISPATCHED: {order['id']} ({reams} reams -> {hub} via {truck_id})",
                time.time(),
            )
        broadcaster.notify()
        return jsonify({"ok": True, "message": message, "order": order}), 201

    @app.post("/api/driver/gps")
    def api_driver_gps():
        payload = request.get_json(silent=True) or {}
        try:
            truck_id = str(payload["truck_id"])
            lat = float(payload["lat"])
            lng = float(payload["lng"])
        except (KeyError, TypeError, ValueError):
            return jsonify({"ok": False, "error": "truck_id, lat, and lng are required"}), 400

        if not math.isfinite(lat) or not math.isfinite(lng) or not (-90 <= lat <= 90) or not (-180 <= lng <= 180):
            return jsonify({"ok": False, "error": "Invalid GPS coordinates"}), 400

        conn = get_connection(target_db)
        try:
            truck = conn.execute(
                "SELECT last_seq, progress, live_lat, live_lng FROM trucks WHERE id = ?",
                (truck_id,),
            ).fetchone()
        finally:
            conn.close()

        if truck is None:
            return jsonify({"ok": False, "error": f"Unknown truck: {truck_id}"}), 404

        next_seq = int(truck["last_seq"]) + 1
        if "progress" in payload and payload["progress"] is not None:
            progress = max(0.0, min(100.0, float(payload["progress"])))
        else:
            prev_lat = truck["live_lat"]
            prev_lng = truck["live_lng"]
            moved = (
                prev_lat is not None
                and prev_lng is not None
                and math.hypot(lat - float(prev_lat), lng - float(prev_lng)) > 0.00005
            )
            step = 2.0 if moved or prev_lat is None else 0.0
            progress = min(100.0, float(truck["progress"]) + step)

        ts = time.time()
        sig = sign_update(truck_id, next_seq, progress, ts)
        ok, status, message = record_update(
            truck_id=truck_id,
            seq=next_seq,
            progress=progress,
            timestamp=ts,
            signature=sig,
            db_path=target_db,
            lat=lat,
            lng=lng,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        broadcaster.notify()
        return jsonify({
            "ok": True,
            "truck_id": truck_id,
            "seq": next_seq,
            "progress": round(progress, 1),
            "lat": lat,
            "lng": lng,
            "message": "Live GPS recorded",
        }), 200

    @app.post("/api/driver/gps-off")
    def api_driver_gps_off():
        payload = request.get_json(silent=True) or {}
        truck_id = str(payload.get("truck_id", "")).strip().upper()
        reason = str(payload.get("reason", "Location turned off on mobile")).strip()
        if not truck_id:
            return jsonify({"ok": False, "error": "truck_id is required"}), 400

        conn = get_connection(target_db)
        try:
            truck = conn.execute("SELECT id FROM trucks WHERE id = ?", (truck_id,)).fetchone()
            if truck is None:
                return jsonify({"ok": False, "error": f"Unknown truck: {truck_id}"}), 404
            # Backdate last_update_at so the dashboard marks the truck SILENT immediately
            conn.execute(
                "UPDATE trucks SET last_update_at = ?, speed_pct_per_sec = 0.0, tracking_off = 1 WHERE id = ?",
                (time.time() - 10.0, truck_id),
            )
            conn.commit()
        finally:
            conn.close()

        msg = f"TRACKING OFF: {truck_id} — {reason}"
        with events_lock:
            push_event("SILENT", msg, time.time())
        broadcaster.notify()
        return jsonify({"ok": True, "message": msg}), 200

    @app.post("/api/trucks/route")
    def api_update_truck_route():
        payload = request.get_json(silent=True) or {}
        truck_id = str(payload.get("truck_id", "")).strip()
        route_name = str(payload.get("route_name", "")).strip()
        origin = str(payload.get("origin", "")).strip()
        destination = str(payload.get("destination", "")).strip()

        matched = next((r for r in AVAILABLE_ROUTES if r["route_name"] == route_name), None)
        if matched and (not origin or not destination):
            origin = matched["origin"]
            destination = matched["destination"]
        if not route_name and origin and destination:
            route_name = f"{origin} -> {destination}"

        ok, status, message = update_truck_route(
            truck_id=truck_id,
            route_name=route_name,
            origin=origin,
            destination=destination,
            db_path=target_db,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        with events_lock:
            push_event("ON TIME", f"ROUTE ASSIGNED: {truck_id.upper()} -> {route_name}", time.time())
        broadcaster.notify()
        return jsonify({
            "ok": True,
            "truck_id": truck_id.upper(),
            "route_name": route_name,
            "origin": origin,
            "destination": destination,
            "message": message,
        }), 200

    @app.post("/api/delivery-confirmation")
    def api_delivery_confirmation():
        payload = request.get_json(silent=True) or {}
        required = (
            "order_id",
            "truck_id",
            "seq",
            "progress",
            "timestamp",
            "recipient",
        )
        missing = [key for key in required if key not in payload]
        if missing:
            return jsonify({"ok": False, "error": f"Missing fields: {', '.join(missing)}"}), 400

        try:
            order_id = str(payload["order_id"])
            truck_id = str(payload["truck_id"])
            seq = int(payload["seq"])
            progress = float(payload["progress"])
            timestamp = float(payload["timestamp"])
            recipient = str(payload["recipient"]).strip()
        except (TypeError, ValueError):
            return jsonify({"ok": False, "error": "Invalid field types"}), 400

        if not recipient:
            return jsonify({"ok": False, "error": "Recipient name is required"}), 400
        if not math.isfinite(progress) or not math.isfinite(timestamp):
            return jsonify({"ok": False, "error": "Progress and timestamp must be finite numbers"}), 400

        if "signature" in payload and payload["signature"] is not None:
            signature = str(payload["signature"])
        else:
            signature = sign_delivery(
                truck_id,
                order_id,
                seq,
                progress,
                timestamp,
                recipient,
            )

        ok, status, message = record_delivery(
            order_id=order_id,
            truck_id=truck_id,
            seq=seq,
            progress=progress,
            timestamp=timestamp,
            recipient=recipient,
            signature=signature,
            db_path=target_db,
        )
        if not ok:
            return jsonify({"ok": False, "error": message}), status

        with events_lock:
            push_event("DELIVERED", f"{order_id} ({truck_id}) POD signed by {recipient}", time.time())
        broadcaster.notify()
        return jsonify({"ok": True, "message": message}), 200

    @app.get("/api/verify")
    def api_verify():
        result = verify_ledger(target_db)
        pod_result = verify_delivery_chain(target_db)
        result["pod_intact"] = pod_result["intact"]
        result["pod_entries"] = pod_result["total_entries"]
        result["pod_message"] = pod_result["message"]
        if not pod_result["intact"]:
            result["intact"] = False
            result["message"] = (
                f"{result['message']}; {pod_result['message']}"
            )
        return jsonify(result)

    @app.get("/api/stream")
    def api_stream():
        def event_stream():
            q = broadcaster.subscribe()
            try:
                # Send initial snapshot immediately
                yield f"data: {json.dumps(current_state())}\n\n"
                while True:
                    try:
                        # Wake up on update OR every 1s so SILENT/STALLED timers tick live
                        q.get(timeout=1.0)
                    except queue.Empty:
                        pass
                    yield f"data: {json.dumps(current_state())}\n\n"
            finally:
                broadcaster.unsubscribe(q)

        return Response(
            event_stream(),
            mimetype="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    return app


app = create_app()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "0.0.0.0")
    app.run(host=host, port=port, debug=False, threaded=True)
