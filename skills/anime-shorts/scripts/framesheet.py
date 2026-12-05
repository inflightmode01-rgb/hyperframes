#!/usr/bin/env python3
"""Review sheet: every shot of a clip as the SOURCE frame (16:9) with the crop the render will use drawn on it, so you see what
the vertical picture leaves out (half a face, the food, a sign, the other character).
Usage: python3 framesheet.py clips/NAME.json work/NAME_frames.png [cols=4]
Each tile: source time, mode, and the crop rectangle in yellow (fit/full: the whole visible area). Read it shot by shot and fix
misses with clip "reframe" entries. Run from the project folder (uses work/shots.json, work/framing.json).
"""
import json, os, subprocess, sys

clipf, out = sys.argv[1], sys.argv[2]
cols = int(sys.argv[3]) if len(sys.argv) > 3 else 4
P = os.getcwd(); SRC = os.environ.get("SRC", f"{P}/src/ep.mp4")
FONT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "Montserrat-ExtraBold.ttf")
from common import load_clip
clip = load_clip(clipf); shots = json.load(open("work/shots.json"))
fr = json.load(open("work/framing.json")) if os.path.exists("work/framing.json") else []
SW, SH = map(int, subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                           "stream=width,height", "-of", "csv=p=0", SRC]).decode().strip().split(",")[:2])
CW = int(round(SH * 1080 / (int(clip["layout"]["height"]) // 2 * 2) / 2) * 2)
cuts = sorted({s["a"] for s in shots} | {shots[-1]["b"]})

def framing(m, p):
    for t0, t1, o in clip.get("reframe", []):
        if t0 <= m < t1:
            e = {"mode": o.get("frame", "crop"), "cx": o.get("cx", SW / 2)}
            if "cw" in o: e["cw"] = o["cw"]; e["mode"] = o.get("frame", "fit")
            return e
    if "cx" in p: return {"mode": "crop", "cx": p["cx"]}
    e = next((e for e in fr if e["a"] <= m < e["b"]), None)
    return dict(e) if e else {"mode": "crop", "cx": SW / 2}

tiles = []; os.makedirs("work/fs", exist_ok=True)
for p in clip["pieces"]:
    v0 = p.get("v", p["a"]); d = p["b"] - p["a"]
    edges = [0.0] + [c - v0 for c in cuts if v0 + 0.1 < c < v0 + d - 0.1] + [d]
    for x, y in zip(edges[:-1], edges[1:]):
        m = v0 + (x + y) / 2; e = framing(m, p)
        cw = SW if e["mode"] == "full" else int(e.get("cw", CW)) if e["mode"] == "fit" else CW
        x0 = int(min(max(e.get("cx", SW / 2) - cw / 2, 0), SW - cw))
        f = f"work/fs/{len(tiles):03d}.png"
        label = f"{v0 + x:.1f}-{v0 + y:.1f} {e['mode']}"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{m:.2f}", "-i", SRC, "-frames:v", "1", "-vf",
                        f"drawbox=x={x0}:y=0:w={cw}:h={SH}:color=yellow@0.9:t=4,scale=480:-2,"
                        f"drawtext=fontfile={FONT}:text='{label}':x=6:y=6:fontsize=20:fontcolor=white:borderw=3", f], check=True)
        tiles.append(f)
rows = (len(tiles) + cols - 1) // cols; w, h = 480, int(480 * SH / SW) // 2 * 2
args = sum((["-i", t] for t in tiles), [])
lay = "|".join(f"{(i % cols) * w}_{(i // cols) * h}" for i in range(len(tiles)))
subprocess.run(["ffmpeg", "-v", "error", "-y", *args, "-filter_complex",
                f"xstack=inputs={len(tiles)}:layout={lay}:fill=black" if len(tiles) > 1 else "null", out], check=True)
print(len(tiles), "shots ->", out)
