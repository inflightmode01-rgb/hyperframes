#!/usr/bin/env python3
"""Turn ONE continuous scene into pieces: keep everything, remove only empty pauses.
A gap is cut when it has no speech (words padded by `pad` s) AND little motion, and is longer than `gap_min`;
`keep` s are kept on both sides of a cut gap (reactions breathe). Silent action (hits, magic) is never cut.
Usage: scene2pieces.py clips/NAME.json
Clip keys: scene [S,E] or beats [[S,E],...] (chronological beats of ONE scene), optional drop [[t0,t1],...],
           gap_min 1.6, pad 0.3, keep 0.75 (a cut pause keeps 1.5 s of reaction), motion_thr 1.2 (work/motion.npy from analyze.py).
Writes "pieces" into the clip JSON (per-piece effects can be added after)."""
import json, sys, os, numpy as np
P = os.environ.get("PROJ", os.getcwd())
cf = sys.argv[1]; c = json.load(open(cf))
beats = c.get("beats") or [c["scene"]]
pad = c.get("pad", 0.3); gmin = c.get("gap_min", 1.6); keep = c.get("keep", 0.75); thr = c.get("motion_thr", 1.2)
asr = json.load(open(f"{P}/src/ep_asr.json")); allw = [w for s in asr for w in s["w"]]
mo = np.load(f"{P}/work/motion.npy"); fps = float(mo[0]); mo = mo[1:]

def motion(a, b):
    seg = mo[int(a * fps):max(int(a * fps) + 1, int(b * fps))]
    return float(np.percentile(seg, 75)) if len(seg) else 0.0

allp = []
for S, E in beats:
    words = [w for w in allw if w[1] > S and w[0] < E]
    step = 0.04; t = np.arange(S, E, step); speech = np.zeros(len(t), bool)
    for w in words: speech[(t >= w[0] - pad) & (t <= w[1] + pad)] = True
    keepmask = np.ones(len(t), bool); i = 0
    while i < len(t):
        if speech[i]: i += 1; continue
        j = i
        while j < len(t) and not speech[j]: j += 1
        a, b = t[i], t[min(j, len(t) - 1)]
        if b - a > gmin and motion(a, b) < thr:
            keepmask[(t >= a + keep) & (t < b - keep)] = False
        i = j
    for d0, d1 in c.get("drop", []): keepmask[(t >= d0) & (t < d1)] = False
    i = 0
    while i < len(t):
        if not keepmask[i]: i += 1; continue
        j = i
        while j < len(t) and keepmask[j]: j += 1
        a, b = round(float(t[i]), 2), round(float(min(t[j - 1] + step, E)), 2)
        if b - a >= 0.3: allp.append({"a": a, "b": b})
        i = j
c["pieces"] = allp; json.dump(c, open(cf, "w"), ensure_ascii=False, indent=0)
print(f"{len(allp)} pieces, {sum(p['b'] - p['a'] for p in allp):.1f}s kept")
