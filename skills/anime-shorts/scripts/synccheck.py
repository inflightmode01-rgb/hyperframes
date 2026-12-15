#!/usr/bin/env python3
"""Are the burnt captions on the voice? Measured on the rendered file, not on the source.

    python3 synccheck.py NAME [VAR]     # run from the project folder; out/NAME_VAR.mp4 (VAR default Kawa) + work/NAME/subs.ass

Every caption's words are force-aligned (align.py) to the clip's own audio within ±1 s of the caption, and the caption
onset is compared with where the voice says them. Prints the median offset and every caption more than 0.2 s early or
late. Negative = caption before the voice.
"""
import os, re, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import align as A

name = sys.argv[1]; var = sys.argv[2] if len(sys.argv) > 2 else "Kawa"
ass = f"work/{name}/subs.ass" if var == "Kawa" else f"work/{name}/subs_{var}.ass"
wav = A.load_wav(f"out/{name}_{var}.mp4"); end = len(wav) / A.SR
speed = 1.0
if var != "Kawa":
    from common import load_clip
    speed = load_clip(f"clips/{name}.json")["uniq"]["speed"]

def sec(t): h, m, s = t.split(":"); return int(h) * 3600 + int(m) * 60 + float(s)

caps = []
for line in open(ass):
    if not line.startswith("Dialogue: 0,"): continue
    f = line.split(",", 9); txt = re.sub(r"\{[^}]*\}", "", f[9]).strip()
    caps.append((sec(f[1]) / speed, txt))
offs, bad = [], []
for t, txt in caps:
    words = [w for w in txt.split() if A.spoken(w)]
    if not words: continue
    al = A.align(wav, max(0.0, t - 1.0), min(end, t + 1.0), words)
    if not al or al[0][3] < 0.3: continue   # the model does not hear it (music, shout): no verdict
    d = t - al[0][0]; offs.append(d)
    if abs(d) > 0.2: bad.append(f"{t:6.2f}s «{txt}» {d:+.2f}")
if not offs: sys.exit("no caption could be checked")
o = np.array(offs)
print(f"{name}_{var}: {len(o)} captions checked, median {np.median(o):+.2f}s, within 0.15 s: {np.mean(abs(o) <= 0.15):.0%}, "
      f"off > 0.2 s: {len(bad)}")
for b in bad: print("  ", b)
