# PreSpot demo video: script and shot list

The hackathon limit is **2 minutes**, uploaded to Google Drive. The suggested split is
**20 s problem, 70 s solution working, 30 s impact**.

`03_PreSpot_Demo_Video_DRAFT.mp4` (1:53) is a complete narrated draft. It was built
automatically from the working dashboard by `src/make_video.py`, using a synthetic voice.
It can be submitted as it is. It will score better if you:

1. Re-record the narration in a team member's own voice. Keep the same words and pace,
   about 150 words a minute.
2. Replace the two scenes marked **DRAFT** with real footage (see below).
3. Keep the screen-recorded dashboard scenes as they are. They show the real PoC running.

To rebuild the draft after changing any numbers, run
`cd ../prespot && python3 run_demo.py`, then `python3 ../submission/src/make_video.py`.
Rebuilding needs macOS (`say`), ffmpeg and Google Chrome.

---

## Problem (0:00–0:18)

| # | Time | On screen | Narration |
|---|------|-----------|-----------|
| 1 | 0:00–0:08 | **DRAFT. Replace with:** 8–10 s of a busy junction filmed from the footpath, with two-wheelers weaving and a pedestrian crossing. Keep the caption *"1,72,890 people died on India's roads in 2023"* as an overlay. | "In 2023, India lost one lakh seventy-two thousand people on its roads. Nearly half of them were riding two-wheelers." |
| 2 | 0:08–0:18 | Title card: *a road becomes a black spot only after 5 serious crashes, or 10 deaths, in 3 years*. | "Yet a road becomes an official black spot only after five serious crashes, or ten deaths, in three years. We wait for people to die before we fix the road." |

## Solution working (0:18–1:26)

| # | Time | On screen | Narration |
|---|------|-----------|-----------|
| 3 | 0:18–0:40 | The detector trace figure (`prespot/outputs/figures/detector_trace.png`). *Optional:* 3 s of a phone in a handlebar mount on a scooter. | "PreSpot uses the phones that delivery riders already carry. From raw sensor data, with the phone mounted any way, it detects hard braking and swerves, and ignores the rider picking up the phone. On test rides it was never tuned on, it catches 89 percent of hard brakes and 98 percent of swerves, with almost no false alarms." |
| 4 | 0:40–0:52 | Dashboard, *PreSpot* view, days 1 to 30 playing. The hotspot map fills in. | "Every near-miss is placed on its road. Watch a city fill in over the first month. Within one week, PreSpot's top list holds as many of the truly dangerous roads as three years of crash records." |
| 5 | 0:52–0:58 | Dashboard, *MoRTH rule* view: only 4 roads flagged. | "Today's black-spot rule, after three full years of crashes, has flagged just four roads." |
| 6 | 0:58–1:12 | Dashboard, days 56 to 100. Change alarms appear in the side panel. | "On day sixty, three roads suddenly turn dangerous: a metro diversion, a bus stop moved onto the road, a broken median. PreSpot's change alarm flags them within weeks, and sends them to engineers for review." |
| 7 | 1:12–1:26 | **DRAFT. Replace with:** split screen. On the left, the ESP32 robot car drives at a cardboard pedestrian and brakes hard (film with a phone, 5–6 s). On the right, the dashboard *Live field kit* tab, where the event appears. | "Our field kit shows the loop end to end. An ESP32 robot car detects a near-miss by time to collision, brakes hard, and reports it to a Raspberry Pi. It appears on the live map within a second." |

## Impact (1:26–1:53)

| # | Time | On screen | Narration |
|---|------|-----------|-----------|
| 8 | 1:26–1:41 | Time-to-flag chart (`new_hazard.png`). | "Across forty simulated cities, one week of rider data finds dangerous roads as well as three years of crash records. And a road that turns dangerous is flagged in about a month, two weeks on main roads, instead of more than six years." |
| 9 | 1:41–1:53 | Closing card with the team name. | "Next, we validate on real rides and real crash records, then pilot with a delivery fleet and a city traffic police unit. PreSpot. Fix the black spot, before anyone dies." |

---

## Filming the robot-car shot (scene 7)

1. Start the server on the Raspberry Pi (or a laptop): `python3 -m prespot.server` (from the `prespot/` folder).
   Open `http://<pi-ip>:8000/#tab=live` on a laptop screen.
2. Put the car about 1.5 m from a cardboard cut-out on a smooth floor. Film from low and
   to the side, so the braking is visible.
3. Switch the car on. It drives, sees the obstacle, brakes hard and blinks its LED.
   The laptop shows a new **hard_brake** row and a dot on the map.
4. If the hardware is not ready, run `python3 tools/fake_car.py` instead and film only the
   screen. Do not call it the real car in the narration.

The hardware firmware has **not yet been tested on the real boards**. Test it first. See
`prespot/hardware/README.md` for wiring and tuning.

## Honesty notes for the narration

- Every result in the video comes from **simulation**: a synthetic city and simulated
  sensor data. The draft says "simulated cities" and "test rides". If you shorten the
  narration, keep that wording, because judges will ask.
- The three hazard types in scene 6 are examples of what the simulation models. They are
  not real incidents.

## Uploading

1. Export as MP4 (1080p). Check that it is **under 2:00**.
2. Upload it to Google Drive. Set sharing to **Anyone with the link: Viewer**.
3. Paste the link into the submission form and into `prespot/README.md`
   (section *Demo and pitch links*).
