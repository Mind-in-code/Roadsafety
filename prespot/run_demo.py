"""PreSpot end-to-end demo: detector test, city experiments, figures, dashboard.

    python run_demo.py            # full run (about a minute)
    python run_demo.py --quick    # fewer repetitions, for a fast check

Writes everything to outputs/:
    results.json, results.md       all numbers quoted in the README
    figures/*.png                  charts for the README and pitch deck
    dashboard.html                 open in any browser, works offline
    sample_trip.csv                a simulated ride in the detector's CSV format
"""
from __future__ import annotations

import argparse
import base64
import csv
import json
import os
import time

import numpy as np

from prespot import evaluate as E
from prespot.detect import detect_events
from prespot.imu_sim import simulate_trip
from prespot.network import build_city
from prespot.scoring import morth_black_spots, prespot_score, top_k, top_k_confidence
from prespot.simulate import (SERIOUS_PER_YEAR, coupling_factor, simulate_crashes,
                              simulate_fleet)

OUT = "outputs"
FIG = os.path.join(OUT, "figures")

INK = "#1d2433"; MUTED = "#6b7385"; GRID = "#e6e8ee"
C_PRESPOT = "#e8590c"; C_HIST = "#3b5bdb"; C_MORTH = "#868e96"; C_ORACLE = "#2b8a3e"; C_COMB = "#9c36b5"


def style(ax, title=None, xlabel=None, ylabel=None):
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(True, color=GRID, lw=0.8); ax.set_axisbelow(True)
    if title: ax.set_title(title, loc="left", fontsize=11.5, color=INK, fontweight="bold", pad=10)
    if xlabel: ax.set_xlabel(xlabel, color=MUTED, fontsize=9.5)
    if ylabel: ax.set_ylabel(ylabel, color=MUTED, fontsize=9.5)


# ----------------------------------------------------------------------------- figures
def fig_detector_trace(path):
    import matplotlib.pyplot as plt
    net = build_city(seed=7)
    rng = np.random.default_rng(11)
    for _ in range(20):   # find a trip with all three event types in the first 4 minutes
        tr = simulate_trip(net, rng, n_legs=10, rates_per_km={"hard_brake": 1.5, "swerve": 1.2, "pothole": 0.8, "handling": 0.4})
        types = {l["type"] for l in tr.labels if l["t"] < 240}
        if {"hard_brake", "swerve", "pothole", "handling"} <= types:
            break
    res = detect_events(tr.t, tr.acc, tr.gyr, tr.t_gps, tr.xy_gps, tr.spd_gps)
    S = res["signals"]; t = tr.t; m = t < 240
    fig, axs = plt.subplots(4, 1, figsize=(10, 7.2), sharex=True, gridspec_kw=dict(hspace=0.25))
    axs[0].plot(t[m], tr.acc[m, 0], lw=0.5, color="#adb5bd", label="phone x")
    axs[0].plot(t[m], tr.acc[m, 1], lw=0.5, color="#ced4da", label="phone y")
    axs[0].plot(t[m], tr.acc[m, 2], lw=0.5, color="#868e96", label="phone z")
    style(axs[0], "Raw phone accelerometer (any mounting)  →  what PreSpot recovers", ylabel="m/s²")
    axs[0].legend(fontsize=8, frameon=False, ncol=3, loc="upper right")
    axs[1].plot(t[m], S["a_lon"][m], color=C_HIST, lw=1)
    axs[1].plot(t[m], tr.truth["a_lon"][m], color=INK, lw=0.6, alpha=0.35, label="true")
    axs[1].axhline(-3.0, color=C_PRESPOT, ls="--", lw=0.8)
    style(axs[1], ylabel="forward m/s²"); axs[1].legend(fontsize=8, frameon=False, loc="lower right")
    axs[2].plot(t[m], S["yaw"][m], color=C_COMB, lw=1)
    style(axs[2], ylabel="yaw rad/s")
    axs[3].plot(t[m], S["speed"][m] * 3.6, color=INK, lw=1)
    style(axs[3], xlabel="seconds", ylabel="km/h")
    unst = ~S["stable"] & m
    for ax in axs:
        ax.fill_between(t[m], 0, 1, where=unst[m], transform=ax.get_xaxis_transform(), color="#ffe066", alpha=0.35, lw=0)
    colors = {"hard_brake": C_PRESPOT, "swerve": C_COMB, "pothole": "#495057"}
    for e in res["events"]:
        if e["t"] < 240:
            for ax in axs:
                ax.axvline(e["t"], color=colors[e["type"]], lw=1.2, alpha=0.8)
            axs[0].text(e["t"], axs[0].get_ylim()[1], {"hard_brake": "hard brake", "swerve": "swerve", "pothole": "pothole"}[e["type"]],
                        rotation=90, va="top", ha="right", fontsize=7.5, color=colors[e["type"]])
    axs[3].text(0.01, 0.08, "yellow band = phone being handled (ignored)", transform=axs[3].transAxes, fontsize=8, color=MUTED)
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def fig_capture(h2h, path):
    import matplotlib.pyplot as plt
    days = [7, 14, 30, 60, 90]
    fig, axs = plt.subplots(1, 2, figsize=(12.5, 4.4), gridspec_kw=dict(wspace=0.25, width_ratios=[1.1, 1]))
    ax = axs[0]
    names = [("MoRTH rule\n3 yrs crashes", "morth_rule", C_MORTH),
             ("Crash history\n3 yrs crashes", "crash_history", C_HIST),
             ("PreSpot\n7 days riders", "prespot_7d", C_PRESPOT),
             ("PreSpot +\nhistory", "combined_30d", C_COMB),
             ("Ceiling\n(perfect)", "oracle", C_ORACLE)]
    vals = [h2h[k]["recall"]["mean"] * 100 for _, k, _ in names]
    lo = [h2h[k]["recall"]["lo"] * 100 for _, k, _ in names]
    hi = [h2h[k]["recall"]["hi"] * 100 for _, k, _ in names]
    x = np.arange(len(names))
    ax.bar(x, vals, color=[c for *_, c in names], width=0.62)
    ax.errorbar(x, vals, yerr=[np.array(vals) - lo, np.array(hi) - vals], fmt="none", ecolor=INK, lw=0.8, capsize=3)
    for i, v in enumerate(vals):
        ax.text(i + 0.33, v + 2, f"{v:.0f}%", ha="left", fontsize=10, color=INK, fontweight="bold")
    ax.set_xticks(x); ax.set_xticklabels([n for n, *_ in names], fontsize=8.2)
    ax.set_ylim(0, 112)
    style(ax, "Truly most dangerous roads found", ylabel="% of true top-5% segments flagged")
    ms = h2h["morth_rule"]["size"]["mean"]
    ax.text(0, hi[0] + 12, f"flags only\n{ms:.0f} roads", ha="center", fontsize=8, color=MUTED)

    ax = axs[1]
    p = [h2h[f"prespot_{d}d"]["recall"]["mean"] * 100 for d in days]
    pl = [h2h[f"prespot_{d}d"]["recall"]["lo"] * 100 for d in days]
    ph = [h2h[f"prespot_{d}d"]["recall"]["hi"] * 100 for d in days]
    ax.fill_between(days, pl, ph, color=C_PRESPOT, alpha=0.15, lw=0)
    ax.plot(days, p, "-o", color=C_PRESPOT, lw=2, ms=5, label="PreSpot (days of fleet data)")
    hv = h2h["crash_history"]["recall"]["mean"] * 100
    ax.axhline(hv, color=C_HIST, lw=2, ls="--", label="Crash history after 3 years")
    mv = h2h["morth_rule"]["recall"]["mean"] * 100
    ax.axhline(mv, color=C_MORTH, lw=2, ls=":", label="MoRTH black-spot rule after 3 years")
    ax.set_xscale("log"); ax.set_xticks(days); ax.set_xticklabels([str(d) for d in days])
    ax.set_ylim(0, 100)
    style(ax, "One week of rider data ≈ three years of crash records", xlabel="days of fleet data (250 riders)", ylabel="% of true top-5% found")
    ax.legend(fontsize=8.5, frameon=False, loc="lower right")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def fig_sensitivity(sens, path):
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 3, figsize=(13, 3.9), gridspec_kw=dict(wspace=0.3))
    for ax, key, xl, title, logx in [
        (axs[0], "coupling", "near-miss / crash mismatch (lognormal σ)", "Loses to crash history once σ > 0.5", False),
        (axs[1], "fleet", "riders in the fleet", "Works even with a small fleet", True),
        (axs[2], "density", "serious crashes a year on the network", "Biggest gain where crash data is thin", True)]:
        d = sens[key]
        xs = [float(k) for k in d]
        for m, c, lab, ls in [("prespot_30d", C_PRESPOT, "PreSpot, 30 days", "-"), ("crash_history", C_HIST, "Crash history, 3 years", "--"),
                              ("oracle", C_ORACLE, "Ceiling", ":")]:
            ax.plot(xs, [d[k][m]["mean"] * 100 for k in d], ls, marker="o", ms=4, color=c, lw=2, label=lab)
        if logx:
            from matplotlib.ticker import NullFormatter
            ax.set_xscale("log"); ax.set_xticks(xs); ax.set_xticklabels([f"{x:g}" for x in xs])
            ax.xaxis.set_minor_formatter(NullFormatter())
        style(ax, title, xlabel=xl, ylabel="% of next-2-yr serious crashes\non flagged roads (top 5%)")
        ax.set_ylim(0, 50)
    axs[0].legend(fontsize=8, frameon=False, loc="lower left")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


def fig_new_hazard(nh, path):
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(8.5, 3.0))
    rows = [("PreSpot change alarm", nh["prespot_days"], 1, C_PRESPOT, nh["horizon_days"]),
            ("Crash-count change test", nh["crash_test_months"], 30.4, C_HIST, nh["horizon_months"] * 30.4),
            ("MoRTH black-spot rule", nh["morth_months"], 30.4, C_MORTH, nh["horizon_months"] * 30.4)]
    for i, (lab, s, mult, c, cap) in enumerate(rows):
        med = min(s["median"] * mult, cap)
        ax.barh(i, med, color=c, height=0.55)
        txt = f'{s["median"]:.0f} days' if mult == 1 else (f'{s["median"]:.0f} months' if s["median"] * mult < cap else f'> {cap / 365:.0f} years')
        if mult == 1:
            txt += f'   ({s["never_share"] * 100:.0f}% not within 6 months; busy arterials: {nh["prespot_by_class"]["arterial"]["median"]:.0f} days)'
        else:
            txt += f'   ({s["never_share"] * 100:.0f}% not flagged within 6 years)'
        ax.text(med + 15, i, txt, va="center", fontsize=9, color=INK)
    ax.set_yticks(range(3)); ax.set_yticklabels([r[0] for r in rows], fontsize=9.5)
    ax.invert_yaxis(); ax.set_xlim(0, 3300)
    style(ax, f'Time to flag a road that just became {nh["risk_multiplier"]:g}× more dangerous (median)', xlabel="days")
    fig.savefig(path, dpi=160, bbox_inches="tight"); plt.close(fig)


# ----------------------------------------------------------------------------- dashboard
def dashboard_data(detector, days=120, hazard_day=60, n_riders=250, seed=9):
    """One city, 120 days of fleet data, with three roads turning dangerous on day 60."""
    rng = np.random.default_rng(seed)
    net = build_city(seed=7)
    k = int(round(E.TOP_SHARE * net.n))
    mu = net.expected_serious_crashes(SERIOUS_PER_YEAR)
    serious, allc = simulate_crashes(net, 3, rng)
    coup = coupling_factor(net.n, 0.5, rng)
    # pick 3 busy roads, not already top, for new hazards
    # demo scenario: put the new hazards on arterials so the alarms are visible
    cand = np.where((net.cls == "arterial") & ~np.isin(np.arange(net.n), top_k(mu, 3 * k)))[0]
    new = rng.choice(cand, 3, replace=False)
    labels = ["Metro construction diversion", "Bus stop moved onto carriageway", "Median broken for U-turns"]
    risk_new = net.risk.copy(); risk_new[new] *= 2.5
    pre = simulate_fleet(net, n_riders, hazard_day, rng, coup, detector)
    post = simulate_fleet(net, n_riders, days - hazard_day, rng, coup, detector, risk=risk_new)
    brakes = np.concatenate([pre.brakes, post.brakes]); swerves = np.concatenate([pre.swerves, post.swerves])
    passes = np.concatenate([pre.passes, post.passes])
    ev = brakes + swerves

    # CUSUM from day 46 (days 1-45 calibrate the baseline)
    CAL = 45
    class _P: pass
    cal = _P(); cal.events = ev[:CAL]; cal.passes = passes[:CAL]
    alarm = E.cusum_alarms(cal, ev[CAL:], passes[CAL:], net.cls, k=2.0, h=5.0, persist=3)
    alarm_day = np.where(alarm > 0, alarm + CAL, 0)

    scores, conf = [], []
    for d in range(1, days + 1):
        lo = max(0, d - 90)
        s, sh, rt = prespot_score(ev[lo:d].sum(0), passes[lo:d].sum(0), net.volume, net.cls)
        scores.append(s)
        conf.append(top_k_confidence(sh, rt, net.volume, k, draws=400, seed=d))
    scores = np.array(scores); conf = np.array(conf)

    ny_rows = sorted({round(y / 380) for y in net.nodes[:, 1]})
    def name(sidx):
        a, b = net.nodes[net.u[sidx]], net.nodes[net.v[sidx]]
        ia, ja = int(round(a[0] / 380)), int(round(a[1] / 380))
        ib, jb = int(round(b[0] / 380)), int(round(b[1] / 380))
        ordn = lambda n: f"{n}{'th' if 11 <= n % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"
        if ja == jb:   # horizontal = Main road
            return f"{ordn(ja + 1)} Main, {ordn(min(ia, ib) + 1)}–{ordn(max(ia, ib) + 1)} Cross"
        return f"{ordn(ia + 1)} Cross, {ordn(min(ja, jb) + 1)}–{ordn(max(ja, jb) + 1)} Main"

    segs = []
    for s in range(net.n):
        segs.append(dict(id=s, name=name(s), cls=str(net.cls[s]),
                         a=[round(float(v), 1) for v in net.nodes[net.u[s]]],
                         b=[round(float(v), 1) for v in net.nodes[net.v[s]]],
                         vol=int(net.volume[s]), len=round(float(net.length[s])),
                         crash3=int(allc[s]), serious3=int(serious[s]),
                         truth=round(float(mu[s]), 3), hazards=net.hazards[s],
                         new_hazard=(labels[list(new).index(s)] if s in new else None),
                         alarm=int(alarm_day[s])))
    return dict(
        k=k, days=days, hazard_day=hazard_day, riders=n_riders,
        morth=morth_black_spots(serious).tolist(),
        segments=segs,
        brakes=brakes.T.tolist(), swerves=swerves.T.tolist(), passes=passes.T.tolist(),
        scores=np.round(scores.T, 3).tolist(), conf=np.round(conf.T, 2).tolist(),
        live_segment=int(top_k(scores[-1], 1)[0]),
    )


def build_dashboard(data, results, figs, path):
    with open(os.path.join(os.path.dirname(__file__), "prespot", "dashboard_template.html")) as f:
        html = f.read()
    imgs = {}
    for key, p in figs.items():
        with open(p, "rb") as f:
            imgs[key] = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    payload = json.dumps(dict(city=data, results=results, imgs=imgs), separators=(",", ":"))
    html = html.replace("/*__PRESPOT_DATA__*/null", payload)
    with open(path, "w") as f:
        f.write(html)


# ----------------------------------------------------------------------------- reports
def write_markdown(r, path):
    h, d, s, nh = r["head_to_head"], r["detector"], r["sensitivity"], r["new_hazard"]
    pct = lambda x: f'{x["mean"] * 100:.0f}% ({x["lo"] * 100:.0f}–{x["hi"] * 100:.0f})'
    L = ["# PreSpot results (auto-generated by run_demo.py)", "",
         f"Generated {r['generated']}. All numbers are means over repeated simulated cities, with 95% intervals.", "",
         "## E0. Near-miss detector on raw phone signals (held-out trips)", "",
         f"{d['trips']} trips, {d['km']} km, {d['hours']} h of 25 Hz accelerometer + gyroscope + 1 Hz GPS, "
         f"random phone mounting, {d['handling_events']} phone-handling episodes. Events are injected more densely than in real riding (stress test).", "",
         "| Event | True positives | False positives | Missed | Precision | Recall |", "|---|---|---|---|---|---|"]
    for typ in ("hard_brake", "swerve", "pothole"):
        x = d[typ]
        L.append(f"| {typ.replace('_', ' ')} | {x['tp']} | {x['fp']} | {x['fn']} | {x['precision']:.2f} | {x['recall']:.2f} |")
    L += ["", f"False near-misses per km: {d['false_near_misses_per_km']}. Map-matching accuracy (event placed on the right ~380 m segment): {d['map_match_accuracy'] * 100:.0f}%.", "",
          f"## E1. Which roads get flagged ({h['runs']} simulated cities, {h['n']} segments, top 5% = {h['k']} segments)", "",
          "Capture = share of the NEXT two years' serious crashes that happen on the flagged roads. Recall = share of the truly most dangerous 5% of roads that were flagged.", "",
          "| Method | Data needed | Roads flagged | Recall of true top 5% | Future serious crashes captured |", "|---|---|---|---|---|"]
    rows = [("Random pick", "none", "random"), ("Busiest roads", "traffic counts", "volume"),
            ("MoRTH black-spot rule (≥5 serious in 3 yrs)", "3 years of crashes", "morth_rule"),
            ("Crash-history ranking", "3 years of crashes", "crash_history")]
    rows += [(f"PreSpot", f"{dd} days of fleet data", f"prespot_{dd}d") for dd in (7, 14, 30, 60, 90)]
    rows += [("PreSpot + crash history", "30 days + 3 years", "combined_30d"), ("Perfect knowledge (ceiling)", "-", "oracle")]
    for lab, need, key in rows:
        L.append(f"| {lab} | {need} | {h[key]['size']['mean']:.0f} | {pct(h[key]['recall'])} | {pct(h[key]['capture'])} |")
    L += ["", f"At the MoRTH list's own size ({h['morth_rule']['size']['mean']:.0f} roads), PreSpot after 7 days captures "
          f"{pct(h['prespot_7d_at_morth_size']['capture'])} of future serious crashes vs {pct(h['morth_rule']['capture'])} for the MoRTH list.", "",
          "## E2. Where it fails (sensitivity, share of future serious crashes captured, top 5%)", ""]
    for key, lab in (("coupling", "Near-miss/crash mismatch σ"), ("fleet", "Riders"), ("density", "Serious crashes / year")):
        L += [f"| {lab} | PreSpot 30 d | PreSpot 90 d | Crash history 3 yrs | Ceiling |", "|---|---|---|---|---|"]
        for kk, v in s[key].items():
            L.append(f"| {kk} | {v['prespot_30d']['mean'] * 100:.0f}% | {v['prespot_90d']['mean'] * 100:.0f}% | {v['crash_history']['mean'] * 100:.0f}% | {v['oracle']['mean'] * 100:.0f}% |")
        L.append("")
    L += [f"## E3. Roads that just became {nh['risk_multiplier']:g}× more dangerous ({nh['n_roads']} roads)", "",
          "| Method | Median time to flag | 25th–75th percentile | Not flagged within horizon |", "|---|---|---|---|",
          f"| PreSpot change alarm (CUSUM k={nh['cusum']['k']:g}, h={nh['cusum']['h']:g}, {nh['cusum']['persist']} days in a row) | {nh['prespot_days']['median']:.0f} days | {nh['prespot_days']['p25']:.0f}–{nh['prespot_days']['p75']:.0f} days | {nh['prespot_days']['never_share'] * 100:.0f}% (6 months) |",
          f"| Crash-count change test | {nh['crash_test_months']['median']:.0f} months | {nh['crash_test_months']['p25']:.0f}–{nh['crash_test_months']['p75']:.0f} months | {nh['crash_test_months']['never_share'] * 100:.0f}% (6 years) |",
          f"| MoRTH black-spot rule | {nh['morth_months']['median']:.0f} months | {nh['morth_months']['p25']:.0f}–{nh['morth_months']['p75']:.0f} months | {nh['morth_months']['never_share'] * 100:.0f}% (6 years) |", "",
          "By road class (PreSpot): " + ", ".join(f"{c} median {v['median']:.0f} days ({v['never_share'] * 100:.0f}% not within 6 months)" for c, v in nh["prespot_by_class"].items()) + ".",
          f"False alarms: {nh['prespot_false_alarm_share_6m'] * 100:.1f}% of unchanged roads raise an alarm in 6 months. (A value of 73 months means 'not within 6 years'.)", "",
          "Speed vs false alarms (alarm threshold h, days the alarm must persist):", "",
          "| h | persist | Median days | Not within 6 months | Arterials median | Collectors median | Unchanged roads falsely flagged in 6 months |", "|---|---|---|---|---|---|---|"]
    for t in nh.get("tradeoff", []):
        L.append(f"| {t['h']} | {t['persist']} | {t['median_days']:.0f} | {t['not_within_6m'] * 100:.0f}% | {t['arterial_median']:.0f} | {t['collector_median']:.0f} | {t['false_alarm_share_6m'] * 100:.1f}% |")
    L.append("")
    with open(path, "w") as f:
        f.write("\n".join(L))


def write_sample_csv(path):
    net = build_city(seed=7)
    rng = np.random.default_rng(5)
    for _ in range(50):   # a short ride that contains every event type
        tr = simulate_trip(net, rng, n_legs=10)
        if {"hard_brake", "swerve", "pothole"} <= {l["type"] for l in tr.labels}:
            break
    lat0, lon0 = 12.9716, 77.5946   # arbitrary origin so the CSV has real-looking coordinates
    gx = {round(t, 2): i for i, t in enumerate(tr.t_gps)}
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "ax", "ay", "az", "gx", "gy", "gz", "lat", "lon", "speed"])
        for i, t in enumerate(tr.t):
            row = [f"{t:.3f}"] + [f"{v:.4f}" for v in tr.acc[i]] + [f"{v:.5f}" for v in tr.gyr[i]]
            j = gx.get(round(t, 2))
            if j is not None:
                x, y = tr.xy_gps[j]
                row += [f"{lat0 + y / 110540.0:.7f}", f"{lon0 + x / (111320.0 * np.cos(np.radians(lat0))):.7f}", f"{tr.spd_gps[j]:.2f}"]
            else:
                row += ["", "", ""]
            w.writerow(row)
    return {l["type"]: sum(1 for m in tr.labels if m["type"] == l["type"]) for l in tr.labels}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    a = ap.parse_args()
    os.makedirs(FIG, exist_ok=True)
    reps = dict(trips=15, h2h=10, sens=6, haz=8) if a.quick else dict(trips=60, h2h=40, sens=25, haz=30)
    t0 = time.time()
    print("E0  detector on held-out raw traces ...", flush=True)
    det = E.evaluate_detector(n_trips=reps["trips"])
    dm = E.detector_model_from(det)
    print(f"    hard brake P={det['hard_brake']['precision']:.2f} R={det['hard_brake']['recall']:.2f} | "
          f"swerve P={det['swerve']['precision']:.2f} R={det['swerve']['recall']:.2f} | "
          f"pothole P={det['pothole']['precision']:.2f} R={det['pothole']['recall']:.2f}")
    print("E1  head-to-head vs crash-based methods ...", flush=True)
    h2h = E.head_to_head(n_seeds=reps["h2h"], detector=dm)
    print(f"    recall of true top 5%: MoRTH {h2h['morth_rule']['recall']['mean']:.2f}, crash history {h2h['crash_history']['recall']['mean']:.2f}, "
          f"PreSpot 7d {h2h['prespot_7d']['recall']['mean']:.2f}, 90d {h2h['prespot_90d']['recall']['mean']:.2f}")
    print("E2  sensitivity ...", flush=True)
    sens = E.sensitivity(n_seeds=reps["sens"], detector=dm)
    print("E3  new hazards ...", flush=True)
    nh = E.new_hazard(n_seeds=reps["haz"], detector=dm)
    tradeoff = []
    for h, pp in [(4, 1), (5, 1), (5, 3), (6, 1), (5, 7)]:
        r = E.new_hazard(n_seeds=max(4, reps["haz"] // 2), detector=dm, cusum_h=h, cusum_persist=pp)
        tradeoff.append(dict(h=h, persist=pp, median_days=r["prespot_days"]["median"],
                             not_within_6m=r["prespot_days"]["never_share"],
                             arterial_median=r["prespot_by_class"].get("arterial", {}).get("median"),
                             collector_median=r["prespot_by_class"].get("collector", {}).get("median"),
                             false_alarm_share_6m=r["prespot_false_alarm_share_6m"]))
    nh["tradeoff"] = tradeoff
    print(f"    PreSpot median {nh['prespot_days']['median']:.0f} days; MoRTH median {nh['morth_months']['median']:.0f} months")

    results = dict(generated=time.strftime("%Y-%m-%d %H:%M"), quick=a.quick, detector=det,
                   detector_model=dm.__dict__, head_to_head=h2h, sensitivity=sens, new_hazard=nh)
    with open(os.path.join(OUT, "results.json"), "w") as f:
        json.dump(results, f, indent=1)
    write_markdown(results, os.path.join(OUT, "results.md"))

    print("    figures ...", flush=True)
    figs = dict(detector=os.path.join(FIG, "detector_trace.png"), capture=os.path.join(FIG, "head_to_head.png"),
                sensitivity=os.path.join(FIG, "sensitivity.png"), hazard=os.path.join(FIG, "new_hazard.png"))
    fig_detector_trace(figs["detector"]); fig_capture(h2h, figs["capture"])
    fig_sensitivity(sens, figs["sensitivity"]); fig_new_hazard(nh, figs["hazard"])

    print("    dashboard ...", flush=True)
    data = dashboard_data(dm)
    build_dashboard(data, results, figs, os.path.join(OUT, "dashboard.html"))
    counts = write_sample_csv(os.path.join(OUT, "sample_trip.csv"))
    print(f"done in {time.time() - t0:.0f} s -> {OUT}/dashboard.html, results.md, figures/")
    print(f"sample_trip.csv contains (ground truth): {counts}")


if __name__ == "__main__":
    main()
