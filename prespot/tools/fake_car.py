"""Pretend to be the ESP32 robot car: post a few near-misses to the PreSpot server.

    python tools/fake_car.py                       # to http://localhost:8000
    python tools/fake_car.py --url http://192.168.1.20:8000 --n 5

Use it to test the server and the live dashboard before the hardware is built.
"""
import argparse
import json
import random
import time
import urllib.request


def post(url, ev):
    req = urllib.request.Request(url.rstrip("/") + "/api/event", data=json.dumps(ev).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=5) as r:
        return json.loads(r.read())


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--url", default="http://localhost:8000")
    p.add_argument("--n", type=int, default=3)
    p.add_argument("--gap", type=float, default=2.0)
    a = p.parse_args()
    for i in range(a.n):
        ttc = round(random.uniform(0.4, 1.4), 2)
        dist = random.randint(18, 45)
        ev = dict(device="fake-car", type="hard_brake", ttc_s=ttc, dist_cm=dist,
                  speed_cms=round(dist / ttc), min_dist_cm=max(5, dist - random.randint(8, 20)))
        print(post(a.url, ev), ev)
        time.sleep(a.gap)


if __name__ == "__main__":
    main()
