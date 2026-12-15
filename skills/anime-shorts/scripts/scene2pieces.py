#!/usr/bin/env python3
"""Turn ONE continuous scene into pieces: keep everything, remove only empty pauses.
A gap is cut when it has no speech (words padded by `pad` s) AND little motion, and is longer than `gap_min`;
`keep` s are kept on both sides of a cut gap (reactions breathe). Silent action (hits, magic) is never cut.
Usage: scene2pieces.py clips/NAME.json
Clip keys: beats [[S,E],...] (chronological beats of ONE scene) or scene [S,E]; drop [[t0,t1],...];
           exact_cuts [t,...]. Cut settings come from defaults.json "cuts". Writes "pieces" into the clip JSON."""
import json, sys, os, numpy as np
from common import load_clip, save_clip, PROJ as P
cf = sys.argv[1]; c = load_clip(cf)
beats = c.get("beats") or [c["scene"]]
pad, gmin, keep, thr = c["pad"], c["gap_min"], c["keep"], c.get("motion_thr", 1.2)
asr = json.load(open(f"{P}/src/ep_asr.json")); allw = [w for s in asr for w in s["w"]]
mo = np.load(f"{P}/work/motion.npy"); fps = float(mo[0]); mo = mo[1:]
# speech spans from the VAD (vad.py): ground truth for where a word starts and ends (whisper drops short words and
# smears word edges); without it the ASR words alone decide
vad = json.load(open(f"{P}/work/vad.json")) if os.path.exists(f"{P}/work/vad.json") else []
MIN_GAP = c["min_gap"]   # a cut needs this much silence around it: the 0.12 s crossfade reaches 0.06 s past the cut on each side

def gaps_near(t, r):
    """Silent gaps (between VAD spans) within t +- r: (start, end)."""
    ends = [0.0] + [y for x, y in vad]; starts = [x for x, y in vad] + [1e9]
    return [(g0, g1) for g0, g1 in zip(ends, starts) if g1 - g0 >= MIN_GAP and g1 > t - r and g0 < t + r]

def snap(t, side):
    """Move a cut into real silence between lines (a gap of MIN_GAP or more), never into a word. A piece start prefers
    a gap at or before t (keeps every word it had), a piece end a gap at or after t; the move is at most 0.8 s, else
    the cut stays and is reported, so the editor picks another cut point."""
    def place(g):
        g0, g1 = g; air = min(pad, (g1 - g0) / 2)
        if g0 < t < g1:   # already in silence: stay put, just keep `air` from the speech on the kept side
            return min(t, g1 - air, g1 - 0.12) if side == "a" else max(t, g0 + air, g0 + 0.12)
        if side == "a": return max(g1 - air, g0 + 0.12)   # cut sits `air` before the first kept word
        return min(g0 + air, g1 - 0.12)                     # cut sits `air` after the last kept word
    if any(abs(t - x) < 0.02 for x in c.get("exact_cuts", [])): return round(t, 2)   # checked by ear / quiet.py
    cand = gaps_near(t, c["snap_reach"])
    pref = [g for g in cand if (g[0] <= t if side == "a" else g[1] >= t)]
    other = [g for g in cand if g not in pref and min(abs(t - g[0]), abs(t - g[1])) < 0.4]
    for group in (pref, other):
        if group:
            return round(place(min(group, key=lambda g: abs(place(g) - t))), 2)
    unresolved.append(t)
    return round(t, 2)

SHOTCUTS = sorted({x["a"] for x in json.load(open(f"{P}/work/shots.json"))}) if os.path.exists(f"{P}/work/shots.json") else []

def motion(a, b):
    seg = mo[int(a * fps):max(int(a * fps) + 1, int(b * fps))]
    return float(np.percentile(seg, 75)) if len(seg) else 0.0

allp = []
for S, E in beats:
    words = [w for w in allw if w[1] > S and w[0] < E]
    step = 0.04; t = np.arange(S, E, step); speech = np.zeros(len(t), bool)
    for w in words: speech[(t >= w[0] - pad) & (t <= w[1] + pad)] = True
    for x, y in vad:
        if y > S and x < E: speech[(t >= x - pad) & (t <= y + pad)] = True
    keepmask = np.ones(len(t), bool); i = 0
    while i < len(t):
        if speech[i]: i += 1; continue
        j = i
        while j < len(t) and not speech[j]: j += 1
        a, b = t[i], t[min(j, len(t) - 1)]
        if b - a > gmin and motion(a, b) < thr:
            r0, r1 = a + keep, b - keep
            inner = [c for c in SHOTCUTS if r0 <= c <= r1]
            # cut whole shots only (from one camera cut to another): a cut inside a moving shot is a visible jump
            # («собиралась есть — и резко ест»). A held, static frame may be shortened anywhere.
            if len(inner) >= 2: keepmask[(t >= inner[0]) & (t < inner[-1])] = False
            elif motion(r0, r1) < thr / 4: keepmask[(t >= r0) & (t < r1)] = False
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
moved = []; unresolved = []
if vad:
    for p in allp:
        for k in ("a", "b"):
            n = snap(p[k], k)
            if abs(n - p[k]) > 0.25: moved.append(f"{k} {p[k]:.2f}->{n:.2f}")
            p[k] = n
    allp = [p for p in allp if p["b"] - p["a"] >= 0.3]
    for p, q in zip(allp, allp[1:]):   # snapping can make neighbours touch: merge them
        if q["a"] <= p["b"]: q["a"] = p["b"]
if moved: print("cuts moved into silence (check they still fit the story):", ", ".join(moved))
if unresolved: print("NO CLEAN CUT near", ", ".join(f"{t:.2f}" for t in unresolved), "- speech runs on there: move that beat boundary")
if vad and allp:   # the clip ends 0.45 s after its last word (a hard end right on the last syllable sounds cut)
    b = allp[-1]["b"]; ends = [y for x, y in vad if y <= b + 0.02]
    nxt = min([x for x, y in vad if x > b] or [b + 9])
    if ends and b - ends[-1] < c["cuts"]["end_air"]:
        allp[-1]["b"] = round(min(ends[-1] + c["cuts"]["end_air"], nxt - 0.12), 2)
# air must not run into the next / previous shot: a few frames of another scene flash at the cut
for p in allp:
    if vad and not any(abs(p["b"] - x) < 0.02 for x in c.get("exact_cuts", [])):
        last = max([min(y, p["b"]) for x, y in vad if x < p["b"] and y > p["a"]] or [p["a"]])
        sc = [s for s in SHOTCUTS if last + 0.1 < s < p["b"] and p["b"] - s < 0.5]
        if sc: p["b"] = round(sc[0] - 0.04, 2)
    if vad and not any(abs(p["a"] - x) < 0.02 for x in c.get("exact_cuts", [])):
        first = min([max(x, p["a"]) for x, y in vad if y > p["a"] and x < p["b"]] or [p["b"]])
        sc = [s for s in SHOTCUTS if p["a"] < s < first - 0.1 and s - p["a"] < 0.5]
        if sc: p["a"] = round(sc[-1] + 0.04, 2)
c["pieces"] = allp; save_clip(cf, c)
print(f"{len(allp)} pieces, {sum(p['b'] - p['a'] for p in allp):.1f}s kept")
