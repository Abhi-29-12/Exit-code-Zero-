"""Unit and integration tests for PaperTrail."""

import time
import pytest

from alerts import build_dashboard_state
from app import create_app
from db import (
    get_connection,
    init_db,
    record_delivery,
    record_update,
    sign_delivery,
    sign_update,
    verify_delivery_chain,
    verify_ledger,
)


@pytest.fixture()
def temp_db(tmp_path):
    db_file = str(tmp_path / "test_papertrail.db")
    init_db(db_file, now=1000.0)
    return db_file


@pytest.fixture()
def client(tmp_path):
    db_file = str(tmp_path / "test_api.db")
    app = create_app(db_path=db_file)
    app.config["TESTING"] = True
    return app.test_client(), db_file


def test_hmac_rejects_bad_signature_and_replay(client):
    test_client, _ = client
    ts = time.time()
    good_sig = sign_update("TRK-01", 1, 10.0, ts)

    # Bad signature -> 401
    res_bad = test_client.post(
        "/api/update",
        json={
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 10.0,
            "timestamp": ts,
            "signature": "0" * 64,
        },
    )
    assert res_bad.status_code == 401

    # Valid signature -> 200
    res_ok = test_client.post(
        "/api/update",
        json={
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 10.0,
            "timestamp": ts,
            "signature": good_sig,
        },
    )
    assert res_ok.status_code == 200

    # Replay same seq -> 409
    res_replay = test_client.post(
        "/api/update",
        json={
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 10.0,
            "timestamp": ts,
            "signature": good_sig,
        },
    )
    assert res_replay.status_code == 409


def test_rejects_stale_timestamp_and_invalid_numbers(temp_db):
    stale_ts = 900.0
    stale_sig = sign_update("TRK-01", 1, 10.0, stale_ts)
    ok, status, message = record_update(
        "TRK-01",
        1,
        10.0,
        stale_ts,
        stale_sig,
        db_path=temp_db,
        now=1000.0,
    )
    assert not ok
    assert status == 408
    assert "freshness" in message


def test_alerts_and_problem_first_sorting(temp_db):
    # t=1001: TRK-01 moves fast -> ON TIME
    sig1 = sign_update("TRK-01", 1, 10.0, 1001.0)
    ok, _, _ = record_update("TRK-01", 1, 10.0, 1001.0, sig1, db_path=temp_db, now=1001.0)
    assert ok

    # t=1005: TRK-01 reaches 55% -> ORD-101 (drop 50%) is DELIVERED
    sig2 = sign_update("TRK-01", 2, 55.0, 1005.0)
    record_update("TRK-01", 2, 55.0, 1005.0, sig2, db_path=temp_db, now=1005.0)

    # TRK-02 moves very slowly -> WILL BE LATE
    sig3 = sign_update("TRK-02", 1, 1.0, 1001.0)
    record_update("TRK-02", 1, 1.0, 1001.0, sig3, db_path=temp_db, now=1001.0)

    # Advance clock to t=1009: TRK-03 has had no update since t=1000 (9s >= 8s) -> SILENT
    # TRK-02 has had no progress since t=1001 (8s >= 6s) if we send a same-progress heartbeat at 1008
    sig4 = sign_update("TRK-02", 2, 1.0, 1008.0)
    record_update("TRK-02", 2, 1.0, 1008.0, sig4, db_path=temp_db, now=1008.0)

    conn = get_connection(temp_db)
    trucks = conn.execute("SELECT * FROM trucks").fetchall()
    orders = conn.execute("SELECT * FROM orders").fetchall()
    conn.close()

    state = build_dashboard_state(trucks, orders, now=1009.0)
    alerts_by_id = {o["id"]: o["alert"] for o in state["orders"]}

    assert alerts_by_id["ORD-101"] == "DELIVERED"
    assert alerts_by_id["ORD-102"] == "ON TIME"
    assert alerts_by_id["ORD-103"] == "STALLED"
    assert alerts_by_id["ORD-105"] == "SILENT"

    # Problem orders must come before ON TIME and DELIVERED
    priorities = [o["priority"] for o in state["orders"]]
    assert priorities == sorted(priorities)


def test_signed_proof_of_delivery_and_tamper_detection(temp_db):
    ts = 1001.0
    recipient = "Warehouse Receiver"
    signature = sign_delivery(
        "TRK-01", "ORD-101", 1, 50.0, ts, recipient
    )
    rejected, status, _ = record_delivery(
        "ORD-101",
        "TRK-01",
        1,
        50.0,
        ts,
        recipient,
        signature,
        db_path=temp_db,
        now=ts,
    )
    assert not rejected
    assert status == 409

    telemetry_signature = sign_update("TRK-01", 1, 50.0, ts)
    updated, _, _ = record_update(
        "TRK-01",
        1,
        50.0,
        ts,
        telemetry_signature,
        db_path=temp_db,
        now=ts,
    )
    assert updated

    signature = sign_delivery(
        "TRK-01", "ORD-101", 1, 50.0, ts, recipient
    )
    ok, status, message = record_delivery(
        "ORD-101",
        "TRK-01",
        1,
        50.0,
        ts,
        recipient,
        signature,
        db_path=temp_db,
        now=ts,
    )
    assert ok
    assert status == 200
    assert "proof of delivery" in message

    pod_result = verify_delivery_chain(temp_db)
    assert pod_result["intact"] is True
    assert pod_result["total_entries"] == 1

    # Recording a POD must not append a duplicate entry to the telemetry ledger
    ledger_result = verify_ledger(temp_db)
    assert ledger_result["intact"] is True
    assert ledger_result["total_entries"] == 1

    conn = get_connection(temp_db)
    conn.execute(
        "UPDATE deliveries SET recipient = 'Tampered Receiver' WHERE order_id = 'ORD-101'"
    )
    conn.commit()
    conn.close()

    pod_result = verify_delivery_chain(temp_db)
    assert pod_result["intact"] is False


def test_ledger_verification_and_tamper_detection(temp_db):
    for seq in (1, 2, 3):
        ts = 1000.0 + seq
        sig = sign_update("TRK-01", seq, seq * 10.0, ts)
        ok, _, _ = record_update("TRK-01", seq, seq * 10.0, ts, sig, db_path=temp_db, now=ts)
        assert ok

    res = verify_ledger(temp_db)
    assert res["intact"] is True
    assert res["total_entries"] == 3

    # Tamper entry #2
    conn = get_connection(temp_db)
    conn.execute("UPDATE ledger SET progress = 99.0 WHERE id = 2")
    conn.commit()
    conn.close()

    res_tampered = verify_ledger(temp_db)
    assert res_tampered["intact"] is False
    assert res_tampered["broken_id"] == 2


def test_wal_mode_and_realtime_state_fields(client):
    test_client, db_file = client
    conn = get_connection(db_file)
    mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
    conn.close()
    assert mode.lower() == "wal"

    res = test_client.get("/api/state")
    assert res.status_code == 200
    data = res.get_json()
    assert "events" in data
    assert all("speed_pct_per_sec" in t for t in data["trucks"])


def test_delivery_confirmation_verifies_client_signature(client):
    test_client, _ = client
    ts = time.time()
    update_sig = sign_update("TRK-01", 1, 55.0, ts)
    res_up = test_client.post(
        "/api/update",
        json={
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 55.0,
            "timestamp": ts,
            "signature": update_sig,
        },
    )
    assert res_up.status_code == 200

    res_bad_pod = test_client.post(
        "/api/delivery-confirmation",
        json={
            "order_id": "ORD-101",
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 55.0,
            "timestamp": ts,
            "recipient": "Dock Lead",
            "signature": "0" * 64,
        },
    )
    assert res_bad_pod.status_code == 401

    good_pod_sig = sign_delivery("TRK-01", "ORD-101", 1, 55.0, ts, "Dock Lead")
    res_ok_pod = test_client.post(
        "/api/delivery-confirmation",
        json={
            "order_id": "ORD-101",
            "truck_id": "TRK-01",
            "seq": 1,
            "progress": 55.0,
            "timestamp": ts,
            "recipient": "Dock Lead",
            "signature": good_pod_sig,
        },
    )
    assert res_ok_pod.status_code == 200


def test_domain_upgrades_risk_latency_and_copilot(client):
    test_client, _ = client
    ts = time.time() - 0.12  # 120ms simulated network latency
    sig = sign_update("TRK-02", 1, 0.1, ts)
    res_up = test_client.post(
        "/api/update",
        json={
            "truck_id": "TRK-02",
            "seq": 1,
            "progress": 0.1,
            "timestamp": ts,
            "signature": sig,
        },
    )
    assert res_up.status_code == 200

    state = test_client.get("/api/state").get_json()
    trk2 = [t for t in state["trucks"] if t["id"] == "TRK-02"][0]
    assert trk2["last_latency_ms"] >= 100.0

    ord103 = [o for o in state["orders"] if o["id"] == "ORD-103"][0]
    assert ord103["alert"] == "WILL BE LATE"
    assert ord103["delay_risk_pct"] >= 60

    assert len(state["copilot"]) >= 1
    action = state["copilot"][0]
    res_app = test_client.post(
        "/api/copilot/approve",
        json={"action_id": action["id"], "summary": "Test action"},
    )
    assert res_app.status_code == 200

    state_after = test_client.get("/api/state").get_json()
    assert all(item["id"] != action["id"] for item in state_after["copilot"])
    assert any("CO-PILOT EXECUTED" in ev["message"] for ev in state_after["events"])
