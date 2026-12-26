"""Build a narrated DRAFT demo video (under 2 minutes) from the PoC dashboard.

    python3 submission/src/make_video.py

Needs: Google Chrome, ffmpeg, macOS `say` (voice "Aman", en_IN). Starts the
PreSpot server briefly to capture the live field-kit screen.
Writes submission/03_PreSpot_Demo_Video_DRAFT.mp4

This is a draft: replace the problem cards with footage of a real junction and
the field-kit card with footage of the robot car, and re-record the voice.
"""
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
POC = os.path.join(ROOT, "prespot")
WORK = os.path.join(HERE, "video", "build")
OUT = os.path.join(ROOT, "submission", "03_PreSpot_Demo_Video_DRAFT.mp4")
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
VOICE, RATE = "Aman", "168"
DASH = "file://" + urllib.parse.quote(os.path.join(POC, "outputs", "dashboard.html"))
CARD = "file://" + urllib.parse.quote(os.path.join(HERE, "video", "card.html"))
FIG = "file://" + urllib.parse.quote(os.path.join(POC, "outputs", "figures"))
R = json.load(open(os.path.join(POC, "outputs", "results.json")))
nh, det, h2h = R["new_hazard"], R["detector"], R["head_to_head"]


def shot(url, path, budget=2500):
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--window-size=1920,1080",
                    f"--virtual-time-budget={budget}", f"--screenshot={path}", url],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)


def card(path, **kw):
    shot(CARD + "#" + urllib.parse.urlencode(kw, quote_via=urllib.parse.quote), path, 1500)


def dash(path, **kw):
    shot(DASH + "#" + urllib.parse.urlencode(kw, quote_via=urllib.parse.quote), path)


def say(text, path):
    aiff = path.replace(".m4a", ".aiff")
    subprocess.run(["say", "-v", VOICE, "-r", RATE, "-o", aiff, text], check=True)
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", aiff, "-ar", "48000", "-ac", "2", "-c:a", "aac", path], check=True)
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def clip(frames, audio, dur, path, pad=0.6):
    """frames: list of image paths, spread evenly over the narration (+pad)."""
    total = dur + pad
    lst = path + ".txt"
    with open(lst, "w") as f:
        per = total / len(frames)
        for fr in frames:
            f.write(f"file '{fr}'\nduration {per:.4f}\n")
        f.write(f"file '{frames[-1]}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-i", audio,
                    "-filter_complex", f"[1:a]apad=pad_dur={pad}[a]", "-map", "0:v", "-map", "[a]",
                    "-vf", "scale=1920:1080,fps=30,format=yuv420p", "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                    "-c:a", "aac", "-t", f"{total:.3f}", path], check=True)
    return total


def main():
    shutil.rmtree(WORK, ignore_errors=True)
    os.makedirs(WORK)
    arterial = nh["prespot_by_class"]["arterial"]["median"]
    scenes = [
        dict(name="problem1", kind="card",
             card=dict(k="The problem", t="1,72,890 people died on India's roads in 2023",
                       s="44.8% of them were riding two-wheelers. 20.4% were walking.  (MoRTH, Road Accidents in India 2023)",
                       n="DRAFT: replace with 10 s of footage of a real, busy junction"),
             say="In 2023, India lost one lakh seventy-two thousand people on its roads. Nearly half of them were riding two-wheelers."),
        dict(name="problem2", kind="card",
             card=dict(k="Why it keeps happening",
                       t="A road becomes a black spot only after 5 serious crashes, or 10 deaths, in 3 years",
                       s="Only then does it qualify for an engineering fix."),
             say="Yet a road becomes an official black spot only after five serious crashes, or ten deaths, in three years. We wait for people to die before we fix the road."),
        dict(name="detect", kind="card",
             card=dict(k="Step 1 · Sense and detect", t="A delivery rider's phone detects hard brakes and swerves",
                       img=FIG + "/detector_trace.png"),
             say=f"PreSpot uses the phones that delivery riders already carry. From raw sensor data, with the phone mounted any way, it detects hard braking and swerves, and ignores the rider picking up the phone. "
                 f"On test rides it was never tuned on, it catches {round(det['hard_brake']['recall'] * 100)} percent of hard brakes and {round(det['swerve']['recall'] * 100)} percent of swerves, with almost no false alarms."),
        dict(name="build", kind="anim", days=list(range(1, 31)), view="prespot",
             cap="Day {day}: near-misses from 250 riders build the hotspot map",
             say="Every near-miss is placed on its road. Watch a city fill in over the first month. Within one week, PreSpot's top list holds as many of the truly dangerous roads as three years of crash records."),
        dict(name="morth", kind="dash", view="morth", day=30, cap="Today's black-spot rule, after 3 years of crashes: only 4 roads flagged",
             say="Today's black-spot rule, after three full years of crashes, has flagged just four roads."),
        dict(name="alarm", kind="anim", days=list(range(56, 101, 2)), view="prespot",
             cap="Day {day}: three roads turn dangerous on day 60. Change alarms fire",
             say="On day sixty, three roads suddenly turn dangerous: a metro diversion, a bus stop moved onto the road, a broken median. PreSpot's change alarm flags them within weeks, and sends them to engineers for review."),
        dict(name="live", kind="live",
             say="Our field kit shows the loop end to end. An E S P thirty-two robot car detects a near-miss by time to collision, brakes hard, and reports it to a Raspberry Pi. It appears on the live map within a second."),
        dict(name="impact", kind="card",
             card=dict(k="Impact", t=f"Dangerous roads flagged in weeks, not years", img=FIG + "/new_hazard.png"),
             say=f"Across forty simulated cities, one week of rider data finds dangerous roads as well as three years of crash records. And a road that turns dangerous is flagged in about a month, two weeks on main roads, instead of more than six years."),
        dict(name="close", kind="card",
             card=dict(k="What happens next", t="PreSpot: fix the black spot before anyone dies",
                       s="Next: validate on real rides and iRAD crash records, then pilot with a delivery fleet and a city traffic police unit."),
             say="Next, we validate on real rides and real crash records, then pilot with a delivery fleet and a city traffic police unit. PreSpot. Fix the black spot, before anyone dies."),
    ]

    server = None
    clips = []
    total = 0.0
    try:
        for i, sc in enumerate(scenes):
            base = os.path.join(WORK, f"{i:02d}_{sc['name']}")
            dur = say(sc["say"], base + ".m4a")
            frames = []
            if sc["kind"] == "card":
                card(base + ".png", **sc["card"]); frames = [base + ".png"]
            elif sc["kind"] == "dash":
                dash(base + ".png", view=sc["view"], day=sc["day"], cap=sc["cap"]); frames = [base + ".png"]
            elif sc["kind"] == "anim":
                for d in sc["days"]:
                    p = f"{base}_{d:03d}.png"
                    dash(p, view=sc["view"], day=d, cap=sc["cap"].replace("{day}", str(d)))
                    frames.append(p)
                frames += [frames[-1]] * 6        # hold the last frame
            elif sc["kind"] == "live":
                server = subprocess.Popen([sys.executable, "-m", "prespot.server", "--port", "8767"], cwd=POC,
                                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                time.sleep(1.2)
                for ttc, dist in ((0.82, 31), (1.12, 38)):
                    body = json.dumps(dict(device="car-1", type="hard_brake", ttc_s=ttc, dist_cm=dist,
                                           speed_cms=round(dist / ttc), min_dist_cm=dist - 14)).encode()
                    urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8767/api/event", data=body,
                                                                  headers={"Content-Type": "application/json"}), timeout=3)
                shot("http://127.0.0.1:8767/#tab=live", base + "_a.png", 4000)
                card(base + ".png", k="Field kit", t="Robot car → Raspberry Pi → live map",
                     img="file://" + urllib.parse.quote(base + "_a.png"), dark="1",
                     n="DRAFT: replace with footage of the ESP32 car braking for a cardboard pedestrian")
                frames = [base + ".png"]
            t = clip(frames, base + ".m4a", dur, base + ".mp4")
            clips.append(base + ".mp4")
            total += t
            print(f"{sc['name']:<10} {t:5.1f} s   (total {total:5.1f} s)", flush=True)
    finally:
        if server:
            server.terminate()
            live_log = os.path.join(POC, "outputs", "live_events.csv")
            if os.path.exists(live_log):
                os.remove(live_log)

    lst = os.path.join(WORK, "all.txt")
    with open(lst, "w") as f:
        for c in clips:
            f.write(f"file '{c}'\n")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", OUT], check=True)
    print(f"wrote {OUT}  ({total:.1f} s)")
    if total > 120:
        print("WARNING: longer than 2 minutes; shorten the narration")


if __name__ == "__main__":
    main()
