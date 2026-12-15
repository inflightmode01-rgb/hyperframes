#!/usr/bin/env python3
"""Who says a line? Median pitch per span (female dub voices ~250-350 Hz, male ~100-160 Hz).
Usage: pitch.py src/ep.wav 668.6-670.8 689.3-690.4 ..."""
import subprocess, sys, numpy as np
wav = sys.argv[1]
for span in sys.argv[2:]:
    a, b = map(float, span.split("-"))
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", str(a), "-t", str(b - a), "-i", wav, "-f", "f32le", "-ac", "1", "-ar", "16000", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32); fs = 16000; out = []
    for i in range(0, len(x) - 1024, 320):
        fr = x[i:i + 1024] * np.hanning(1024)
        if np.sqrt((fr ** 2).mean()) < 0.02: continue
        ac = np.correlate(fr, fr, "full")[1023:]; lo, hi = fs // 400, fs // 70
        k = lo + np.argmax(ac[lo:hi])
        if ac[k] > 0.4 * ac[0]: out.append(fs / k)
    f0 = float(np.median(out)) if out else 0.0
    print(f"{span}: {f0:.0f} Hz ({len(out)} frames) -> {'female' if f0 > 220 else 'male' if f0 > 0 else '?'}")
