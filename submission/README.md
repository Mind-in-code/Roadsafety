# PreSpot: hackathon submission pack

**PreSpot** finds road black spots from the near-misses (hard brakes and swerves) picked
up by delivery riders' phones. It ranks dangerous roads within weeks, where India's current
rule waits for at least 3 years of serious crashes or deaths.

| Card | File | Status |
|------|------|--------|
| 01 Idea submission (required) | `01_PreSpot_Idea_Submission.pdf` | Ready. Covers all 8 points in 3 pages. **Fill in the placeholders below.** |
| 02 PoC (optional) | `02_PreSpot_PoC.zip` | Ready. Code, tests, results, dashboard and hardware firmware. The README covers all 8 required sections. |
| 03 Demo video (optional) | `03_PreSpot_Demo_Video_DRAFT.mp4` and `03_Demo_Video_Script.md` | A narrated draft, 1:53. Upload it as it is, or improve it first using the script. |
| 04 Pitch deck (optional) | `04_PreSpot_Pitch_Deck.pptx` | Ready. 10 slides, starting with novelty. **Fill in the team slide.** |

## Before you submit: fill these in

Each placeholder appears as gold ⟨angle-bracket⟩ text.

| What | Where |
|------|-------|
| **Theme**: the brief mentions three themes but does not name them; use the exact wording from the hackathon page | `src/idea.html` (point 1); `src/build_deck.py` (title slide); `prespot/README.md` (line 17) |
| **Team name** | `src/idea.html` (header); `src/build_deck.py` (title slide) |
| **Team members, roles and what each person built** | `src/build_deck.py` (team slide); `prespot/README.md` (*Team*) |
| **Drive links** for the video, deck and idea PDF | `prespot/README.md` (*Demo and pitch links*) |
| *Optional, recommended:* one real field observation, such as a photo and a 10-minute near-miss count at a local junction | `src/idea.html` (point 7, Evidence) |
| *Optional:* real footage for the two DRAFT video scenes | see `03_Demo_Video_Script.md` |

### Rebuild after editing

```bash
# Idea PDF (3 pages; needs Google Chrome)
"/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" --headless --no-pdf-header-footer \
  --print-to-pdf=01_PreSpot_Idea_Submission.pdf "file://$PWD/src/idea.html"

# Pitch deck (pip install python-pptx)
python3 src/build_deck.py

# PoC zip (after editing prespot/README.md), run from the parent folder
cd .. && rm -f submission/02_PreSpot_PoC.zip && zip -rq submission/02_PreSpot_PoC.zip prespot \
  -x '*/__pycache__/*' '*.pyc' '*/live_events.csv' '*.DS_Store'

# Demo video (macOS; needs ffmpeg and Chrome)
python3 src/make_video.py
```

The deck is PowerPoint only, which the brief accepts. To make a PDF as well, open it in
PowerPoint or Keynote and export.

## Upload steps

1. Upload the video, and optionally the deck and idea PDF, to Google Drive. Set each to
   **Anyone with the link: Viewer**. Open each link in a private browser window to check.
2. Paste the links into `prespot/README.md`, then rebuild the zip.
3. Submit card 01 (PDF), card 02 (ZIP), card 03 (Drive link) and card 04 (PPTX) on the form.

## Be ready for these judge questions

- **"Is this real data?"** No. Every result comes from a simulation: a synthetic city of
  485 road segments, simulated phone sensor data, and simulated crashes calibrated to
  Indian rates. The detector was tested on 60 held-out simulated trips that it was never
  tuned on. The idea PDF, deck and README all say this. Next step: validate on real rides
  and iRAD crash records.
- **"When does it fail?"** It falls behind crash history when near-misses are only weakly
  linked to crash risk (noise σ above about 0.5). Quiet side roads take months to flag.
  The *Honest limits* slide covers this.
- **"Does the hardware work?"** The server, dashboard and live feed are tested. The ESP32
  and Arduino firmware **has not yet been flashed onto your boards**, so test it before the
  demo (`prespot/hardware/README.md`).
- **Sources:** MoRTH *Road Accidents in India 2023*; the MoRTH black-spot definition and
  its 2021 circular (compendium no. 606.10, 09.09.2021) on acting on accident spots
  *without waiting* for them to become black spots; arXiv 2601.06327 (hard braking as a
  leading indicator of crash risk) and arXiv 2202.01934 (hard-braking detection from phones
  at scale). Links are in `prespot/README.md` under *Sources*.

## Folder contents

- `src/`: sources for every file in this folder (idea HTML, deck builder, video builder,
  dashboard screenshots).
- `../prespot/`: the PoC repository (the same content as the zip).
