# PreSpot: black spots found from near-misses, before anyone dies

PreSpot turns the phones that delivery riders already carry into a road-safety sensor network. It detects **hard braking and swerving** from the phone's motion sensors, places each event on the road where it happened, and ranks road segments by risk. Engineers get a list of dangerous roads within **weeks**, instead of waiting **three years** for enough people to be killed or maimed for a road to qualify as an official black spot.

This repository is the proof of concept: a near-miss detector for raw phone data, a city-scale risk-ranking engine, an evaluation against India's current black-spot method, an offline dashboard, and a hardware field kit (ESP32 robot car, Raspberry Pi server, Arduino roadside beacon).

```bash
python3 run_demo.py                              # about 15 s; writes outputs/
open outputs/dashboard.html                      # or double-click it
python3 -m unittest discover -s tests -v         # 13 tests
```

---

## 1. Theme and problem

**Theme:** ⟨TODO: name the hackathon theme this fits, e.g. "Safer roads / road infrastructure" or "Data and technology for road safety"⟩

**Problem.** India lost **1,72,890 people** in **4,80,583 road crashes** in 2023, and 4,62,825 more were injured (MoRTH, *Road Accidents in India 2023*). Two-wheeler riders were **44.8%** of the dead and pedestrians **20.4%**. Engineering fixes go to *black spots*. MoRTH defines a black spot as a stretch of about 500 m with **five fatal or grievous-injury crashes, or ten deaths, in three calendar years**. So a road must kill or maim people for years before it qualifies for a fix. MoRTH's own 2021 circular asks engineers to act on accident-prone spots *without waiting for them to become black spots*, but gives them no data to do it with. Most city roads see only zero to two reported crashes in three years, so crash counts cannot tell a dangerous road from an unlucky one.

## 2. Solution overview

| Who | What they get |
|---|---|
| **Delivery and bike-taxi riders** (the sensors) | Run the PreSpot module inside their existing delivery app. No extra hardware, no action needed. Later: alerts before known hotspots. |
| **City traffic engineers, traffic police, District Road Safety Committees** (the users) | A ranked hotspot list and map, refreshed daily, with a confidence score per road. A **change alarm** fires when a road's near-misses suddenly jump (new diversion, moved bus stop, broken median). |
| **MoRTH / state PWD** | A "pre-black-spot" list to fund *before* the deaths, as the 2021 circular asks. It also feeds the iRAD/e-DAR crash databases. |

## 3. How it works

```
 rider phone (25 Hz accel + gyro, 1 Hz GPS)
        │  prespot/detect.py
        ▼
 1. gravity estimate ─► phone-handling mask ─► forward axis fitted to GPS speed ─► yaw rate
 2. events: hard brake (< −3 m/s² for ≥ 0.4 s, GPS speed drop ≥ 2 m/s)
            swerve (opposite yaw peaks within 2.2 s, net heading change < 25°)
            pothole (vertical jolt, logged separately as a surface defect)
        │  map-match to the nearest road segment (network.nearest_segment)
        ▼
 3. per segment: near-misses y, fleet passes n          prespot/scoring.py
    empirical-Bayes rate = (y + α) / (n + β)   (prior fitted per road class)
    risk score = rate × daily traffic volume  (expected near-misses/day, all users)
    confidence = P(segment is truly top 5%)   (Monte Carlo over the posterior)
        │
        ├─► ranked hotspot list + map                     outputs/dashboard.html
        └─► change alarm: Poisson CUSUM on each segment   evaluate.cusum_alarms
```

Design choices that matter:

- **Any phone mounting.** Riders keep phones in holders, pockets or bags. Gravity comes from a 20 s average of the accelerometer, and the phone's forward axis is found by fitting the horizontal acceleration to the change in GPS speed. Picking up the phone is detected (sideways tilt that riding can't explain) and ignored.
- **Built for two-wheelers.** A motorbike leans into turns, so a phone fixed to it feels almost no sideways force. Swerves are therefore detected from **yaw rate** (gyroscope), not lateral acceleration, and ordinary turns are told apart by their large net heading change.
- **Fair to quiet roads.** A road with 3 near-misses in 200 passes is not "riskier" than one with 300 in 30,000. Empirical-Bayes shrinkage, the same idea used for crash data in the Highway Safety Manual, pulls low-data roads toward their class average.
- **Risk to everyone, not to riders.** Riders are only the sensors. The score multiplies the per-pass near-miss rate by the road's total traffic, because crash frequency scales with exposure.

Code map:

| File | Purpose |
|---|---|
| `prespot/detect.py` | near-miss detector for raw phone data; CLI: `python3 -m prespot.detect trip.csv` |
| `prespot/scoring.py` | empirical-Bayes risk score, top-k confidence, MoRTH black-spot rule |
| `prespot/network.py` | synthetic city: street grid, traffic, hidden risk per segment |
| `prespot/imu_sim.py` | raw two-wheeler sensor traces with labelled events (detector test data) |
| `prespot/simulate.py` | crash history and fleet near-misses at city scale |
| `prespot/evaluate.py` | experiments E0–E3 and the CUSUM change alarm |
| `prespot/server.py` | field server for the hardware kit and the live dashboard |
| `run_demo.py` | runs everything; writes `outputs/` |
| `hardware/` | ESP32 car and Arduino beacon firmware, wiring, parts list |

## 4. Setup and run

Requirements: Python 3.9 or newer, `numpy`, `matplotlib`. Works offline.

```bash
cd prespot
python3 -m pip install -r requirements.txt
python3 run_demo.py            # full run, about 15 s  (--quick for about 4 s)
```

Outputs (`outputs/`):

| File | What |
|---|---|
| `dashboard.html` | interactive map: day slider (press ▶), four views (PreSpot, crash history, MoRTH, truth), hotspot list, road drill-down, change alarms, evidence tab |
| `results.md`, `results.json` | every number in section 6 |
| `figures/*.png` | charts used in this README and the pitch deck |
| `sample_trip.csv` | a simulated ride in the detector's CSV format |

Run the detector on a ride (your own phone recording, exported to this CSV layout):

```bash
python3 -m prespot.detect outputs/sample_trip.csv --out events.csv
# columns: t,ax,ay,az,gx,gy,gz,lat,lon,speed  (m/s², rad/s; lat/lon/speed only on GPS rows)
```

Live hardware demo (see `hardware/README.md` for wiring):

```bash
python3 -m prespot.server                        # on the Raspberry Pi or a laptop
python3 tools/fake_car.py                         # test without hardware
# then flash hardware/car_esp32 and hardware/beacon_arduino
```

Tests: `python3 -m unittest discover -s tests -v` (13 tests: detector accuracy, turn handling, CLI, scoring, MoRTH rule, reproducibility, change alarm, server).

## 5. Data or components

**No public dataset pairs near-miss events with crashes on Indian roads**, which is precisely the gap PreSpot fills. The PoC therefore uses a transparent simulation in which the true risk of every road is known, so each method can be scored against the truth.

- **City:** a 20 × 14 street grid, 485 segments, about 190 km. Segment median length is about 385 m (93% fit MoRTH's 500 m stretch). Roads are arterial, collector or local, with traffic of 800–35,000 vehicles a day.
- **Hidden risk** per segment = road class × audit-type hazards (unsignalised junction ×1.9, school or market ×1.6, bus stop on carriageway ×1.4, no median ×1.3, poor lighting ×1.35, sharp curve or ramp ×1.8) × unexplained variation (lognormal, σ = 0.3).
- **Crashes:** Poisson, proportional to risk × traffic. 60 serious crashes a year on the network, about 0.7 reported crashes of any severity per road-km a year; 45% of reported crashes are serious. Crash data density is varied from 15 to 300 a year in E2.
- **Near-misses:** each fleet pass produces near-misses at a rate proportional to the same risk, times a **mismatch factor** (lognormal, σ = 0.5 by default, varied 0–2 in E2). This is because near-misses and crashes are correlated but not identical (see Evidence). The network average is 0.003 near-misses per segment pass.
- **Fleet:** 250 delivery riders × 90 km a day, spread over roads in proportion to traffic.
- **Detector in the city model:** each true near-miss is kept with the recall measured on raw traces (E0), plus false events at 0.01 per km (floor; measured 0.005).
- **Raw sensor traces (E0):** a two-wheeler with lean in turns, a random phone mounting (tilt up to 60°), engine vibration, sensor noise, gyro bias and 1 Hz GPS with 3 m error. Labelled hard brakes (3.5–6.5 m/s²), swerves (3–5 m/s² lateral), potholes, and phone-handling episodes that must be ignored. The detector was tuned on seed 1 and is reported on a separate held-out set (seed 2024).

**Hardware components:** see the parts table in `hardware/README.md`. The kit costs about ₹2,300, almost all of it parts the team already owns. In deployment the sensor is the rider's own phone, at no hardware cost.

## 6. Results

All numbers come from `python3 run_demo.py` (`outputs/results.md`). They are means over repeated simulated cities, with 95% intervals.

**E0. Detector on held-out raw phone data** (60 trips, 421 km, 17.7 h, 140 phone-handling episodes):

| Event | Precision | Recall |
|---|---|---|
| Hard brake | 1.00 | 0.89 |
| Swerve | 0.99 | 0.98 |
| Pothole | 0.99 | 0.98 |

False near-misses: 0.005 per km. Events land on the correct segment 100% of the time.

**E1. Which roads get flagged** (40 cities; the truth is the most dangerous 5% of roads, 24 segments):

![head to head](outputs/figures/head_to_head.png)

| Method | Data needed | Roads flagged | Truly most dangerous roads found |
|---|---|---|---|
| MoRTH black-spot rule | 3 years of crashes | 4 | **13%** |
| Crash-history ranking | 3 years of crashes | 24 | 62% |
| **PreSpot** | **7 days** of rider data | 24 | **60%** |
| PreSpot | 90 days | 24 | 64% |
| **PreSpot + crash history** | 30 days + 3 years | 24 | **70%** |
| Busiest roads | traffic counts | 24 | 46% |

**One week of rider data does what three years of crash records do.** Combining both beats either one alone. The MoRTH rule finds only 13% of the truly dangerous roads, because in three years almost no road reaches five serious crashes.

**E3. A road that just became 2.5× more dangerous** (180 roads):

![new hazard](outputs/figures/new_hazard.png)

PreSpot's change alarm flags it in a median of **32 days**, or **15 days on arterials**. The MoRTH rule takes **over 6 years** and misses 71% of such roads entirely in that time. False alarms: 2.9% of unchanged roads in 6 months, each triggering a desk review of that road's near-miss map. The threshold trades speed against false alarms (table in `results.md`).

**E2. Where it fails:**

![sensitivity](outputs/figures/sensitivity.png)

- **Near-misses must track crashes.** If the mismatch between near-miss and crash risk grows beyond σ ≈ 0.5, crash history ranks roads better than PreSpot. The real-world mismatch is unknown for Indian roads. The first pilot must measure it, by comparing PreSpot's ranking with iRAD crash records.
- **Quiet roads are slow.** Change alarms on collector roads take a median of 116 days, and 47% are not flagged within 6 months, because the fleet passes them rarely. More riders, or adding bus and auto-rickshaw fleets, fixes this.
- **Biggest gain where crash data is thin.** With 15 serious crashes a year on the network, PreSpot captures 30% of the next two years' serious crashes on its top-5% list against 23% for crash history. With dense crash data (300 a year), crash history is slightly better (33% vs 29%).
- **Detector limits.** Very hard brakes that 1 Hz GPS cannot follow, and trips where the phone's forward axis fits poorly, cause most of the 11% of missed hard brakes. Phones loose in a bag are untested.

**Honest status:** everything above is simulation. Detector thresholds are set from the literature and simulated physics, **not yet validated on real phone recordings**. Next steps are to record real rides (step 1 of the roadmap) and to compare against iRAD crash data.

## 7. Demo and pitch links

- Demo video (2 min): ⟨TODO: Google Drive link⟩
- Pitch deck: ⟨TODO: Google Drive link⟩
- Idea submission: ⟨TODO: Google Drive link⟩

## 8. Team

| Name | Role | Built |
|---|---|---|
| ⟨TODO⟩ | ⟨TODO⟩ | ⟨e.g. detector and evaluation⟩ |
| ⟨TODO⟩ | ⟨TODO⟩ | ⟨e.g. hardware field kit⟩ |
| ⟨TODO⟩ | ⟨TODO⟩ | ⟨e.g. dashboard, pitch, video⟩ |

---

### Evidence and sources

- MoRTH, *Road Accidents in India 2023*: 4,80,583 crashes, 1,72,890 deaths, 4,62,825 injured; two-wheelers 44.8% and pedestrians 20.4% of deaths. https://morth.nic.in/sites/default/files/Road-Accident-in-India-2023-Publications.pdf
- MoRTH black-spot definition (about 500 m; 5 fatal/grievous crashes or 10 deaths in 3 calendar years), and the 2021 circular on advance action for accident spots without waiting for them to become black spots: https://morth.gov.in/sites/default/files/comprehensive_compendium_circular/606.10-09.09.2021%20%20advance%20action%20for%20removal%20of%20accident%20spots%20on%20NHs%20as%20per%20Police%20reports%20without%20waiting%20for%20converting%20them%20into%20black%20spots%20after%20a%20%281%29.pdf
- Li et al. (2026), *From Lagging to Leading: Validating Hard Braking Events as High-Density Indicators of Segment Crash Risk*: road segments with more hard braking have higher crash rates, across road types (California and Virginia). https://arxiv.org/abs/2601.06327
- Google Research (2022), *Smartphone-based Hard-braking Event Detection at Scale for Road Safety Services*: hard braking detected from phones correlates strongly with crashes. https://arxiv.org/abs/2202.01934
- AASHTO *Highway Safety Manual*: empirical-Bayes method for network screening (the statistical basis of `scoring.py`).

### What is new compared with today

| | Today (MoRTH black spots) | Hard-braking research (US) | PreSpot |
|---|---|---|---|
| Data | police crash reports | cars, Android Auto | delivery riders' phones |
| Time to flag | 3+ years, after deaths | months | **days to weeks** |
| Road users | all | car drivers | **two-wheelers first** (45% of deaths) |
| Swerves | no | no (braking only) | **yes, lean-aware yaw detection** |
| New hazards | no | no | **change alarm per road** |
| Fits the MoRTH workflow | yes | no | **yes: a pre-black-spot list for the same 500 m stretches** |
