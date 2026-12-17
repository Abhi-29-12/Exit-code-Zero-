"""30-second Bengaluru truck simulator for PaperTrail.

Demonstrates all 5 alerts within 30 seconds:
- ON TIME & DELIVERED (TRK-01)
- WILL BE LATE & STALLED (TRK-02)
- SILENT (TRK-03)
"""

import argparse
import time
import requests

from db import sign_update


def send_payload(base_url: str, payload: dict) -> tuple[int, str]:
    """POST a signed truck telemetry payload to the server."""
    resp = requests.post(f"{base_url}/api/update", json=payload, timeout=5)
    return resp.status_code, resp.text


def build_signed_payload(truck_id: str, seq: int, progress: float) -> dict:
    """Sign a truck update with its per-truck HMAC-SHA256 key."""
    ts = time.time()
    sig = sign_update(truck_id, seq, progress, ts)
    return {
        "truck_id": truck_id,
        "seq": seq,
        "progress": progress,
        "timestamp": ts,
        "signature": sig,
    }


def send_signed_update(base_url: str, truck_id: str, seq: int, progress: float) -> tuple[int, str]:
    """Sign a truck update with its per-truck HMAC-SHA256 key and POST it."""
    return send_payload(base_url, build_signed_payload(truck_id, seq, progress))


def run_simulation(base_url: str, duration_sec: int = 30) -> None:
    """Reset server state and send 1-second signed updates for 30 seconds."""
    requests.post(f"{base_url}/api/reset", timeout=5).raise_for_status()
    print(f"Simulation started against {base_url} ({duration_sec}s)")

    progress = {"TRK-01": 0.0, "TRK-02": 0.0, "TRK-03": 0.0}
    seq = {"TRK-01": 0, "TRK-02": 0, "TRK-03": 0}
    trk3_buffer: list[dict] = []

    for sec in range(1, duration_sec + 1):
        tick_start = time.time()

        # TRK-01: steady 5%/sec -> ON TIME then DELIVERED (50% at t=10s, 100% at t=20s)
        progress["TRK-01"] = min(100.0, progress["TRK-01"] + 5.0)
        seq["TRK-01"] += 1
        send_signed_update(base_url, "TRK-01", seq["TRK-01"], progress["TRK-01"])

        # TRK-02: slow start (WILL BE LATE), then stalls t=7..14s (STALLED after 6s), then resumes
        if sec <= 6:
            progress["TRK-02"] = min(100.0, progress["TRK-02"] + 2.0)
        elif sec <= 14:
            pass  # Still sends heartbeat with same progress -> triggers STALLED
        else:
            progress["TRK-02"] = min(100.0, progress["TRK-02"] + 4.0)
        seq["TRK-02"] += 1
        send_signed_update(base_url, "TRK-02", seq["TRK-02"], progress["TRK-02"])

        # TRK-03: moves t=1..6s, goes offline t=7..16s (buffers signed packets), flushes on reconnect
        if sec <= 6:
            progress["TRK-03"] = min(100.0, progress["TRK-03"] + 4.5)
            seq["TRK-03"] += 1
            send_signed_update(base_url, "TRK-03", seq["TRK-03"], progress["TRK-03"])
            trk3_note = f"{progress['TRK-03']:.1f}%"
        elif sec <= 16:
            progress["TRK-03"] = min(100.0, progress["TRK-03"] + 2.0)
            seq["TRK-03"] += 1
            trk3_buffer.append(build_signed_payload("TRK-03", seq["TRK-03"], progress["TRK-03"]))
            trk3_note = f"SILENT [BUFFERED {len(trk3_buffer)} pkts]"
        else:
            if trk3_buffer:
                flushed = 0
                for pkt in trk3_buffer:
                    code, _ = send_payload(base_url, pkt)
                    if code == 200:
                        flushed += 1
                trk3_buffer.clear()
                print(f"  [FLUSH] TRK-03 reconnected and flushed {flushed} buffered signed packets")
            progress["TRK-03"] = min(100.0, progress["TRK-03"] + 4.5)
            seq["TRK-03"] += 1
            send_signed_update(base_url, "TRK-03", seq["TRK-03"], progress["TRK-03"])
            trk3_note = f"{progress['TRK-03']:.1f}%"

        print(
            f"[t={sec:02d}s] TRK-01={progress['TRK-01']:.1f}% | "
            f"TRK-02={progress['TRK-02']:.1f}% | TRK-03={trk3_note}"
        )

        elapsed = time.time() - tick_start
        if elapsed < 1.0:
            time.sleep(1.0 - elapsed)

    print("Simulation complete.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Run PaperTrail 30-second truck simulator.")
    parser.add_argument("--url", default="http://127.0.0.1:5000", help="PaperTrail server URL")
    parser.add_argument("--duration", type=int, default=30, help="Duration in seconds")
    args = parser.parse_args()
    run_simulation(args.url.rstrip("/"), duration_sec=args.duration)
