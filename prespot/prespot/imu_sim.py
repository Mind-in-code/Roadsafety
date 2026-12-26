"""Raw phone sensor traces for a two-wheeler rider (accelerometer, gyroscope, GPS).

Used to test the near-miss detector on labelled data. The physics modelled:

* a speed profile with cruising, slowing at junctions, turns and stops;
* the bike leaning into turns, so a phone fixed to the bike sees almost no
  lateral acceleration (the detector therefore relies on yaw rate for swerves);
* a phone mounted at a random tilt and heading (holder or pocket);
* engine vibration, sensor noise, gyro bias, 1 Hz GPS with 3 m error.

Labelled events injected into a trip:

* hard_brake   deceleration of 3.5 to 6.5 m/s^2 (positive class)
* swerve       an S-shaped evasive manoeuvre, 3 to 5 m/s^2 lateral (positive class)
* pothole      a sharp vertical jolt (separate road-surface class)
* handling     the rider picks the phone up and turns it (must NOT be detected)

Normal junction braking (up to 2.4 m/s^2) and ordinary turns are the hard
negatives that come for free with every trip.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from .network import ROAD_CLASSES, Network

FS = 25.0     # IMU sample rate, Hz
G = 9.81


@dataclass
class Trip:
    t: np.ndarray            # IMU timestamps (s)
    acc: np.ndarray          # (N, 3) phone-frame specific force incl. gravity, m/s^2
    gyr: np.ndarray          # (N, 3) phone-frame angular rate, rad/s
    t_gps: np.ndarray        # GPS timestamps (s), 1 Hz
    xy_gps: np.ndarray       # (M, 2) noisy GPS positions, metres
    spd_gps: np.ndarray      # (M,) noisy GPS speed, m/s
    labels: list = field(default_factory=list)   # dicts: type, t, seg, x, y
    route: list = field(default_factory=list)    # segment ids in order
    truth: dict = field(default_factory=dict)    # true signals for plotting


def _rot(axis: np.ndarray, angle: float) -> np.ndarray:
    axis = axis / np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * (k @ k)


def random_mount(rng: np.random.Generator) -> np.ndarray:
    """Rotation phone->bike frame: random heading, tilt up to 60 deg, roll up to 30 deg."""
    yaw = rng.uniform(-np.pi, np.pi)
    pitch = np.radians(rng.uniform(-60, 60))
    roll = np.radians(rng.uniform(-30, 30))
    return _rot(np.array([0, 0, 1.0]), yaw) @ _rot(np.array([0, 1.0, 0]), pitch) @ _rot(np.array([1.0, 0, 0]), roll)


def plan_route(net: Network, rng: np.random.Generator, n_legs: int) -> list[tuple[int, int, int]]:
    """Random walk without U-turns. Returns (segment, from_node, to_node) legs."""
    adj = net.adjacency()
    cur = int(rng.integers(len(net.nodes)))
    prev_seg = -1
    legs = []
    for _ in range(n_legs):
        options = [(s, b) for s, b in adj[cur] if s != prev_seg]
        if not options:
            options = adj[cur]
        s, b = options[int(rng.integers(len(options)))]
        legs.append((s, cur, b))
        prev_seg, cur = s, b
    return legs


def simulate_trip(net: Network, rng: np.random.Generator, n_legs: int = 18,
                  rates_per_km: dict | None = None) -> Trip:
    rates = {"hard_brake": 0.8, "swerve": 0.7, "pothole": 1.0, "handling": 0.3}
    if rates_per_km:
        rates.update(rates_per_km)
    legs = plan_route(net, rng, n_legs)

    # ---- route geometry ------------------------------------------------------
    pts = [net.nodes[legs[0][1]]] + [net.nodes[b] for _, _, b in legs]
    pts = np.array(pts)
    leg_len = np.linalg.norm(np.diff(pts, axis=0), axis=1)
    s_nodes = np.concatenate([[0], np.cumsum(leg_len)])
    total = s_nodes[-1]
    headings = np.arctan2(np.diff(pts[:, 1]), np.diff(pts[:, 0]))

    rider_speed = rng.uniform(0.85, 1.15)
    cruise = np.array([ROAD_CLASSES[net.cls[s]]["cruise"] for s, _, _ in legs]) * rider_speed

    # constraints at intermediate nodes: (position, target speed, hold seconds)
    constraints = []
    for k in range(1, len(pts) - 1):
        dpsi = np.angle(np.exp(1j * (headings[k] - headings[k - 1])))
        if abs(dpsi) > np.radians(30):
            constraints.append((s_nodes[k], rng.uniform(3.5, 4.5), 0.0))
        elif rng.random() < 0.10:
            constraints.append((s_nodes[k], 0.0, rng.uniform(5, 20)))      # signal stop
        elif rng.random() < 0.35:
            constraints.append((s_nodes[k], rng.uniform(3.0, 6.0), 0.0))   # junction slow-down
    constraints.append((total, 0.0, 0.0))

    # scheduled events along the route (positions in metres)
    sched = []
    for typ, rate in rates.items():
        n_ev = rng.poisson(rate * total / 1000.0)
        for pos in rng.uniform(60, total - 60, n_ev):
            sched.append((pos, typ))
    sched.sort()

    # ---- time-domain kinematics -----------------------------------------------
    dt = 1.0 / FS
    t_list, s_list, v_list, a_list = [], [], [], []
    yaw_extra, az_extra, handling = [], [], []
    labels = []
    s, v, t = 0.0, 0.0, 0.0
    ci = 0
    hold_until = -1.0
    forced = None          # (decel, v_end, t_end)
    swerve = None          # (t0, period, amplitude)
    bumps = []             # (t0, amp)
    handles = []           # (t0, dur)
    ev_i = 0
    while s < total - 0.5 and t < 3600:
        leg = min(int(np.searchsorted(s_nodes, s, side="right")) - 1, len(legs) - 1)
        while ci < len(constraints) - 1 and constraints[ci][0] < s - 1.0:
            ci += 1
        # trigger scheduled events
        while ev_i < len(sched) and sched[ev_i][0] <= s:
            pos, typ = sched[ev_i]
            ev_i += 1
            seg = legs[leg][0]
            if typ == "hard_brake" and v > 6.0 and forced is None:
                dec = rng.uniform(3.5, 6.5)
                forced = (dec, max(0.5, v - rng.uniform(4.0, 7.0)), t + 3.0)
                labels.append(dict(type=typ, t=t, seg=seg, severity=dec))
            elif typ == "swerve" and v > 5.0 and swerve is None:
                period, amp = rng.uniform(1.0, 1.6), rng.uniform(3.0, 5.0)
                swerve = (t, period, amp * rng.choice([-1, 1]))
                labels.append(dict(type=typ, t=t + period / 4, seg=seg, severity=amp))
            elif typ == "pothole" and v > 3.0:
                amp = rng.uniform(6.0, 14.0)
                bumps.append((t, amp))
                labels.append(dict(type=typ, t=t, seg=seg, severity=amp))
            elif typ == "handling":
                dur = rng.uniform(2.0, 4.0)
                handles.append((t, dur))
                labels.append(dict(type=typ, t=t + dur / 2, seg=seg, severity=0.0))

        # longitudinal control
        if t < hold_until:
            a = 0.0
            v = 0.0
        elif forced is not None:
            a = -forced[0]
            if v <= forced[1] or t > forced[2]:
                forced = None
        else:
            c = cruise[leg]
            a = float(np.clip(0.8 * (c - v), -0.8, 1.2))
            for cj in range(ci, min(ci + 3, len(constraints))):
                pos, vt, hold = constraints[cj]
                d = pos - s
                if d < -1.0:
                    continue
                if d < 1.0 and v <= vt + 0.3:
                    if hold > 0 and v < 0.3:
                        hold_until = t + hold
                        constraints[cj] = (pos, vt, 0.0)
                    continue
                a_req = (vt ** 2 - v ** 2) / (2 * max(d, 0.5))
                if a_req < -1.4:
                    a = min(a, max(a_req, -2.4))
            if v < 0.05 and a < 0:
                a = 0.0
        v = max(0.0, v + a * dt)
        if v < 0.3 and t >= hold_until and forced is None and a <= 0:
            v = 0.3            # creep through slow junctions
        s += v * dt

        ye = 0.0
        if swerve is not None:
            t0, per, amp = swerve
            if t - t0 <= per:
                ye = amp / max(v, 3.0) * np.sin(2 * np.pi * (t - t0) / per)
            else:
                swerve = None
        t_list.append(t); s_list.append(s); v_list.append(v); a_list.append(a)
        yaw_extra.append(ye)
        az_extra.append(sum(amp * np.exp(-((t - t0) / 0.04) ** 2) - 0.5 * amp * np.exp(-((t - t0 - 0.09) / 0.04) ** 2)
                            for t0, amp in bumps if -0.2 < t - t0 < 0.4))
        handling.append(max([np.sin(np.pi * (t - t0) / dur) for t0, dur in handles if 0 <= t - t0 <= dur] + [0.0]))
        t += dt

    t_arr = np.array(t_list); s_arr = np.array(s_list); v_arr = np.array(v_list)
    a_lon = np.array(a_list)
    ye = np.array(yaw_extra); az = np.array(az_extra); hand = np.array(handling)
    n = len(t_arr)

    # heading along route with smoothed corners (turn radius ~ 8 m)
    grid = np.arange(0, total + 1.0, 1.0)
    leg_of = np.clip(np.searchsorted(s_nodes, grid, side="right") - 1, 0, len(headings) - 1)
    psi_grid = np.unwrap(headings[leg_of])
    w = 13
    psi_grid = np.convolve(np.pad(psi_grid, (w // 2, w // 2), mode="edge"), np.ones(w) / w, mode="valid")
    psi = np.interp(s_arr, grid, psi_grid)
    yaw_route = np.gradient(psi) * FS
    yaw_route = np.convolve(yaw_route, np.ones(9) / 9, mode="same")   # smooth steps from the 1 m heading grid
    yaw = yaw_route + ye
    psi_total = psi + np.cumsum(ye) * dt
    a_lat = v_arr * yaw

    # position (true) by integrating along the route polyline
    xy = np.stack([np.interp(s_arr, s_nodes, pts[:, 0]), np.interp(s_arr, s_nodes, pts[:, 1])], axis=1)

    # ---- sensor model -----------------------------------------------------------
    lean = np.arctan2(a_lat, G)
    roll_rate = np.gradient(lean) * FS
    f_hf = np.stack([a_lon, a_lat, G + az], axis=1)
    # pothole also gives a short longitudinal jolt
    f_hf[:, 0] += -0.15 * np.abs(az)
    cl, sl = np.cos(lean), np.sin(lean)
    # rotate heading frame -> bike frame (roll by lean about x)
    f_bike = np.stack([f_hf[:, 0], cl * f_hf[:, 1] - sl * f_hf[:, 2], sl * f_hf[:, 1] + cl * f_hf[:, 2]], axis=1)
    w_bike = np.stack([roll_rate, sl * yaw, cl * yaw], axis=1)

    mount = random_mount(rng)
    pert_axis = rng.normal(size=3)
    pert_angle = np.radians(rng.uniform(60, 120))
    acc = np.empty((n, 3)); gyr = np.empty((n, 3))
    hand_rate = np.gradient(hand) * FS * pert_angle
    ax_unit = pert_axis / np.linalg.norm(pert_axis)
    for i in range(n):
        R = mount if hand[i] == 0 else mount @ _rot(pert_axis, pert_angle * hand[i])
        acc[i] = R.T @ f_bike[i]
        gyr[i] = R.T @ w_bike[i] + ax_unit * hand_rate[i]
    # handling also shakes the phone
    shake = np.convolve(rng.normal(0, 3.0, (n,)), np.ones(5) / 5, mode="same")
    acc += (hand > 0)[:, None] * shake[:, None] * rng.normal(size=3) / np.sqrt(3)

    eng_f = rng.uniform(7, 11)
    eng_dir = rng.normal(size=3); eng_dir /= np.linalg.norm(eng_dir)
    acc += 0.4 * np.sin(2 * np.pi * eng_f * t_arr + rng.uniform(0, 6.28))[:, None] * eng_dir * (v_arr > 0.5)[:, None]
    acc += rng.normal(0, 0.45, acc.shape)
    gyr += rng.normal(0, 0.03, gyr.shape) + rng.normal(0, 0.01, 3)

    # GPS at 1 Hz
    t_gps = np.arange(0, t_arr[-1], 1.0)
    xy_g = np.stack([np.interp(t_gps, t_arr, xy[:, 0]), np.interp(t_gps, t_arr, xy[:, 1])], axis=1)
    xy_g += rng.normal(0, 3.0, xy_g.shape)
    spd_g = np.maximum(0, np.interp(t_gps, t_arr, v_arr) + rng.normal(0, 0.3, t_gps.shape))

    for lab in labels:
        i = min(int(lab["t"] * FS), n - 1)
        lab["x"], lab["y"] = float(xy[i, 0]), float(xy[i, 1])

    return Trip(t=t_arr, acc=acc, gyr=gyr, t_gps=t_gps, xy_gps=xy_g, spd_gps=spd_g,
                labels=labels, route=[s for s, _, _ in legs],
                truth=dict(v=v_arr, a_lon=a_lon, yaw=yaw, az=az, xy=xy, psi=psi_total))
