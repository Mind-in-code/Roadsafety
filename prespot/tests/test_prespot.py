"""Tests for PreSpot. Run from the repository root:

    python -m unittest discover -s tests -v
"""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from prespot import evaluate as E                      # noqa: E402
from prespot.detect import detect_events, match_labels  # noqa: E402
from prespot.imu_sim import simulate_trip              # noqa: E402
from prespot.network import build_city                 # noqa: E402
from prespot.scoring import eb_rates, morth_black_spots, top_k  # noqa: E402
from prespot.simulate import DetectorModel, coupling_factor, simulate_fleet  # noqa: E402


class TestNetwork(unittest.TestCase):
    def test_segments_fit_black_spot_length(self):
        net = build_city(seed=7)
        self.assertGreater(net.n, 400)
        self.assertGreater((net.length <= 500).mean(), 0.9)   # most within MoRTH's 500 m stretch
        self.assertLess(net.length.max(), 700)
        self.assertAlmostEqual(net.expected_serious_crashes(60).sum(), 60, places=6)

    def test_nearest_segment(self):
        net = build_city(seed=7)
        mids = net.midpoint[:50]
        idx, dist = net.nearest_segment(mids)
        self.assertTrue(np.all(idx == np.arange(50)))
        self.assertTrue(np.all(dist < 1e-6))


class TestDetector(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        net = build_city(seed=7)
        rng = np.random.default_rng(99)
        cls.trips = [simulate_trip(net, rng) for _ in range(8)]
        cls.results = [detect_events(t.t, t.acc, t.gyr, t.t_gps, t.xy_gps, t.spd_gps) for t in cls.trips]

    def test_precision_and_recall(self):
        tot = {k: dict(tp=0, fp=0, fn=0) for k in ("hard_brake", "swerve")}
        for tr, res in zip(self.trips, self.results):
            m = match_labels(res["events"], tr.labels)
            for k in tot:
                for kk in tot[k]:
                    tot[k][kk] += m[k][kk]
        for k, d in tot.items():
            self.assertGreater(d["tp"] / (d["tp"] + d["fn"]), 0.75, k)
            self.assertGreater(d["tp"] / max(1, d["tp"] + d["fp"]), 0.9, k)

    def test_turns_are_not_masked_as_handling(self):
        masked = total = 0
        for tr, res in zip(self.trips, self.results):
            near_h = np.zeros(len(tr.t), bool)
            for lab in tr.labels:
                if lab["type"] == "handling":
                    near_h |= np.abs(tr.t - lab["t"]) < 4
            turn = (np.abs(tr.truth["yaw"]) > 0.25) & ~near_h
            masked += (~res["signals"]["stable"] & turn).sum(); total += turn.sum()
        self.assertLess(masked / total, 0.1)

    def test_no_events_when_parked(self):
        n = 25 * 60
        t = np.arange(n) / 25.0
        acc = np.tile([0.3, 9.7, 1.2], (n, 1)) + np.random.default_rng(0).normal(0, 0.3, (n, 3))
        gyr = np.random.default_rng(1).normal(0, 0.02, (n, 3))
        tg = np.arange(60.0)
        res = detect_events(t, acc, gyr, tg, np.zeros((60, 2)), np.zeros(60))
        self.assertEqual([e for e in res["events"] if e["type"] != "pothole"], [])

    def test_cli_on_sample_csv(self):
        from prespot.detect import main
        import run_demo
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "trip.csv")
            counts = run_demo.write_sample_csv(p)
            out = os.path.join(d, "events.csv")
            self.assertEqual(main([p, "--out", out]), 0)
            with open(out) as f:
                lines = f.read().strip().splitlines()
            self.assertGreaterEqual(len(lines) - 1, counts.get("hard_brake", 0))


class TestScoring(unittest.TestCase):
    def test_empirical_bayes_shrinks_quiet_roads(self):
        y = np.array([0, 3, 30, 300, 0, 2])
        n = np.array([1, 1000, 10000, 100000, 0, 500])
        g = np.array(["a"] * 6)
        _, _, mean = eb_rates(y, n, g)
        pooled = y.sum() / n.sum()
        self.assertAlmostEqual(mean[4], pooled, delta=pooled * 0.5)   # no data -> near the pooled rate
        self.assertAlmostEqual(mean[3], 0.003, delta=0.0003)          # lots of data -> its own rate

    def test_morth_rule(self):
        self.assertEqual(morth_black_spots(np.array([0, 5, 4, 7])).tolist(), [1, 3])

    def test_top_k(self):
        self.assertEqual(sorted(top_k(np.array([1., 9, 3, 7]), 2).tolist()), [1, 3])


class TestExperiments(unittest.TestCase):
    def test_reproducible(self):
        a, b = E.one_run(3, days_list=(7,)), E.one_run(3, days_list=(7,))
        self.assertEqual(a, b)

    def test_prespot_beats_random_and_morth(self):
        agg = E.head_to_head(n_seeds=6, days_list=(30,))
        self.assertGreater(agg["prespot_30d"]["recall"]["mean"], 3 * agg["random"]["recall"]["mean"])
        self.assertGreater(agg["prespot_30d"]["recall"]["mean"], agg["morth_rule"]["recall"]["mean"])

    def test_cusum_catches_a_jump_and_stays_quiet_otherwise(self):
        net = build_city(seed=5)
        rng = np.random.default_rng(0)
        coup = coupling_factor(net.n, 0.5, rng)
        pre = simulate_fleet(net, 250, 90, rng, coup, DetectorModel())
        risk = net.risk.copy()
        busy = int(np.argmax(net.volume))
        risk[busy] *= 3
        post = simulate_fleet(net, 250, 120, rng, coup, DetectorModel(), risk=risk)
        first = E.cusum_alarms(pre, post.events, post.passes, net.cls, h=5.0, persist=3)
        self.assertTrue(0 < first[busy] <= 30)
        self.assertLess((first > 0).mean(), 0.06)


class TestServer(unittest.TestCase):
    def test_post_and_poll(self):
        from prespot import server
        with tempfile.TemporaryDirectory() as d:
            server.LOG = os.path.join(d, "live.csv")
            srv, store = server.serve("127.0.0.1", 0)
            port = srv.server_address[1]
            th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
            try:
                body = json.dumps({"device": "car-1", "type": "hard_brake", "ttc_s": 0.8, "dist_cm": 30}).encode()
                req = urllib.request.Request(f"http://127.0.0.1:{port}/api/event", data=body,
                                             headers={"Content-Type": "application/json"}, method="POST")
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 201)
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/live?since=0") as r:
                    j = json.loads(r.read())
                self.assertEqual(j["total"], 1)
                self.assertEqual(j["events"][0]["device"], "car-1")
                bad = urllib.request.Request(f"http://127.0.0.1:{port}/api/event", data=b'{"type":"explode"}', method="POST")
                with self.assertRaises(urllib.error.HTTPError) as cm:
                    urllib.request.urlopen(bad)
                self.assertEqual(cm.exception.code, 400)
                cm.exception.close()
                self.assertTrue(os.path.exists(server.LOG))
            finally:
                srv.shutdown(); srv.server_close()


if __name__ == "__main__":
    unittest.main()
