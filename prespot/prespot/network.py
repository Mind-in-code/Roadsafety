"""Synthetic city road network with a hidden ("latent") crash risk per segment.

The network is a jittered street grid: about 485 segments, median length about
385 m (about 93% are within MoRTH's 500 m black-spot stretch; the rest run to
about 650 m). Each segment has:

* a road class (arterial / collector / local) that sets its traffic volume;
* hazard features of the kind a road safety audit finds (unsignalised junction,
  school or market frontage, bus stop on the carriageway, ...);
* a latent risk per vehicle pass, built from the class, the hazards and random
  unexplained variation.

The latent risk is never shown to PreSpot. It drives both the simulated crashes
and the simulated near-misses, so that methods can be scored against the truth.
All coordinates are in metres in a local plane.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

ROAD_CLASSES = {
    #             vehicles/day       base risk  cruise speed (m/s)
    "arterial": dict(volume=(18000, 35000), base_risk=1.00, cruise=11.0),
    "collector": dict(volume=(6000, 15000), base_risk=0.85, cruise=8.5),
    "local": dict(volume=(800, 4000), base_risk=0.70, cruise=6.0),
}

# hazard: (risk multiplier, prevalence on arterial, collector, local, share of
# near-misses on such a segment that are swerves rather than hard brakes)
HAZARDS = {
    "unsignalised_junction": (1.9, (0.15, 0.12, 0.05), 0.30),
    "school_or_market": (1.6, (0.06, 0.12, 0.06), 0.55),
    "bus_stop_on_carriageway": (1.4, (0.18, 0.08, 0.00), 0.50),
    "no_median": (1.3, (0.35, 0.20, 0.00), 0.40),
    "poor_lighting": (1.35, (0.10, 0.15, 0.20), 0.35),
    "sharp_curve_or_ramp": (1.8, (0.05, 0.03, 0.01), 0.45),
}
BASE_SWERVE_SHARE = 0.30


@dataclass
class Network:
    nodes: np.ndarray            # (n_nodes, 2) metres
    u: np.ndarray                # (n_seg,) start node index
    v: np.ndarray                # (n_seg,) end node index
    cls: np.ndarray              # (n_seg,) road class names
    volume: np.ndarray           # (n_seg,) vehicles per day
    risk: np.ndarray             # (n_seg,) latent risk per pass (relative)
    hazards: list = field(default_factory=list)   # list of lists of hazard names
    swerve_share: np.ndarray | None = None

    @property
    def n(self) -> int:
        return len(self.u)

    @property
    def p0(self) -> np.ndarray:
        return self.nodes[self.u]

    @property
    def p1(self) -> np.ndarray:
        return self.nodes[self.v]

    @property
    def length(self) -> np.ndarray:
        return np.linalg.norm(self.p1 - self.p0, axis=1)

    @property
    def midpoint(self) -> np.ndarray:
        return (self.p0 + self.p1) / 2

    def adjacency(self) -> dict[int, list[tuple[int, int]]]:
        adj: dict[int, list[tuple[int, int]]] = {i: [] for i in range(len(self.nodes))}
        for s, (a, b) in enumerate(zip(self.u, self.v)):
            adj[int(a)].append((s, int(b)))
            adj[int(b)].append((s, int(a)))
        return adj

    def nearest_segment(self, pts: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
        """Map-match points (k, 2) to the nearest segment. Returns (ids, distances)."""
        pts = np.atleast_2d(pts)
        a = self.p0[None, :, :]
        d = (self.p1 - self.p0)[None, :, :]
        p = pts[:, None, :]
        t = np.clip(((p - a) * d).sum(-1) / (d * d).sum(-1), 0.0, 1.0)
        proj = a + t[..., None] * d
        dist = np.linalg.norm(p - proj, axis=-1)
        idx = dist.argmin(axis=1)
        return idx, dist[np.arange(len(pts)), idx]

    def expected_serious_crashes(self, per_year_total: float) -> np.ndarray:
        """Expected fatal + grievous crashes per year on each segment.

        Crash frequency scales with risk per pass times traffic volume. The scale
        is set so the whole network sees `per_year_total` serious crashes a year.
        """
        raw = self.risk * self.volume
        return raw / raw.sum() * per_year_total


def build_city(seed: int = 7, nx: int = 20, ny: int = 14, spacing: float = 380.0,
               jitter: float = 55.0, drop_local: float = 0.10) -> Network:
    rng = np.random.default_rng(seed)
    xs, ys = np.meshgrid(np.arange(nx) * spacing, np.arange(ny) * spacing)
    nodes = np.stack([xs.ravel(), ys.ravel()], axis=1).astype(float)
    nodes += rng.normal(0, jitter, nodes.shape)

    art_cols, art_rows = {2, 9, 16}, {3, 10}
    col_cols, col_rows = {5, 13}, {0, 6, 13}

    def node(i, j):
        return j * nx + i

    u, v, cls = [], [], []
    for j in range(ny):
        for i in range(nx - 1):           # horizontal edges along row j
            c = "arterial" if j in art_rows else "collector" if j in col_rows else "local"
            u.append(node(i, j)); v.append(node(i + 1, j)); cls.append(c)
    for i in range(nx):
        for j in range(ny - 1):           # vertical edges along column i
            c = "arterial" if i in art_cols else "collector" if i in col_cols else "local"
            u.append(node(i, j)); v.append(node(i, j + 1)); cls.append(c)
    u, v, cls = np.array(u), np.array(v), np.array(cls)

    keep = ~((cls == "local") & (rng.random(len(cls)) < drop_local))
    u, v, cls = u[keep], v[keep], cls[keep]

    n = len(u)
    volume = np.empty(n)
    risk = np.empty(n)
    swerve = np.full(n, BASE_SWERVE_SHARE)
    hazards: list[list[str]] = []
    cls_index = {"arterial": 0, "collector": 1, "local": 2}
    for s in range(n):
        spec = ROAD_CLASSES[cls[s]]
        volume[s] = rng.uniform(*spec["volume"])
        r = spec["base_risk"]
        hz = []
        for name, (mult, prev, sw) in HAZARDS.items():
            if rng.random() < prev[cls_index[cls[s]]]:
                hz.append(name)
                r *= mult
                swerve[s] = max(swerve[s], sw)
        r *= rng.lognormal(0.0, 0.30)    # risk the audit features do not explain
        risk[s] = r
        hazards.append(hz)
    return Network(nodes=nodes, u=u, v=v, cls=cls, volume=volume, risk=risk,
                   hazards=hazards, swerve_share=swerve)
