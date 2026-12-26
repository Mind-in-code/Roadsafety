"""Build the PreSpot pitch deck (10 slides, 16:9) with python-pptx.

    python3 submission/src/build_deck.py
Writes submission/04_PreSpot_Pitch_Deck.pptx
"""
import json
import os

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
FIG = os.path.join(ROOT, "prespot", "outputs", "figures")
SHOTS = os.path.join(HERE, "shots")
R = json.load(open(os.path.join(ROOT, "prespot", "outputs", "results.json")))

INK = RGBColor(0x1D, 0x24, 0x33)
MUTED = RGBColor(0x5C, 0x64, 0x78)
ORANGE = RGBColor(0xE8, 0x59, 0x0C)
SOFT = RGBColor(0xFF, 0xF4, 0xEC)
LINE = RGBColor(0xDF, 0xE3, 0xEA)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
DARK = RGBColor(0x0F, 0x13, 0x1A)
TODO = RGBColor(0xB0, 0x7D, 0x00)
FONT = "Arial"

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
W, H = prs.slide_width, prs.slide_height
BLANK = prs.slide_layouts[6]

h2h, nh, det = R["head_to_head"], R["new_hazard"], R["detector"]
pc = lambda x: f"{round(x * 100)}%"


def tb(slide, x, y, w, h, text="", size=16, color=INK, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    tf.margin_left = tf.margin_right = Inches(0.05)
    tf.margin_top = tf.margin_bottom = Inches(0.03)
    tf.vertical_anchor = anchor
    lines = text if isinstance(text, list) else [text]
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        runs = line if isinstance(line, list) else [(line, {})] if isinstance(line, str) else [line]
        for item in runs:
            t, fmt = (item, {}) if isinstance(item, str) else item
            r = p.add_run()
            r.text = t
            f = r.font
            f.name = FONT
            f.size = Pt(fmt.get("size", size))
            f.bold = fmt.get("bold", bold)
            f.color.rgb = fmt.get("color", color)
        p.space_after = Pt(fmt.get("after", 6) if isinstance(runs[-1], tuple) else 6)
    return box


def bullets(slide, x, y, w, h, items, size=16, color=INK, gap=8):
    box = slide.shapes.add_textbox(x, y, w, h)
    tf = box.text_frame
    tf.word_wrap = True
    for i, it in enumerate(items):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        parts = it if isinstance(it, list) else [it]
        r = p.add_run(); r.text = "•  "; r.font.name = FONT; r.font.size = Pt(size); r.font.color.rgb = ORANGE; r.font.bold = True
        for part in parts:
            t, b = (part, False) if isinstance(part, str) else part
            r = p.add_run(); r.text = t; r.font.name = FONT; r.font.size = Pt(size); r.font.color.rgb = color; r.font.bold = b
        p.space_after = Pt(gap)
    return box


def rect(slide, x, y, w, h, fill=SOFT, line=None, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.08):
    s = slide.shapes.add_shape(shape, x, y, w, h)
    s.fill.solid(); s.fill.fore_color.rgb = fill
    if line:
        s.line.color.rgb = line; s.line.width = Pt(1)
    else:
        s.line.fill.background()
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    s.shadow.inherit = False
    return s


def header(slide, kicker, title, n):
    rect(slide, 0, 0, W, Inches(0.09), fill=ORANGE, shape=MSO_SHAPE.RECTANGLE)
    tb(slide, Inches(0.6), Inches(0.35), Inches(9), Inches(0.35), kicker.upper(), size=12, color=ORANGE, bold=True)
    tb(slide, Inches(0.6), Inches(0.68), Inches(12.1), Inches(0.9), title, size=30, bold=True)
    tb(slide, Inches(12.2), Inches(7.0), Inches(0.9), Inches(0.3), f"{n} / 10", size=10, color=MUTED, align=PP_ALIGN.RIGHT)
    tb(slide, Inches(0.6), Inches(7.0), Inches(4), Inches(0.3), "PreSpot", size=10, color=MUTED, bold=True)


def stat(slide, x, y, w, h, big, small, fill=SOFT, big_color=ORANGE, big_size=34):
    rect(slide, x, y, w, h, fill=fill)
    tb(slide, x + Inches(0.2), y + Inches(0.12), w - Inches(0.4), Inches(0.75), big, size=big_size, bold=True, color=big_color)
    tb(slide, x + Inches(0.2), y + Inches(0.85), w - Inches(0.4), h - Inches(0.9), small, size=13, color=INK)


def table(slide, x, y, w, rows, col_w, size=13, header_fill=INK, hl_col=None, row_h=0.42):
    shape = slide.shapes.add_table(len(rows), len(rows[0]), x, y, w, Inches(row_h * len(rows)))
    t = shape.table
    for j, cw in enumerate(col_w):
        t.columns[j].width = Inches(cw)
    for i, row in enumerate(rows):
        for j, val in enumerate(row):
            c = t.cell(i, j)
            c.text = ""
            p = c.text_frame.paragraphs[0]
            r = p.add_run(); r.text = str(val)
            r.font.name = FONT; r.font.size = Pt(size)
            c.margin_left = c.margin_right = Inches(0.08)
            c.margin_top = c.margin_bottom = Inches(0.04)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            if i == 0:
                c.fill.solid(); c.fill.fore_color.rgb = header_fill
                r.font.color.rgb = WHITE; r.font.bold = True
            else:
                c.fill.solid()
                c.fill.fore_color.rgb = SOFT if (hl_col is not None and j == hl_col) else WHITE
                r.font.color.rgb = INK
                r.font.bold = (hl_col is not None and j == hl_col)
    return t


def picture(slide, path, x, y, w=None, h=None):
    return slide.shapes.add_picture(path, x, y, width=w, height=h)


def notes(slide, text):
    slide.notes_slide.notes_text_frame.text = text


# ---------------------------------------------------------------- 1. title + hook
s = prs.slides.add_slide(BLANK)
rect(s, 0, 0, W, H, fill=DARK, shape=MSO_SHAPE.RECTANGLE)
picture(s, os.path.join(SHOTS, "map_d100.png"), Inches(6.4), Inches(0.9), w=Inches(6.6))
tb(s, Inches(0.7), Inches(1.0), Inches(5.8), Inches(1.0), [[("Pre", {"color": WHITE}), ("Spot", {"color": ORANGE})]], size=60, bold=True)
tb(s, Inches(0.7), Inches(2.1), Inches(5.6), Inches(1.2), "Black spots, found from near-misses, before anyone dies", size=24, color=WHITE)
tb(s, Inches(0.7), Inches(3.7), Inches(5.5), Inches(2.2),
   ["Today a road must kill or maim 5 people in 3 years before India fixes it.",
    [("PreSpot flags it in weeks, using the phones delivery riders already carry.", {"color": RGBColor(0xFF, 0xB3, 0x8A), "bold": True})]],
   size=17, color=RGBColor(0xC9, 0xCF, 0xDB))
tb(s, Inches(0.7), Inches(6.5), Inches(6), Inches(0.4), "Online Hackathon · ⟨team name⟩ · ⟨theme⟩", size=13, color=RGBColor(0x8B, 0x93, 0xA7))
notes(s, "Open with the problem in one sentence: India's black-spot rule needs 5 serious crashes or 10 deaths in 3 years. PreSpot finds the same roads in weeks from rider near-misses.")

# ---------------------------------------------------------------- 2. novelty
s = prs.slides.add_slide(BLANK)
header(s, "1 · Novelty", "Count the near-misses, not the bodies", 2)
table(s, Inches(0.6), Inches(1.75), Inches(12.1), [
    ["", "Today: MoRTH black spots", "Hard-braking research (US)", "PreSpot"],
    ["Signal", "Police crash reports", "Car drivers (Android Auto)", "Delivery riders' phones"],
    ["Time to flag a road", "3+ years, after deaths", "Months", "Days to weeks"],
    ["Who it covers", "Everyone, after the fact", "Cars", "Two-wheelers first (45% of deaths)"],
    ["Swerves", "No", "No (braking only)", "Yes: lean-aware yaw detection"],
    ["Newly dangerous roads", "Invisible for years", "Not addressed", "Change alarm on each road"],
    ["Fits government workflow", "Yes", "No", "Yes: pre-black-spot list, same 500 m stretches"],
], col_w=[2.6, 3.0, 3.0, 3.5], size=14, hl_col=3, row_h=0.5)
tb(s, Inches(0.6), Inches(5.55), Inches(12.1), Inches(1.2),
   [[("Why it matters: ", {"bold": True, "color": ORANGE}),
     ("MoRTH's own 2021 circular asks engineers to act on accident spots without waiting for them to become black spots. "
      "PreSpot gives them the data to do it, on two-wheeler routes, where 44.8% of India's road deaths happen.", {})]], size=16)
notes(s, "Novelty: rider phones as sensors, two-wheeler-specific detection (bikes lean, so we use yaw rate), a change alarm for newly dangerous roads, and output in MoRTH's own 500 m unit.")

# ---------------------------------------------------------------- 3. solution
s = prs.slides.add_slide(BLANK)
header(s, "2 · The solution", "From a rider's phone to an engineer's work order", 3)
steps = [("1  Sense", "Phone accelerometer, gyro, GPS inside the delivery app. Any mounting; phone handling ignored."),
         ("2  Detect", "Hard brake: < −0.3 g, confirmed by GPS. Swerve: S-shaped yaw. Pothole logged separately."),
         ("3  Map", "Each event placed on its road segment (~500 m, same unit as MoRTH)."),
         ("4  Rank", "Empirical-Bayes risk = near-miss rate × traffic. Confidence for each road."),
         ("5  Act", "Ranked hotspot map, change alarms, audit list for engineers.")]
x0, y0, bw, gap = Inches(0.6), Inches(1.75), Inches(2.3), Inches(0.155)
for i, (t, d) in enumerate(steps):
    x = x0 + i * (bw + gap)
    rect(s, x, y0, bw, Inches(1.9), fill=SOFT if i != 4 else ORANGE)
    tb(s, x + Inches(0.15), y0 + Inches(0.12), bw - Inches(0.3), Inches(0.45), t, size=17, bold=True, color=ORANGE if i != 4 else WHITE)
    tb(s, x + Inches(0.15), y0 + Inches(0.6), bw - Inches(0.3), Inches(1.3), d, size=12.5, color=INK if i != 4 else WHITE)
picture(s, os.path.join(SHOTS, "map_d100.png"), Inches(0.6), Inches(3.85), h=Inches(3.05))
bullets(s, Inches(6.25), Inches(3.9), Inches(6.5), Inches(3.0), [
    [("Who uses it: ", True), "city traffic police, municipal road-safety cells and District Road Safety Committees, via the dashboard."],
    [("Who senses: ", True), "delivery and bike-taxi riders. No new hardware, no action needed from them."],
    [("What they get: ", True), "the roads to audit first, with a confidence score, plus an alarm when a road suddenly turns dangerous (a diversion, a moved bus stop, a broken median)."],
], size=14.5, gap=8)
notes(s, "Walk the pipeline left to right. The screenshot is the real PoC dashboard: red halo = top 5% roads, circles = change alarms.")

# ---------------------------------------------------------------- 4. current stage
s = prs.slides.add_slide(BLANK)
header(s, "3 · Current stage", "Working proof of concept, tested end to end", 4)
picture(s, os.path.join(FIG, "detector_trace.png"), Inches(0.6), Inches(1.7), h=Inches(5.15))
stat(s, Inches(7.6), Inches(1.75), Inches(2.6), Inches(1.6), f"{pc(det['hard_brake']['recall'])} / {pc(det['hard_brake']['precision'])}", "hard-brake recall / precision on held-out raw phone data", big_size=28)
stat(s, Inches(10.35), Inches(1.75), Inches(2.4), Inches(1.6), f"{pc(det['swerve']['recall'])} / {pc(det['swerve']['precision'])}", "swerve recall / precision", big_size=28)
bullets(s, Inches(7.6), Inches(3.55), Inches(5.2), Inches(3.4), [
    [("Detector ", True), f"tested on {det['km']:.0f} km of simulated two-wheeler traces it was not tuned on: random phone mounting, lean, vibration, {det['handling_events']} phone pick-ups."],
    [("City engine: ", True), "risk ranking, confidence and change alarm; offline dashboard."],
    [("13 automated tests; ", True), "every number reproducible with one command (python3 run_demo.py)."],
    [("Field kit: ", True), "ESP32 robot car reports time-to-collision near-misses to a Raspberry Pi server; an Arduino beacon warns at flagged roads."],
    [("Not yet: ", True), "validation on real recorded rides and real crash data."],
], size=13.5, gap=6)
notes(s, "Stage = working PoC. Be honest that results are simulation-based; the next step is real rides and iRAD crash data.")

# ---------------------------------------------------------------- 5. impact
s = prs.slides.add_slide(BLANK)
header(s, "4 · Road safety impact", "1 week of rider data ≈ 3 years of crash records", 5)
picture(s, os.path.join(FIG, "head_to_head.png"), Inches(0.6), Inches(1.65), w=Inches(8.2))
stat(s, Inches(9.1), Inches(1.7), Inches(3.65), Inches(1.65), f"{nh['prespot_days']['median']:.0f} days", f"median time to flag a road that just became 2.5× more dangerous ({nh['prespot_by_class']['arterial']['median']:.0f} on arterials). MoRTH rule: > 6 years.", big_size=30)
stat(s, Inches(9.1), Inches(3.5), Inches(3.65), Inches(1.65), pc(h2h['morth_rule']['recall']['mean']), f"of truly dangerous roads found by today's rule after 3 years. PreSpot after 7 days: {pc(h2h['prespot_7d']['recall']['mean'])}", big_size=30)
tb(s, Inches(0.6), Inches(4.85), Inches(8.3), Inches(2.1), [
    [("Target: ", {"bold": True, "color": ORANGE}), ("fix dangerous roads years earlier. PreSpot's top 5% of roads hold about 28% of the next two years' serious crashes, "
      "so if fixes cut crashes on those roads by a quarter, about 7% of a zone's serious crashes are prevented.", {})],
    [("How we measure: ", {"bold": True, "color": ORANGE}), ("near-misses before and after each fix (weeks); serious crashes on treated vs matched roads from iRAD over 2 years; days from alarm to fix.", {})]], size=14)
tb(s, Inches(9.1), Inches(5.35), Inches(3.65), Inches(1.5), [
    [("Results from 40 simulated cities, ", {"bold": True}), ("each method scored against the known true risk. Full tables in the repository.", {})]], size=12, color=MUTED)
notes(s, "The key comparison: same 24-road budget, PreSpot in 7 days is about equal to 3 years of crash history; combined is best; the MoRTH rule flags only 4 roads.")

# ---------------------------------------------------------------- 6. where it fails
s = prs.slides.add_slide(BLANK)
header(s, "4 · Road safety impact (honest limits)", "Where PreSpot works, and where it does not", 6)
picture(s, os.path.join(FIG, "sensitivity.png"), Inches(1.15), Inches(1.6), w=Inches(11.0))
d15, d300 = R["sensitivity"]["density"]["15"], R["sensitivity"]["density"]["300"]
bullets(s, Inches(0.6), Inches(5.42), Inches(12.1), Inches(1.5), [
    [("Fails if near-misses stop tracking crashes ", True), "(mismatch σ > 0.5). The pilot measures this first, against iRAD crash records."],
    [("Quiet roads are slow: ", True), f"change alarms on collectors take a median of {nh['prespot_by_class']['collector']['median']:.0f} days. Adding bus and auto fleets helps."],
    [("Strongest where crash data is thin: ", True), f"{pc(d15['prespot_30d']['mean'])} vs {pc(d15['crash_history']['mean'])} of future serious crashes captured, which is the situation of most Indian districts."],
], size=13.5, gap=3)
notes(s, "Evaluators reward knowing where it fails. Three limits, and how the pilot addresses each.")

# ---------------------------------------------------------------- 7. feasibility
s = prs.slides.add_slide(BLANK)
header(s, "5 · Feasibility and adoption", "A ₹5–6 lakh pilot, with no new hardware", 7)
bullets(s, Inches(0.6), Inches(1.75), Inches(5.8), Inches(4.8), [
    [("User: ", True), "a city traffic police or municipal road-safety cell, or a Smart City SPV."],
    [("Data partner: ", True), "a delivery or bike-taxi platform runs the module in its rider app (consent, anonymised, aggregated). State buses and 108 ambulances are alternative fleets."],
    [("Plugs into: ", True), "District Road Safety Committees, MoRTH iRAD/e-DAR, existing black-spot funds."],
    [("Pilot: ", True), "one zone (about 200 km), 250 riders, 6 months. Audit 30 flagged + 30 random roads to validate."],
    [("Privacy: ", True), "only event location and time leave the phone; no rider identity reaches the city."],
], size=14.5, gap=9)
table(s, Inches(6.8), Inches(1.8), Inches(5.9), [
    ["Pilot item", "Rough cost"],
    ["Cloud hosting and dashboard", "₹1 lakh"],
    ["Rider incentive (₹100 per month; may be waived)", "₹1.5 lakh"],
    ["Road safety audits (60 roads)", "₹2 lakh"],
    ["App integration with partner", "₹0.5–1 lakh"],
    ["Total", "≈ ₹5–6 lakh"],
], col_w=[4.2, 1.7], size=14, row_h=0.5)
tb(s, Inches(6.8), Inches(5.1), Inches(5.9), Inches(1.6), "After the pilot: about ₹2–3 lakh a year per city for hosting. Fixes come from existing road-safety budgets, now spent earlier and on the right roads.", size=14, color=MUTED)
notes(s, "Costs are rough estimates. The point: no hardware, small software and audit cost, and it uses existing institutions.")

# ---------------------------------------------------------------- 8. scalability
s = prs.slides.add_slide(BLANK)
header(s, "6 · Scalability", "Every Indian city already has the sensor fleet", 8)
stat(s, Inches(0.6), Inches(1.8), Inches(3.9), Inches(1.75), "₹0", "hardware per sensor: riders' own phones. Cost grows with servers, not with roads.")
stat(s, Inches(4.7), Inches(1.8), Inches(3.9), Inches(1.75), "10 riders", "already give useful rankings on a 190 km network in our tests; 250 give fast change alarms.")
stat(s, Inches(8.8), Inches(1.8), Inches(3.9), Inches(1.75), "500 m", "segments, the same unit as MoRTH black spots, so lists merge into state and national systems.")
bullets(s, Inches(0.6), Inches(3.9), Inches(12.1), Inches(3.0), [
    [("Road → district: ", True), "one platform partner covers a whole city on day one. Delivery riders reach arterials, collectors and residential lanes."],
    [("District → state: ", True), "state transport buses and ambulances add highway and rural coverage, where crash data is thinnest and PreSpot gains most."],
    [("State → national: ", True), "an open scoring standard fed into iRAD/e-DAR gives MoRTH a national pre-black-spot list. The same code runs for any city given a road map (OpenStreetMap)."],
    [("Beyond near-misses: ", True), "the same phones already map potholes (98% recall in the PoC) for road-maintenance teams."],
], size=15, gap=9)
notes(s, "Scaling is a data-partnership problem, not a hardware problem.")

# ---------------------------------------------------------------- 9. team
s = prs.slides.add_slide(BLANK)
header(s, "7 · Team", "Who we are and what we built", 9)
for i in range(3):
    x = Inches(0.6) + i * Inches(4.1)
    rect(s, x, Inches(1.8), Inches(3.9), Inches(3.6), fill=SOFT)
    tb(s, x + Inches(0.25), Inches(2.0), Inches(3.4), Inches(0.5), "⟨Name⟩", size=22, bold=True)
    tb(s, x + Inches(0.25), Inches(2.55), Inches(3.4), Inches(0.4), "⟨Role · college / year⟩", size=14, color=MUTED)
    tb(s, x + Inches(0.25), Inches(3.1), Inches(3.4), Inches(2.0),
       ["Built: " + ["⟨detector and evaluation⟩", "⟨hardware field kit: ESP32 car, beacon⟩", "⟨dashboard, pitch, video⟩"][i], "Skills: ⟨…⟩"], size=14)
tb(s, Inches(0.6), Inches(5.7), Inches(12.1), Inches(1.0), "⟨Optional: mentors, advisors, or a contact at a traffic police unit or delivery platform⟩", size=14, color=TODO)
notes(s, "Fill in names, roles and who built what.")

# ---------------------------------------------------------------- 10. roadmap
s = prs.slides.add_slide(BLANK)
header(s, "8 · Roadmap", "Next steps and the support we need", 10)
phases = [("Month 0–1", "Real rides", "Record 50+ hours of real rides (team and volunteer riders); re-tune and validate the detector on labelled video."),
          ("Month 1–3", "Back-test", "Run PreSpot on one city's road network; compare its ranking with 3 years of iRAD/e-DAR crash records."),
          ("Month 3–9", "Pilot", "One zone, 250 riders with a platform partner; audit flagged vs random roads; fix the top roads."),
          ("Month 9–18", "Scale", "Measure the crash reduction on treated roads; extend to bus fleets and other cities; open standard for MoRTH.")]
for i, (when, what, d) in enumerate(phases):
    x = Inches(0.6) + i * Inches(3.08)
    rect(s, x, Inches(1.8), Inches(2.9), Inches(2.75), fill=SOFT if i else ORANGE)
    tb(s, x + Inches(0.18), Inches(1.92), Inches(2.6), Inches(0.35), when, size=12, bold=True, color=ORANGE if i else WHITE)
    tb(s, x + Inches(0.18), Inches(2.25), Inches(2.6), Inches(0.5), what, size=20, bold=True, color=INK if i else WHITE)
    tb(s, x + Inches(0.18), Inches(2.85), Inches(2.6), Inches(1.7), d, size=13, color=INK if i else WHITE)
tb(s, Inches(0.6), Inches(4.85), Inches(12.1), Inches(0.4), "SUPPORT WE NEED", size=12, bold=True, color=ORANGE)
bullets(s, Inches(0.6), Inches(5.2), Inches(12.1), Inches(1.7), [
    [("Data: ", True), "access to iRAD/e-DAR crash records for one city, to back-test the ranking."],
    [("A partner: ", True), "an introduction to a delivery, bike-taxi or state bus fleet for the pilot."],
    [("A user: ", True), "a traffic police or municipal road-safety cell willing to audit and fix the flagged roads."],
], size=15, gap=6)
notes(s, "Close with the ask: data, a fleet partner and a city user.")

out = os.path.join(ROOT, "submission", "04_PreSpot_Pitch_Deck.pptx")
prs.save(out)
print("wrote", out)
