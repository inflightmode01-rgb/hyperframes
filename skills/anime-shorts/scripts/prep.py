#!/usr/bin/env python3
"""Step 1. Prepare an episode in one command (run from an empty project folder):
    python3 prep.py part1.mp4 part2.mp4 ...      (parts in order; one file is fine)
Makes src/ep.mp4 + src/ep.wav, then in parallel: the transcript (src/ep_asr.json, ~1 min per minute of video on 4 CPU)
and VAD -> shots -> framing (work/vad.json, work/shots.json, work/framing.json, work/motion.npy). Steps already done
are skipped, so re-running after a crash continues. Prints the transcript as "seconds text" when done.
"""
import os, subprocess, sys

SK = os.path.dirname(os.path.abspath(__file__))
for d in ("src", "work", "clips", "out", "drafts"): os.makedirs(d, exist_ok=True)

def run(cmd, **kw): subprocess.run(cmd, check=True, **kw)

if not os.path.exists("src/ep.mp4"):
    parts = [os.path.abspath(p) for p in sys.argv[1:]]
    if not parts: sys.exit("usage: prep.py part1.mp4 [part2.mp4 ...]")
    open("work/list.txt", "w").write("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "work/list.txt", "-c", "copy", "src/ep.mp4"])
if not os.path.exists("src/ep.wav"):
    run(["ffmpeg", "-v", "error", "-y", "-i", "src/ep.mp4", "-ac", "1", "-ar", "16000", "src/ep.wav"])

jobs = []
if not os.path.exists("src/ep_asr.json"):
    jobs.append(subprocess.Popen([sys.executable, f"{SK}/asr.py", "src/ep.wav", "src/ep_asr.json", "large-v3-turbo", "ru"],
                                 stderr=open("work/asr.log", "w")))
if not os.path.exists("work/framing.json"):
    script = (f"[ -f work/vad.json ] || {sys.executable} {SK}/vad.py src/ep.wav; "
              f"[ -f work/shots.json ] || /root/cv4/bin/python {SK}/shots.py; {sys.executable} {SK}/analyze.py")
    jobs.append(subprocess.Popen(["bash", "-c", script], stdout=open("work/analysis.log", "w"), stderr=subprocess.STDOUT))
for j in jobs: j.wait()
bad = [j.args for j in jobs if j.returncode]
if bad: sys.exit(f"failed: {bad} (see work/asr.log, work/analysis.log)")
run([sys.executable, "-c", "import json\nfor s in json.load(open('src/ep_asr.json')): print(int(s['s']), s['t'].strip()[:110])"])
print("ready: src/ep_asr.json, work/vad.json, work/shots.json, work/framing.json")
