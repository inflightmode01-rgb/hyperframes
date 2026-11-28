#!/usr/bin/env python3
"""Motion + action-aware framing for every shot (run after shots.py). One low-res decode pass, numpy only.

Writes
  work/motion.npy    [fps, m0, m1, ...]  mean abs frame difference per frame (scene2pieces uses it to never cut action)
  work/framing.json  one entry per shot of work/shots.json:
     {"a", "b", "mode": "crop"|"pan"|"fit"|"full", "cx", "cx0", "cx1", "cw", "why"}

Why: a face-only crop loses what the scene is about (a hero holding a burning sword, a spell cast from the
side, a punch landing at the edge of the frame). Each shot gets an importance profile across the width:
  faces (anime cascade, from shots.json)  +  local motion (not camera pans)  +  bright saturated effects
  (fire, magic, energy, explosions). The span that holds the faces and most of the action decides the framing:
  crop  the span fits the vertical crop          -> crop centred on the span
  pan   it fits at every moment but travels      -> the crop follows it (eased) inside the shot
  fit   it is wider than the crop                -> a wider crop, scaled down, black above/below INSIDE the picture
  full  it needs most of the frame (wide battle) -> the whole 16:9 frame, letterboxed inside the picture
Usage: python3 analyze.py [aspect=0.82]      (SRC env = episode, default src/ep.mp4)
"""
import json, os, subprocess, sys
import numpy as np

SRC = os.environ.get("SRC", "src/ep.mp4")
ASPECT = float(sys.argv[1]) if len(sys.argv) > 1 else 0.82
AW, AH = 320, 180                      # analysis size
shots = json.load(open("work/shots.json"))
SW, SH, R = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                     "stream=width,height,r_frame_rate", "-of", "csv=p=0", SRC]).decode().strip().split(",")[:3]
SW, SH = int(SW), int(SH); FPS = eval(R)
AH = int(round(AW * SH / SW / 2) * 2)
CW = SH * ASPECT                      # crop width in source px for the vertical picture
sx = AW / SW

dec = subprocess.Popen(["ffmpeg", "-v", "error", "-i", SRC, "-an", "-vf", f"scale={AW}:{AH}:flags=area",
                        "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
fsz = AW * AH * 3
motion = []; prev = None
k = 0; si = 0
WIN = 0.5                              # seconds per pan window

def new_acc():
    return {"mot": np.zeros(AW), "fx": np.zeros(AW), "n": 0, "win": []}
acc = [new_acc() for _ in shots]
cur_win = {"t": None, "mot": np.zeros(AW), "fx": np.zeros(AW)}

while True:
    b = dec.stdout.read(fsz)
    if len(b) < fsz: break
    t = k / FPS; k += 1
    im = np.frombuffer(b, np.uint8).reshape(AH, AW, 3).astype(np.float32)
    g = im.mean(2)
    while si < len(shots) - 1 and t >= shots[si]["b"]: si += 1
    if prev is None or prev.shape != g.shape: d = np.zeros_like(g)
    else: d = np.abs(g - prev)
    prev = g
    motion.append(float(d.mean()))
    mx = im.max(2); mn = im.min(2); sat = (mx - mn) / np.maximum(mx, 1)
    mmask = d > 18
    frac = mmask.mean()
    A = acc[si]; A["n"] += 1
    if 0.002 < frac < 0.45:            # local motion only; a full-frame change is a camera move or a cut
        A["mot"] += mmask.sum(0)
    fx = (mx > 200) & (sat > 0.5)      # fire / magic / energy: bright and saturated
    if 0.001 < fx.mean() < 0.25:       # not when the whole background is a bright colour
        moving = fx & (d > 8)
        A["fx"] += fx.sum(0) * 0.3 + moving.sum(0)
    # pan windows
    wi = int((t - shots[si]["a"]) / WIN)
    if not A["win"] or A["win"][-1][0] != wi: A["win"].append([wi, np.zeros(AW)])
    if 0.002 < frac < 0.45: A["win"][-1][1] += mmask.sum(0)
dec.wait()
np.save("work/motion.npy", np.array([FPS] + motion, np.float32))

def span(prof, q=0.8):
    """Smallest interval holding q of the mass of prof (in analysis px)."""
    tot = prof.sum()
    if tot <= 0: return None
    c = np.cumsum(prof) / tot; best = None
    for i in range(AW):
        j = np.searchsorted(c, (c[i - 1] if i else 0) + q)
        if j >= AW: break
        if best is None or j - i < best[1] - best[0]: best = (i, j)
    return best

out = []
for s, A in zip(shots, acc):
    why = []
    prof = np.zeros(AW)
    lo = hi = None
    big = max([f[3] for f in s["faces"]] or [0])
    faces = [f for f in s["faces"] if f[3] >= big * 0.6]
    for f in faces:
        x0, x1 = (f[1] - f[3] * 0.6) * sx, (f[1] + f[3] * 0.6) * sx
        lo = x0 if lo is None else min(lo, x0); hi = x1 if hi is None else max(hi, x1)
    if faces: why.append(f"{len(faces)} face(s)")
    # bodies: the arm, the weapon and the pose are part of the shot; keep the main characters whole
    ppl = s.get("people", [])
    if ppl:
        wbig = max(p[2] - p[1] for p in ppl)
        main = [p for p in ppl if p[2] - p[1] >= wbig * 0.5 and p[3] >= 0.5]
        if main and wbig < SW * 0.9:            # a body filling the frame (close-up) says nothing about width
            p0, p1 = min(p[1] for p in main) * sx, max(p[2] for p in main) * sx
            lo = p0 if lo is None else min(lo, p0); hi = p1 if hi is None else max(hi, p1)
            why.append(f"{len(main)} body(ies)")
    act = A["mot"] / max(A["mot"].sum(), 1) * 0.8 + A["fx"] / max(A["fx"].sum(), 1) * 1.0
    sp = span(act, 0.8) if act.sum() > 0 and (A["mot"].sum() + A["fx"].sum()) > A["n"] * 30 else None
    if sp:
        why.append("action" if A["fx"].sum() < A["mot"].sum() else "effects")
        lo = sp[0] if lo is None else min(lo, sp[0]); hi = sp[1] if hi is None else max(hi, sp[1])
    e = {"a": s["a"], "b": s["b"]}
    if lo is None:
        e.update(mode="crop", cx=SW / 2, why="nothing found -> centre"); out.append(e); continue
    lo, hi = lo / sx, hi / sx
    need = (hi - lo) * 1.12                        # breathing room
    cx = (lo + hi) / 2
    # does a moving subject fit at every moment? -> pan
    cents = []
    for _, w in A["win"]:
        if w.sum() > 50:
            ww = span(w, 0.8)
            if ww and (ww[1] - ww[0]) / sx * 1.12 <= CW: cents.append((ww[0] + ww[1]) / 2 / sx)
    if need <= CW:
        e.update(mode="crop", cx=cx)
    elif len(cents) >= 2 and abs(cents[-1] - cents[0]) > CW * 0.25 and not faces:
        e.update(mode="pan", cx0=cents[0], cx1=cents[-1], cx=(cents[0] + cents[-1]) / 2)
    elif need <= SW * 0.8:
        e.update(mode="fit", cx=cx, cw=min(SW, need))
    else:
        e.update(mode="full", cx=SW / 2)
    e["why"] = ", ".join(why) + f", span {int(hi - lo)}px vs crop {int(CW)}px"
    out.append(e)
json.dump(out, open("work/framing.json", "w"), indent=0)
from collections import Counter
print(len(out), "shots", dict(Counter(e["mode"] for e in out)), "motion frames", len(motion))
