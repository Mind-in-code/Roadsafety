"""Near-miss detector for raw phone sensor data (works for any phone mounting).

Pipeline
1. Gravity: a 6 s moving average of the accelerometer gives the "down" axis.
   When the 1 s and 6 s estimates disagree by more than 25 degrees the phone is
   being handled; those stretches are masked out.
2. Horizontal plane: accelerometer projected onto the plane perpendicular to
   gravity. Its heading relative to the bike is unknown, so we fit it: the
   forward axis is the direction whose acceleration best matches the change in
   GPS speed (least squares over the whole trip).
3. Yaw rate: gyroscope projected onto the gravity axis. Two-wheelers lean into
   turns, so lateral acceleration is not seen by a phone fixed to the bike; the
   yaw rate is.

Events
* hard_brake  forward deceleration < -3.0 m/s^2 (about 0.3 g) for at least
              0.4 s, confirmed by a GPS speed drop of at least 2 m/s.
* swerve      a yaw-rate peak above 0.35 rad/s followed within 2.2 s by an
              opposite peak, with net heading change under 25 degrees and peak
              lateral acceleration (speed x yaw rate) above 2.5 m/s^2. Ordinary
              turns have one peak and a large heading change, so they are ignored.
* pothole     a vertical jolt above 5 m/s^2 lasting under 0.3 s (logged as a
              road-surface defect, not a near-miss).

Command line:  python -m prespot.detect trip.csv  [--out events.csv]
CSV columns:   t,ax,ay,az,gx,gy,gz,lat,lon,speed
               (lat/lon/speed only on rows with a GPS fix, empty otherwise;
               ax..az in m/s^2 including gravity; gx..gz in rad/s)
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import asdict, dataclass

import numpy as np


@dataclass
class Config:
    brake_thr: float = 3.0        # m/s^2
    brake_min_dur: float = 0.4    # s
    brake_min_drop: float = 2.0   # m/s GPS speed drop
    swerve_yaw: float = 0.35      # rad/s (yaw-rate peak) ...
    swerve_peak_lat: float = 1.8  # ... or speed x yaw rate above this, m/s^2
    swerve_window: float = 2.2    # s
    swerve_max_heading: float = np.radians(25)
    swerve_min_lat: float = 2.5   # m/s^2
    pothole_thr: float = 5.0      # m/s^2
    min_speed: float = 3.0        # m/s


def movavg(x: np.ndarray, n: int) -> np.ndarray:
    """Centred moving average along axis 0, edges normalised."""
    n = max(1, int(n))
    x = np.asarray(x, float)
    k = np.ones(n)
    if x.ndim == 1:
        num = np.convolve(x, k, mode="same")
        den = np.convolve(np.ones_like(x), k, mode="same")
        return num / den
    return np.stack([movavg(x[:, j], n) for j in range(x.shape[1])], axis=1)


def _rolling_min(x: np.ndarray, n: int) -> np.ndarray:
    """Centred rolling minimum over n samples."""
    n = max(1, int(n)) | 1
    pad = np.pad(x, (n // 2, n // 2), mode="edge")
    return np.lib.stride_tricks.sliding_window_view(pad, n).min(axis=1)


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    m = np.concatenate([[False], mask, [False]]).astype(int)
    d = np.diff(m)
    return list(zip(np.where(d == 1)[0], np.where(d == -1)[0]))


def detect_events(t, acc, gyr, t_gps, xy_gps, spd_gps, cfg: Config | None = None) -> dict:
    cfg = cfg or Config()
    t = np.asarray(t, float); acc = np.asarray(acc, float); gyr = np.asarray(gyr, float)
    fs = 1.0 / np.median(np.diff(t))

    g_long = movavg(acc, 6 * fs)
    gmag = np.linalg.norm(g_long, axis=1, keepdims=True)
    ghat = g_long / gmag

    # horizontal basis perpendicular to gravity
    ref = np.eye(3)[np.argmin(np.abs(ghat.mean(0)))]
    e1 = ref - (ghat @ ref)[:, None] * ghat
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 = np.cross(ghat, e1)
    h1, h2 = (acc * e1).sum(1), (acc * e2).sum(1)
    vert = (acc * ghat).sum(1) - gmag[:, 0]
    yaw = (gyr * ghat).sum(1)

    spd = np.interp(t, t_gps, spd_gps)
    a_gps = np.interp(t, t_gps, movavg(np.gradient(spd_gps, t_gps), 3))
    course = np.unwrap(np.arctan2(np.gradient(xy_gps[:, 1]), np.gradient(xy_gps[:, 0])))
    yaw_gps = movavg(np.gradient(course, t_gps), 3) * (spd_gps > 2.0)
    lat_gps = np.interp(t, t_gps, movavg(np.abs(yaw_gps * spd_gps), 3))

    # forward axis: fit cos/sin so that forward acceleration matches GPS speed change
    sm = int(fs)
    H = np.stack([movavg(h1, sm), movavg(h2, sm)], axis=1)

    def fit_theta(mask):
        if mask.sum() < 10 * fs:
            mask = np.ones(len(t), bool)
        coef, *_ = np.linalg.lstsq(H[mask], a_gps[mask], rcond=None)
        return float(np.arctan2(coef[1], coef[0]))

    theta = fit_theta(spd > 1.5)
    # Phone handling: specific force that rotates away from gravity in a way the
    # bike's own speed change cannot explain (braking tilts it too, but along the
    # forward axis and in step with GPS speed).
    # GPS shows the bike slowing somewhere within +-2 s (1 Hz GPS lags a sharp brake)
    gps_braking = _rolling_min(movavg(a_gps, sm), int(4 * fs)) < -1.0
    for _ in range(2):
        fwd = np.cos(theta) * e1 + np.sin(theta) * e2
        resid = movavg(acc, sm) - (gmag[:, 0:1] * ghat) - movavg(a_gps, sm)[:, None] * fwd
        hres = resid - (resid * ghat).sum(1, keepdims=True) * ghat
        side = np.linalg.norm(hres - (hres * fwd).sum(1, keepdims=True) * fwd, axis=1)
        # a leaning bike tilts the phone sideways by about its lateral acceleration;
        # measure the turn from the GPS track (the phone's gyro also spins when
        # it is handled, the GPS course does not)
        side = np.maximum(0.0, side - np.minimum(lat_gps, 4.0))
        along = np.abs((hres * fwd).sum(1))
        unstable = (side > 3.0) | ((along > 4.0) & ~gps_braking) | (movavg(np.linalg.norm(gyr - yaw[:, None] * ghat, axis=1), int(1.0 * fs)) > 2.5)
        unstable = movavg(unstable.astype(float), 3 * fs) > 0    # dilate +-1.5 s
        stable = ~unstable
        theta = fit_theta(stable & (spd > 1.5))

    # Second pass: a 6 s gravity estimate soaks up part of every hard brake
    # (it high-passes the forward signal). Re-estimate gravity over 20 s,
    # leaving out the handling stretches, and rebuild the frame.
    wgt = stable.astype(float)
    den = movavg(wgt, 20 * fs)
    g20 = movavg(acc * wgt[:, None], 20 * fs) / np.maximum(den, 1e-6)[:, None]
    gvec = np.where((den > 0.3)[:, None], g20, g_long)
    gmag = np.linalg.norm(gvec, axis=1, keepdims=True)
    ghat = gvec / gmag
    e1 = ref - (ghat @ ref)[:, None] * ghat
    e1 /= np.linalg.norm(e1, axis=1, keepdims=True)
    e2 = np.cross(ghat, e1)
    h1, h2 = (acc * e1).sum(1), (acc * e2).sum(1)
    vert = (acc * ghat).sum(1) - gmag[:, 0]
    yaw = (gyr * ghat).sum(1)
    H = np.stack([movavg(h1, sm), movavg(h2, sm)], axis=1)
    theta = fit_theta(stable & (spd > 1.5))
    a_lon = movavg(np.cos(theta) * h1 + np.sin(theta) * h2, int(0.5 * fs))
    yaw_s = movavg(yaw, int(0.3 * fs))
    gps_x = np.interp(t, t_gps, xy_gps[:, 0])
    gps_y = np.interp(t, t_gps, xy_gps[:, 1])

    events = []

    def add(typ, i, severity, extra=None):
        ev = dict(type=typ, t=float(t[i]), x=float(gps_x[i]), y=float(gps_y[i]),
                  speed=float(spd[i]), severity=float(severity))
        if extra:
            ev.update(extra)
        events.append(ev)

    # hard braking
    for a, b in _runs((a_lon < -cfg.brake_thr) & stable & (spd > cfg.min_speed * 0.7)):
        if (b - a) / fs < cfg.brake_min_dur:
            continue
        before = np.interp(t[a] - 1.0, t_gps, spd_gps)
        after = np.interp(t[b - 1] + 1.5, t_gps, spd_gps)
        if before - after < cfg.brake_min_drop:
            continue
        i = a + int(np.argmin(a_lon[a:b]))
        add("hard_brake", i, -a_lon[i], dict(speed_drop=float(before - after)))

    # swerves: opposite-signed yaw peaks close together, little net heading change
    peaks = []
    lat_s = np.abs(yaw_s) * spd
    for a, b in _runs(((lat_s > cfg.swerve_peak_lat) | (np.abs(yaw_s) > cfg.swerve_yaw)) & (np.abs(yaw_s) > 0.12)
                      & stable & (spd > cfg.min_speed)):
        i = a + int(np.argmax(np.abs(yaw_s[a:b])))
        peaks.append(i)
    used = set()
    for k, i in enumerate(peaks):
        if i in used:
            continue
        for j in peaks[k + 1:]:
            if t[j] - t[i] > cfg.swerve_window:
                break
            if np.sign(yaw_s[j]) != np.sign(yaw_s[i]):
                lo = max(0, i - int(0.8 * fs)); hi = min(len(t), j + int(0.8 * fs))
                net = abs(np.sum(yaw_s[lo:hi]) / fs)
                lat = float(np.max(np.abs(yaw_s[i:j + 1]) * spd[i:j + 1]))
                if net < cfg.swerve_max_heading and lat > cfg.swerve_min_lat:
                    add("swerve", i, lat, dict(net_heading_deg=float(np.degrees(net))))
                    used.update({i, j})
                break

    # potholes / road surface
    vert_hp = vert - movavg(vert, int(fs))
    for a, b in _runs((np.abs(vert_hp) > cfg.pothole_thr) & (spd > 2.0)):
        if (b - a) / fs <= 0.3:
            i = a + int(np.argmax(np.abs(vert_hp[a:b])))
            add("pothole", i, abs(vert_hp[i]))

    # merge duplicates of the same type within 2.5 s (keep the strongest)
    events.sort(key=lambda e: (e["type"], e["t"]))
    merged = []
    for ev in events:
        if merged and merged[-1]["type"] == ev["type"] and ev["t"] - merged[-1]["t"] < 2.5:
            if ev["severity"] > merged[-1]["severity"]:
                merged[-1] = ev
            continue
        merged.append(ev)
    merged.sort(key=lambda e: e["t"])
    return dict(events=merged, theta=theta, stable_share=float(stable.mean()),
                signals=dict(a_lon=a_lon, yaw=yaw_s, vert=vert_hp, speed=spd, stable=stable))


def match_labels(events: list, labels: list, tol: float = 2.0) -> dict:
    """Score detections against labels. Returns per-type tp/fp/fn."""
    out = {}
    for typ in ("hard_brake", "swerve", "pothole"):
        det = [e for e in events if e["type"] == typ]
        lab = [l for l in labels if l["type"] == typ]
        hit_lab = set()
        tp = 0
        for e in det:
            best = None
            for k, l in enumerate(lab):
                if k not in hit_lab and abs(l["t"] - e["t"]) <= tol:
                    best = k
                    break
            if best is not None:
                hit_lab.add(best); tp += 1
        out[typ] = dict(tp=tp, fp=len(det) - tp, fn=len(lab) - len(hit_lab))
    return out


# ----------------------------------------------------------------------------- CLI
def _local_xy(lat, lon):
    lat0, lon0 = np.nanmean(lat), np.nanmean(lon)
    x = (lon - lon0) * 111320.0 * np.cos(np.radians(lat0))
    y = (lat - lat0) * 110540.0
    return x, y, (lat0, lon0)


def load_csv(path: str):
    with open(path, newline="") as f:
        rows = list(csv.DictReader(f))
    if not rows:
        raise ValueError("empty CSV")
    def col(name):
        return np.array([float(r[name]) if r.get(name) not in (None, "") else np.nan for r in rows])
    t = col("t")
    acc = np.stack([col("ax"), col("ay"), col("az")], 1)
    gyr = np.stack([col("gx"), col("gy"), col("gz")], 1)
    lat, lon, spd = col("lat"), col("lon"), col("speed")
    has = ~np.isnan(lat) & ~np.isnan(lon)
    if has.sum() < 5:
        raise ValueError("need at least 5 rows with a GPS fix (lat, lon)")
    x, y, origin = _local_xy(lat[has], lon[has])
    t_gps = t[has]
    s = spd[has]
    if np.isnan(s).any():          # derive speed from positions if missing
        d = np.hypot(np.diff(x), np.diff(y)) / np.maximum(np.diff(t_gps), 1e-3)
        s = np.concatenate([[d[0]], d])
    return t, acc, gyr, t_gps, np.stack([x, y], 1), s, origin


def main(argv=None):
    p = argparse.ArgumentParser(description="Detect near-misses in a phone sensor CSV")
    p.add_argument("csv")
    p.add_argument("--out", help="write events to this CSV")
    a = p.parse_args(argv)
    t, acc, gyr, t_gps, xy, spd, (lat0, lon0) = load_csv(a.csv)
    res = detect_events(t, acc, gyr, t_gps, xy, spd)
    evs = res["events"]
    for e in evs:   # back to lat/lon
        e["lat"] = lat0 + e["y"] / 110540.0
        e["lon"] = lon0 + e["x"] / (111320.0 * np.cos(np.radians(lat0)))
    counts = {k: sum(e["type"] == k for e in evs) for k in ("hard_brake", "swerve", "pothole")}
    print(json.dumps(dict(duration_s=float(t[-1] - t[0]), counts=counts,
                          phone_stable_share=round(res["stable_share"], 3)), indent=2))
    for e in evs:
        print(f'{e["t"]:8.1f}s  {e["type"]:<10}  severity {e["severity"]:.1f}  '
              f'at {e["lat"]:.6f},{e["lon"]:.6f}  speed {e["speed"]*3.6:.0f} km/h')
    if a.out:
        keys = ["t", "type", "severity", "lat", "lon", "speed"]
        with open(a.out, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader(); w.writerows(evs)
        print(f"wrote {len(evs)} events to {a.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
