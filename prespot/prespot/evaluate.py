"""Experiments: PreSpot vs today's crash-history methods, scored against the truth.

E0 detector    precision / recall of the raw-signal detector on held-out trips.
E1 head-to-head  which segments get flagged, and what share of the NEXT two
               years' serious crashes happen on them.
E2 sensitivity where PreSpot stops working: weak near-miss/crash coupling,
               small fleets.
E3 new hazards how long each method takes to flag a road that just became
               dangerous (e.g. a new diversion or a bus stop moved onto the road).

Every experiment repeats over many random cities and seeds, and reports the mean
with a 95% interval.
"""
from __future__ import annotations

import numpy as np

from .detect import detect_events, match_labels
from .imu_sim import simulate_trip
from .network import build_city
from .scoring import morth_black_spots, prespot_score, top_k
from .simulate import (SERIOUS_PER_YEAR, DetectorModel, coupling_factor,
                       simulate_crashes, simulate_fleet)

TOP_SHARE = 0.05


def ci(xs) -> dict:
    xs = np.asarray(xs, float)
    lo, hi = np.percentile(xs, [2.5, 97.5]) if len(xs) > 1 else (xs[0], xs[0])
    return dict(mean=float(xs.mean()), lo=float(lo), hi=float(hi))


# ----------------------------------------------------------------------------- E0
def evaluate_detector(n_trips: int = 60, seed: int = 2024) -> dict:
    net = build_city(seed=7)
    rng = np.random.default_rng(seed)
    tot = {k: dict(tp=0, fp=0, fn=0) for k in ("hard_brake", "swerve", "pothole")}
    km = 0.0
    hours = 0.0
    handling = 0
    mm_ok = mm_n = 0
    for _ in range(n_trips):
        tr = simulate_trip(net, rng)
        km += tr.truth["v"].sum() / 25.0 / 1000.0
        hours += tr.t[-1] / 3600.0
        handling += sum(l["type"] == "handling" for l in tr.labels)
        res = detect_events(tr.t, tr.acc, tr.gyr, tr.t_gps, tr.xy_gps, tr.spd_gps)
        m = match_labels(res["events"], tr.labels)
        for typ in tot:
            for k in ("tp", "fp", "fn"):
                tot[typ][k] += m[typ][k]
        # map-matching: does the detected event land on the labelled segment?
        for lab in tr.labels:
            if lab["type"] not in ("hard_brake", "swerve"):
                continue
            hits = [e for e in res["events"] if e["type"] == lab["type"] and abs(e["t"] - lab["t"]) <= 2.0]
            if hits:
                seg, _ = net.nearest_segment(np.array([[hits[0]["x"], hits[0]["y"]]]))
                mm_n += 1
                # the labelled segment, or the one it joins at a node (event right at a junction)
                lab_seg = lab["seg"]
                shared = {int(net.u[lab_seg]), int(net.v[lab_seg])} & {int(net.u[seg[0]]), int(net.v[seg[0]])}
                d_node = min(np.linalg.norm(net.nodes[list(shared)] - [hits[0]["x"], hits[0]["y"]], axis=1)) if shared else 1e9
                mm_ok += int(seg[0] == lab_seg or d_node < 25)
    out = dict(trips=n_trips, km=round(km, 1), hours=round(hours, 1), handling_events=handling)
    for typ, d in tot.items():
        p = d["tp"] / max(1, d["tp"] + d["fp"])
        r = d["tp"] / max(1, d["tp"] + d["fn"])
        out[typ] = dict(**d, precision=round(p, 3), recall=round(r, 3))
    fp_nm = tot["hard_brake"]["fp"] + tot["swerve"]["fp"]
    out["false_near_misses_per_km"] = round(fp_nm / km, 4)
    out["map_match_accuracy"] = round(mm_ok / max(1, mm_n), 3)
    return out


def detector_model_from(report: dict) -> DetectorModel:
    return DetectorModel(recall_brake=report["hard_brake"]["recall"],
                         recall_swerve=report["swerve"]["recall"],
                         # never assume a perfect detector: floor at 1 false alarm per 100 km
                         false_per_km=max(report["false_near_misses_per_km"], 0.01))


# ----------------------------------------------------------------------------- E1/E2
def one_run(seed: int, n_riders=250, days_list=(7, 14, 30, 60, 90), sigma=0.5,
            detector: DetectorModel | None = None, serious_per_year=SERIOUS_PER_YEAR) -> dict:
    rng = np.random.default_rng(seed)
    net = build_city(seed=1000 + seed)
    k = int(round(TOP_SHARE * net.n))
    mu = net.expected_serious_crashes(serious_per_year)
    true_top = set(top_k(mu, k).tolist())
    serious_hist, all_hist = simulate_crashes(net, 3, rng, serious_per_year)
    serious_future, _ = simulate_crashes(net, 2, rng, serious_per_year)
    total_future = max(1, serious_future.sum())
    coup = coupling_factor(net.n, sigma, rng)
    fleet = simulate_fleet(net, n_riders, max(days_list), rng, coup, detector)

    def score_set(sel):
        sel = np.asarray(sel, int)
        return dict(capture=float(serious_future[sel].sum() / total_future),
                    recall=float(len(true_top & set(sel.tolist())) / k), size=int(len(sel)))

    out = dict(k=k, n=net.n)
    out["oracle"] = score_set(top_k(mu, k, rng))
    out["random"] = score_set(rng.choice(net.n, k, replace=False))
    out["volume"] = score_set(top_k(net.volume.astype(float), k, rng))
    out["crash_history"] = score_set(top_k(all_hist.astype(float), k, rng))
    ms = morth_black_spots(serious_hist)
    out["morth_rule"] = score_set(ms)
    for d in days_list:
        y = fleet.events[:d].sum(0)
        n = fleet.passes[:d].sum(0)
        s, _, _ = prespot_score(y, n, net.volume, net.cls)
        out[f"prespot_{d}d"] = score_set(top_k(s, k, rng))
        # PreSpot and crash history together (mean of percentile ranks)
        pr = np.argsort(np.argsort(s)) / net.n
        hr = np.argsort(np.argsort(all_hist + rng.random(net.n) * 1e-3)) / net.n
        out[f"combined_{d}d"] = score_set(top_k(pr + hr, k, rng))
        # same budget as the MoRTH list, for a like-for-like comparison
        if len(ms):
            out[f"prespot_{d}d_at_morth_size"] = score_set(top_k(s, len(ms), rng))
    return out


def aggregate(runs: list[dict]) -> dict:
    keys = [k for k in runs[0] if isinstance(runs[0][k], dict)]
    agg = {}
    for key in keys:
        vals = [r[key] for r in runs if key in r]
        agg[key] = {m: ci([v[m] for v in vals]) for m in ("capture", "recall", "size")}
    agg["k"] = runs[0]["k"]; agg["n"] = runs[0]["n"]; agg["runs"] = len(runs)
    return agg


def head_to_head(n_seeds=40, detector=None, **kw) -> dict:
    return aggregate([one_run(s, detector=detector, **kw) for s in range(n_seeds)])


def sensitivity(n_seeds=25, detector=None) -> dict:
    coupling = {}
    for sigma in (0.0, 0.25, 0.5, 0.75, 1.0, 1.5, 2.0):
        a = aggregate([one_run(s, days_list=(30, 90), sigma=sigma, detector=detector) for s in range(n_seeds)])
        coupling[str(sigma)] = {m: a[m]["capture"] for m in ("crash_history", "prespot_30d", "prespot_90d", "oracle")}
    fleet = {}
    for riders in (10, 25, 50, 100, 250, 500):
        a = aggregate([one_run(s, n_riders=riders, days_list=(30, 90), detector=detector) for s in range(n_seeds)])
        fleet[str(riders)] = {m: a[m]["capture"] for m in ("crash_history", "prespot_30d", "prespot_90d", "oracle")}
    density = {}
    for spy in (15, 30, 60, 150, 300):
        a = aggregate([one_run(s, days_list=(30, 90), serious_per_year=spy, detector=detector) for s in range(n_seeds)])
        density[str(spy)] = {m: a[m]["capture"] for m in ("crash_history", "prespot_30d", "prespot_90d", "oracle")}
    return dict(coupling=coupling, fleet=fleet, density=density)


# ----------------------------------------------------------------------------- E3
def _change_z(y_recent, n_recent, y_base, n_base):
    """One-sided test that the recent rate exceeds the baseline rate.

    Conditional on the total count, recent events are Binomial(N, p0) with
    p0 = recent exposure share if nothing changed. Normal approximation with
    continuity correction; returns a z score per segment.
    """
    N = y_recent + y_base
    p0 = n_recent / np.maximum(n_recent + n_base, 1e-9)
    sd = np.sqrt(np.maximum(N * p0 * (1 - p0), 1e-9))
    return (y_recent - N * p0 - 0.5) / sd


def cusum_alarms(pre, post_events, post_passes, groups, k=2.0, h=5.0, persist=1, half_life=180.0):
    """Poisson CUSUM change alarm per segment. Returns first alarm day (0 = never).

    Baseline rate: the segment's own rate over the calibration period (with a
    weak road-class prior), then updated
    with an exponentially weighted memory (half-life `half_life` days) so slow
    drift is absorbed but a sudden jump is not. Each day:

        S = max(0, S + y * ln(k) - (k - 1) * rate0 * passes)

    which is the log-likelihood ratio for "rate is now k x baseline". Alarm when
    S has stayed above h for `persist` days in a row (a real, lasting change
    keeps S climbing; a noisy burst falls back). Larger h or persist means
    fewer false alarms and slower detection.
    """
    y0 = pre.events.sum(0).astype(float); n0 = pre.passes.sum(0).astype(float)
    # weak prior (worth 2 events at the road-class mean rate), then the segment's own counts
    Y = np.empty(len(y0)); N = np.empty(len(y0))
    for g in np.unique(groups):
        i = groups == g
        m = (y0[i].sum() + 0.5) / (n0[i].sum() + 1.0)
        Y[i] = y0[i] + 2.0; N[i] = n0[i] + 2.0 / m
    gamma = 0.5 ** (1.0 / half_life)
    S = np.zeros(len(Y)); first = np.zeros(len(Y), int); run = np.zeros(len(Y), int)
    lk = np.log(k)
    for day in range(post_events.shape[0]):
        y, n = post_events[day], post_passes[day]
        rate0 = Y / N
        S = np.maximum(0.0, S + y * lk - (k - 1) * rate0 * n)
        run = np.where(S > h, run + 1, 0)
        newly = (run >= persist) & (first == 0)
        first[newly] = day + 1
        Y = Y * gamma + y; N = N * gamma + n
    return first


def new_hazard(n_seeds=30, n_new=6, mult=2.5, n_riders=250, cusum_k=2.0, cusum_h=5.0, cusum_persist=3,
               z_alarm=3.5, min_events=5, sigma=0.5, detector=None, max_months=72,
               serious_per_year=SERIOUS_PER_YEAR) -> dict:
    """How fast does each method notice that a road has just become more dangerous?

    At day 0, `n_new` busy roads get `mult` x their risk (a new diversion, a bus
    stop moved onto the carriageway, a broken median). PreSpot runs a Poisson
    CUSUM on every segment (see `cusum_alarms`). False alarms are counted on
    every road that did NOT change.

    Crash-based comparison, month by month:
    * MoRTH rule: the road reaches >= 5 serious crashes in a rolling 3 years.
    * Crash change test: the same z test on monthly crash counts (last 6 months
      vs the 36 before).
    """
    prespot_days, morth_months, crash_test_months = [], [], []
    false_segs = 0
    unchanged_total = 0
    by_class = {}
    for seed in range(n_seeds):
        rng = np.random.default_rng(50_000 + seed)
        net = build_city(seed=2000 + seed)
        mu0 = net.expected_serious_crashes(serious_per_year)
        cand = np.where(net.cls != "local")[0]
        new = rng.choice(cand, n_new, replace=False)
        risk_new = net.risk.copy(); risk_new[new] *= mult
        mu_new = mu0 * risk_new / net.risk
        coup = coupling_factor(net.n, sigma, rng)
        # one fleet simulation, with risk switching at day `baseline`
        pre = simulate_fleet(net, n_riders, 90, rng, coup, detector)
        post = simulate_fleet(net, n_riders, 180, rng, coup, detector, risk=risk_new)
        post_ev = post.events
        ev = np.concatenate([pre.events, post_ev]); ps = np.concatenate([pre.passes, post.passes])
        changed = np.zeros(net.n, bool); changed[new] = True
        first = cusum_alarms(pre, post_ev, post.passes, net.cls, k=cusum_k, h=cusum_h, persist=cusum_persist)
        false_segs += int(((first > 0) & ~changed).sum())
        unchanged_total += int((~changed).sum())
        prespot_days += [int(first[s]) if first[s] else 181 for s in new]
        for s_ in new:
            by_class.setdefault(str(net.cls[s_]), []).append(int(first[s_]) if first[s_] else 181)

        hist = rng.poisson(np.broadcast_to(mu0 / 12 / 0.45, (36, net.n)))
        fut = rng.poisson(np.broadcast_to(mu_new / 12 / 0.45, (max_months, net.n)))
        allm = np.concatenate([hist, fut])                        # all-severity crashes
        ser = rng.binomial(allm, 0.45)                            # of which serious
        for seg in new:
            seg = int(seg)
            m_flag = c_flag = None
            for m in range(1, max_months + 1):
                hi = 36 + m
                if m_flag is None and ser[hi - 36:hi, seg].sum() >= 5:
                    m_flag = m
                if c_flag is None and m >= 3:
                    w = min(6, m)
                    yr, yb = allm[hi - w:hi, seg].sum(), allm[hi - w - 36:hi - w, seg].sum()
                    if _change_z(np.array(yr), np.array(w), np.array(yb), np.array(36)) > z_alarm and yr >= min_events:
                        c_flag = m
                if m_flag and c_flag:
                    break
            morth_months.append(m_flag or max_months + 1)
            crash_test_months.append(c_flag or max_months + 1)

    def summ(xs, cap):
        xs = np.asarray(xs)
        return dict(median=float(np.median(xs)), p25=float(np.percentile(xs, 25)),
                    p75=float(np.percentile(xs, 75)), never_share=float((xs >= cap).mean()))
    return dict(prespot_days=summ(prespot_days, 181),
                morth_months=summ(morth_months, max_months + 1),
                crash_test_months=summ(crash_test_months, max_months + 1),
                prespot_by_class={c: summ(v, 181) for c, v in by_class.items()},
                cusum=dict(k=cusum_k, h=cusum_h, persist=cusum_persist),
                prespot_false_alarm_share_6m=round(false_segs / max(unchanged_total, 1), 4),
                n_roads=len(prespot_days), risk_multiplier=mult,
                horizon_days=180, horizon_months=max_months)
