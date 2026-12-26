"""PreSpot field server: receives near-misses from devices, serves the live dashboard.

Runs on a Raspberry Pi or any laptop, Python standard library only.

    python -m prespot.server                 # http://0.0.0.0:8000
    python -m prespot.server --port 8080

Endpoints
    GET  /                 the dashboard (outputs/dashboard.html; run run_demo.py first)
    POST /api/event        a device reports a near-miss (JSON, see below)
    GET  /api/live?since=N events with seq > N, plus totals (the dashboard polls this)
    GET  /api/health       {"ok": true}

Event JSON sent by the ESP32 robot car (extra fields are kept):
    {"device": "car-1", "type": "hard_brake", "ttc_s": 0.82, "dist_cm": 31,
     "speed_cms": 38, "min_dist_cm": 12, "segment": 123}
`segment` is optional: without it the event goes on the dashboard's test-track road.
Every event is also appended to outputs/live_events.csv.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DASHBOARD = os.path.join(ROOT, "outputs", "dashboard.html")
LOG = os.path.join(ROOT, "outputs", "live_events.csv")
ALLOWED_TYPES = {"hard_brake", "swerve", "pothole", "critical", "near_miss"}
MAX_EVENTS = 10_000


class Store:
    def __init__(self):
        self.lock = threading.Lock()
        self.events: list[dict] = []
        self.seq = 0

    def add(self, ev: dict) -> dict:
        with self.lock:
            self.seq += 1
            ev = dict(ev, seq=self.seq, received=time.time())
            self.events.append(ev)
            del self.events[:-MAX_EVENTS]
        self._log(ev)
        return ev

    def since(self, n: int) -> dict:
        with self.lock:
            new = [e for e in self.events if e["seq"] > n]
            devices = sorted({e.get("device", "?") for e in self.events})
            return dict(events=new, total=self.seq, devices=devices)

    @staticmethod
    def _log(ev: dict):
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        new = not os.path.exists(LOG)
        keys = ["seq", "received", "device", "type", "ttc_s", "dist_cm", "speed_cms", "min_dist_cm", "segment"]
        with open(LOG, "a", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            if new:
                w.writeheader()
            w.writerow(ev)


def validate(raw: dict) -> dict:
    if not isinstance(raw, dict):
        raise ValueError("body must be a JSON object")
    typ = str(raw.get("type", "near_miss"))
    if typ not in ALLOWED_TYPES:
        raise ValueError(f"type must be one of {sorted(ALLOWED_TYPES)}")
    ev = {"device": str(raw.get("device", "device"))[:40], "type": typ}
    for k in ("ttc_s", "dist_cm", "speed_cms", "min_dist_cm"):
        if raw.get(k) is not None:
            ev[k] = float(raw[k])
    if raw.get("segment") is not None:
        ev["segment"] = int(raw["segment"])
    return ev


def make_handler(store: Store):
    class H(BaseHTTPRequestHandler):
        def _send(self, code, body, ctype="application/json"):
            data = body if isinstance(body, bytes) else json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(data)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.end_headers()

        def do_GET(self):
            u = urlparse(self.path)
            if u.path in ("/", "/index.html", "/dashboard.html"):
                if not os.path.exists(DASHBOARD):
                    return self._send(404, b"Run `python run_demo.py` first to build outputs/dashboard.html", "text/plain")
                with open(DASHBOARD, "rb") as f:
                    return self._send(200, f.read(), "text/html; charset=utf-8")
            if u.path == "/api/live":
                try:
                    n = int(parse_qs(u.query).get("since", ["0"])[0])
                except ValueError:
                    n = 0
                return self._send(200, store.since(n))
            if u.path == "/api/health":
                return self._send(200, {"ok": True, "events": store.seq})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if urlparse(self.path).path != "/api/event":
                return self._send(404, {"error": "not found"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if length > 10_000:
                    raise ValueError("body too large")
                ev = store.add(validate(json.loads(self.rfile.read(length) or b"{}")))
            except (ValueError, TypeError, json.JSONDecodeError) as e:
                return self._send(400, {"error": str(e)})
            print(f"near-miss #{ev['seq']} from {ev['device']}: {ev['type']} "
                  f"ttc={ev.get('ttc_s', '-')} dist={ev.get('dist_cm', '-')}", flush=True)
            self._send(201, {"ok": True, "seq": ev["seq"]})

        def log_message(self, fmt, *args):   # keep the console for events only
            pass
    return H


def serve(host="0.0.0.0", port=8000):
    store = Store()
    srv = ThreadingHTTPServer((host, port), make_handler(store))
    return srv, store


def main(argv=None):
    p = argparse.ArgumentParser(description="PreSpot field server")
    p.add_argument("--host", default="0.0.0.0")
    p.add_argument("--port", type=int, default=8000)
    a = p.parse_args(argv)
    srv, _ = serve(a.host, a.port)
    print(f"PreSpot server on http://{a.host}:{a.port}  (dashboard at /, devices POST to /api/event)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
