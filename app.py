"""Flask server and Server-Sent Events stream for PaperTrail."""

import json
import math
import os
import queue
import threading
import time

from flask import Flask, Response, jsonify, render_template, request

from alerts import build_dashboard_state
from config import DB_PATH
from copilot import generate_recommendations
from db import (
    get_connection,
    init_db,
    record_delivery,
    record_update,
    reset_db,
    sign_delivery,
    verify_delivery_chain,
    verify_ledger,
)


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
        finally:
            conn.close()
        state = build_dashboard_state(trucks, orders, ts, deliveries)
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

    @app.get("/api/state")
    def api_state():
        return jsonify(current_state())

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

        ok, status, message = record_update(
            truck_id=truck_id,
            seq=seq,
            progress=progress,
            timestamp=timestamp,
            signature=signature,
            db_path=target_db,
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
    app.run(host="127.0.0.1", port=port, debug=False, threaded=True)
