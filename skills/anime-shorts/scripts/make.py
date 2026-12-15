#!/usr/bin/env python3
"""Steps 3-5. Build clips from clips/*.json (run from the project folder).
    python3 make.py draft [NAME ...]   pieces -> gate -> fast drafts (Kawa only, no upscale) in parallel ->
                                       work/review/: framing sheet per clip (source frames + crop), contact sheet of
                                       the draft, caption text. Read all three before final.
    python3 make.py final [NAME ...]   gate again, then full renders one after another (upscale, Kawa + InFlight, .txt)
No NAME = every clip in clips/. "draft" rewrites pieces from beats (keep hand edits in beats/reframe/texts, not pieces).
"""
import glob, json, os, subprocess, sys

SK = os.path.dirname(os.path.abspath(__file__)); PY = sys.executable
mode = sys.argv[1] if len(sys.argv) > 1 else "draft"
names = sys.argv[2:] or sorted(os.path.basename(f)[:-5] for f in glob.glob("clips/*.json"))
files = [f"clips/{n}.json" for n in names]

def run(cmd, **kw): return subprocess.run(cmd, **kw)

# exact caption times: align every transcript line and clip `texts` line to the audio (cached, ~1 min the first time)
if mode in ("draft", "final"):
    r = run([PY, f"{SK}/align.py"], capture_output=True, text=True)
    print((r.stdout.strip().splitlines() or ["align.py FAILED: " + r.stderr[-300:]])[-1])
if mode == "draft":
    for f in files:
        r = run([PY, f"{SK}/scene2pieces.py", f], capture_output=True, text=True)
        print(os.path.basename(f), r.stdout.strip().replace("\n", " | "))
gate = run([PY, f"{SK}/check.py", *glob.glob("clips/*.json")], capture_output=True, text=True)
print(gate.stdout.strip())
errors = [l for l in gate.stdout.splitlines() if l.startswith("ERROR")]
if errors: sys.exit("fix the ERRORs above first")

if mode == "draft":
    os.makedirs("work/review", exist_ok=True)
    procs = []
    for n, f in zip(names, files):
        c = json.load(open(f)); c["variants"] = ["Kawa"]; c["upscale"] = False
        json.dump(c, open(f"drafts/{n}.json", "w"), ensure_ascii=False)
        procs.append(subprocess.Popen([PY, f"{SK}/edit.py", f"drafts/{n}.json"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True))
    for n, p in zip(names, procs):
        out = p.communicate()[0].strip().splitlines()
        print(out[-1] if out else n, "" if p.returncode == 0 else "  <- FAILED")
    for n, f in zip(names, files):
        run([PY, f"{SK}/framesheet.py", f, f"work/review/{n}_frames.png", "6"], capture_output=True)
        run(["ffmpeg", "-v", "error", "-y", "-i", f"out/{n}_Kawa.mp4", "-vf", "fps=1.5,scale=96:170,tile=30x3",
             "-frames:v", "1", f"work/review/{n}_sheet.png"])
        caps = [l.split("}")[-1].strip() for l in open(f"work/{n}/subs.ass") if l.startswith("Dialogue: 0,")]
        open(f"work/review/{n}_captions.txt", "w").write(" ".join(caps) + "\n")
        print(f"== {n}: {' '.join(caps)[:400]}")
    print("review: work/review/*_frames.png (crops), *_sheet.png (draft), *_captions.txt")
elif mode == "final":
    for f in files:
        r = run([PY, f"{SK}/edit.py", f], capture_output=True, text=True)
        print((r.stdout.strip().splitlines() or ["?"])[-1], "" if r.returncode == 0 else "  <- FAILED\n" + r.stderr[-500:])
    run(["bash", "-c", "ls -la out/*.mp4 out/*.txt | awk '{print $5, $9}'"])
else:
    sys.exit("usage: make.py draft|final [NAME ...]")
