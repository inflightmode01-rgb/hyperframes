#!/usr/bin/env python3
"""Where is it actually quiet? Whisper stretches word ends into the silence after them, so a cut placed by word
timings alone can still clip a syllable. For each time t this prints the loudness around it and the quietest point.
Usage: python3 quiet.py src/ep.wav 378.95 460.6 [--win 0.35]
Prints a 20 ms RMS strip (▁ quiet … █ loud) for t±win and "best" = the quietest 60 ms centre inside the window.
"""
import subprocess, sys
import numpy as np

wav = sys.argv[1]; args = sys.argv[2:]
win = 0.35
if "--win" in args:
    i = args.index("--win"); win = float(args[i + 1]); del args[i:i + 2]
BARS = "▁▂▃▄▅▆▇█"
for a in args:
    t = float(a); t0 = max(0.0, t - win)
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t0:.3f}", "-t", f"{2 * win:.3f}", "-i", wav, "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32); hop = 320
    rms = np.array([np.sqrt((x[i:i + hop] ** 2).mean()) for i in range(0, len(x) - hop, hop)])
    if not len(rms): print(a, "no audio"); continue
    db = 20 * np.log10(rms + 1e-6)
    sm = np.convolve(db, np.ones(3) / 3, "same")
    k = int(np.argmin(sm)); best = t0 + (k + 0.5) * hop / 16000
    lo, hi = db.min(), max(db.max(), db.min() + 1)
    strip = "".join(BARS[int((d - lo) / (hi - lo) * 7.99)] for d in db)
    mark = int((t - t0) / (hop / 16000))
    print(f"{t:8.2f}  {strip[:mark]}|{strip[mark:]}  best {best:.2f} ({sm[k]:.0f} dB, at t {db[min(mark, len(db) - 1)]:.0f} dB)")
