#!/usr/bin/env python3
"""Render one clip: python3 edit.py clips/NAME.json  ->  out/NAME_Kawa.mp4, out/NAME_InFlight.mp4, out/NAME_VAR.txt
Settings come from defaults.json < project.json < the clip (see SKILL.md "Clip JSON").
Piece keys (source seconds): a, b; v (video start for an L-cut); cx | frame crop/pan/fit/full | cw | cx0/cx1; zoom [z0, z1], zy;
  in/out cut|black|flash; fade; shake, shake_at; impact [offsets]; speed; freeze; vol; nosub; cap_low.
"""
import json, subprocess, sys, os, re, hashlib
import numpy as np
from common import load_clip, PROJ, SKILL

SRC = os.environ.get("SRC", f"{PROJ}/src/ep.mp4")
W, H = 1080, 1920
clip = load_clip(sys.argv[1]); name = clip["name"]
_w, _h, _r = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", SRC]).decode().strip().split(",")[:3]
SW, SH = int(_w), int(_h)
FPS = clip.get("fps") or round(eval(_r), 3)   # keep the source cadence (24 fps anime -> no judder)
# Layout measured on a phone (Samsung A55, TikTok): the app fills the height and crops ~4 % per side; the top ~215 px sit
# under the status bar and the «Подписки / Рекомендации» tabs, the bottom ~320 px under the nickname and description, the
# right column x > 905 (y 1040-1750) under the buttons. So: hook title 230-390, picture 410-1600, nothing below 1600.
LAYOUT = clip["layout"]
PH = int(LAYOUT["height"]) // 2 * 2
CW = int(round(SH * W / PH / 2) * 2)
TOP = int(LAYOUT["top"])
shots = json.load(open(f"{PROJ}/work/shots.json"))
asr = json.load(open(f"{PROJ}/src/ep_asr.json"))
# word times: forced alignment (align.py -> work/words.json, 20 ms exact) when present, else whisper (runs up to 0.8 s off)
WF = f"{PROJ}/work/words.json"
ALIGNED = os.path.exists(WF)
words = [list(w) for s in (json.load(open(WF)) if ALIGNED else asr) for w in s["w"]]
if not ALIGNED: words = [[w[0], w[1], w[2], 0.0] for w in words]   # score 0 = not aligned
# a word the alignment could not confirm (score < 0.2) follows the voice: if it starts in silence it moves to the next
# speech onset (whisper runs early)
VADS = json.load(open(f"{PROJ}/work/vad.json")) if os.path.exists(f"{PROJ}/work/vad.json") else []
if VADS:
    lim = clip["caption_vad_snap"]; last = -1.0; out_w = []
    for w in sorted(words, key=lambda w: w[0]):
        if w[3] < 0.2 and not any(x - 0.05 <= w[0] <= y for x, y in VADS):
            nx = next((x for x, y in VADS if x > w[0]), None)
            if nx is not None and nx - w[0] <= lim: w = [nx, max(w[1], nx + 0.1), w[2], w[3]]
        w = [max(w[0], last + 0.05), *w[1:]]; last = w[0]; out_w.append(w)
    words = out_w
# whisper splits «как-то» into «как» + «-то»: glue a token that starts with a hyphen to the word before it
_g = []
for w in sorted(words, key=lambda w: w[0]):
    if _g and w[2].strip().startswith("-") and w[0] - _g[-1][1] < 0.3:
        _g[-1] = [_g[-1][0], w[1], _g[-1][2].rstrip() + w[2].strip(), _g[-1][3]]
    else: _g.append(list(w))
words = _g
for m0, m1 in clip.get("mute", []):   # no captions in these source spans (whisper text over music / screams)
    words = [w for w in words if not (m0 <= w[0] < m1)]
TA = json.load(open(f"{PROJ}/work/align_texts.json")) if os.path.exists(f"{PROJ}/work/align_texts.json") else {}
for t0, t1, txt in clip.get("texts", []):   # the line really spoken from t0 to t1 (audio onset/offset): replaces the
    al = TA.get(f"{t0:.2f}|{t1:.2f}|{txt}")    # ASR words there; aligned to the audio by align.py, else spread by length
    if al:
        new = [[w[0], w[1], w[2], 2.0] for w in al]   # 2.0 = from texts
    else:
        a0, b0 = t0, t1; toks = txt.split(); L = sum(len(x) + 1 for x in toks); acc = 0.0; new = []
        for x in toks:
            s0 = a0 + (b0 - a0) * acc / L; acc += len(x) + 1; new.append([s0, a0 + (b0 - a0) * acc / L, x, 2.0])
    lead = 0.3 if ALIGNED else 0.8   # drop the ASR words of that line (whisper starts run early: else «мяу хочешь мяу хочешь»)
    def of_line(w): return (t0 - lead <= w[0] < t1) or (ALIGNED and w[0] < t1 and w[1] > t0 + 0.05)   # starts in it or overlaps
    words = sorted([w for w in words if not of_line(w) or w[3] == 2.0] + new, key=lambda w: w[0])
cuts = sorted({s["a"] for s in shots} | {shots[-1]["b"]})
wd = f"{PROJ}/work/{name}"; os.makedirs(wd, exist_ok=True)

def run(cmd): subprocess.run(cmd, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))

FRAMING = json.load(open(f"{PROJ}/work/framing.json")) if os.path.exists(f"{PROJ}/work/framing.json") else None

def framing(a, b, p):
    """Framing for a sub-piece: manual cx / frame key in the piece wins, else analyze.py's per-shot choice, else faces."""
    if "cx" in p: return {"mode": "crop", "cx": p["cx"]}
    m = (a + b) / 2
    for t0, t1, o in clip.get("reframe", []):   # per-shot fixes after review: [[src_t0, src_t1, {cx | frame | cw ...}]]
        if t0 <= m < t1:
            e = {"mode": o.get("frame", "crop"), "cx": o.get("cx", SW / 2), "manual": True}
            if "cw" in o: e["cw"] = o["cw"]; e["mode"] = o.get("frame", "fit")
            for k in ("cx0", "cx1"):
                if k in o: e[k] = o[k]
            return e
    if p.get("full"): return {"mode": "full", "cx": SW / 2}
    m = (a + b) / 2
    e = next((e for e in FRAMING if e["a"] <= m < e["b"]), None) if FRAMING else None
    e = dict(e) if e else {"mode": "crop", "cx": face_cx(a, b)}
    want = p.get("frame")                       # crop | fit | full | pan, forces the mode
    if want and want != e["mode"]:
        if want == "fit": e.setdefault("cw", min(SW, CW * 1.6))
        if want == "pan": e.setdefault("cx0", e.get("cx", SW / 2) - CW * 0.4); e.setdefault("cx1", e.get("cx", SW / 2) + CW * 0.4)
        e["mode"] = want
    for k in ("cw", "cx0", "cx1"):
        if k in p: e[k] = p[k]
    return e

def face_cx(a, b):
    m = (a + b) / 2
    sh = next((s for s in shots if s["a"] <= m < s["b"]), None)
    if not sh or not sh["faces"]: return SW / 2
    big = max(f[3] for f in sh["faces"])
    fs = [f for f in sh["faces"] if f[3] >= big * 0.6]
    lo, hi = min(f[1] - f[3] / 2 for f in fs), max(f[1] + f[3] / 2 for f in fs)
    if hi - lo <= CW * 0.95: return (lo + hi) / 2          # everyone important fits: frame them together
    f = max(fs, key=lambda f: f[3]); return f[1]             # otherwise the biggest face

# Split pieces at shot cuts (video side) so each shot gets its own crop; effects stay on the right sub-piece.
segs = []
for p in clip["pieces"]:
    a, b = p["a"], p["b"]; v0 = p.get("v", a); d = b - a
    inner = [c - v0 for c in cuts if v0 + 0.05 < c < v0 + d - 0.05] if "cx" not in p else []
    edges = [0.0]
    for c in inner:   # a sliver shorter than 0.1 s joins its neighbour (never dropped: that would cut audio mid-word)
        if c - edges[-1] >= 0.1 and d - c >= 0.1: edges.append(c)
    edges.append(d)
    parts = list(zip(edges[:-1], edges[1:]))
    for k, (x, y) in enumerate(parts):
        q = dict(p); q["a"], q["b"], q["v"] = a + x, a + y, v0 + x
        if k > 0: q["in"] = "cut"
        if k < len(parts) - 1: q["out"] = "cut"; q["freeze"] = 0
        if "shake" in p:
            sa = p.get("shake_at", 0.0) - x
            if 0 <= sa < y - x: q["shake_at"] = sa
            else: q.pop("shake", None)
        if "zoom" in p:  # keep a continuous push across sub-pieces
            z0, z1 = p["zoom"]; q["zoom"] = [z0 + (z1 - z0) * x / d, z0 + (z1 - z0) * y / d]
        q["fr"] = framing(q["v"], q["v"] + (y - x), p)
        segs.append(q)

# --- two picture sizes only, no jumps (user's rule) ---
# tall = the vertical crop, wide = the whole 16:9 frame. A wide stretch lasts at least wide_min s (two people at opposite
# edges, big action, landscape); a close-up of one face is always tall; no medium «fit» size; a tall blip shorter than
# tall_min_between_wides between two wides joins them. Manual {"frame": "full"} in reframe is kept as is.
FR = clip["framing"]
def biggest_face(v0, v1):
    m = (v0 + v1) / 2; sh = next((x for x in shots if x["a"] <= m < x["b"]), None)
    return max([f[3] for f in sh["faces"]] or [0]) if sh else 0
for q in segs:
    fr = q["fr"]; mode = fr["mode"]
    if fr.get("manual") and mode == "full": q["size"] = "wide"; continue
    if mode == "fit": mode = "full" if fr.get("cw", SW) >= CW * FR["fit_to_wide"] else "crop"
    if mode == "full" and biggest_face(q["v"], q["v"] + q["b"] - q["a"]) >= CW * FR["closeup_face"]: mode = "crop"
    fr["mode"] = mode if mode != "pan" else "pan"; q["size"] = "wide" if mode == "full" else "tall"
def runs():
    out = []; 
    for i, q in enumerate(segs):
        dd = (q["b"] - q["a"]) / q.get("speed", 1.0)
        if out and out[-1][0] == q["size"]: out[-1][1].append(i); out[-1][2] += dd
        else: out.append([q["size"], [i], dd])
    return out
for _ in range(3):
    R = runs()
    for k, (size, idx, dur_) in enumerate(R):
        locked = any(segs[i]["fr"].get("manual") and segs[i]["fr"]["mode"] == "full" for i in idx)
        if size == "wide" and dur_ < FR["wide_min"] and not locked:
            for i in idx: segs[i]["size"] = "tall"; segs[i]["fr"]["mode"] = "crop"
        elif size == "tall" and 0 < k < len(R) - 1 and dur_ < FR["tall_min_between_wides"]:
            for i in idx: segs[i]["size"] = "wide"; segs[i]["fr"]["mode"] = "full"

vlist, alist_xf, t_out, subs, pos = [], [], 0.0, [], []
offv = []   # captions whose source time is not on a voice (sync check, printed at the end)
GRADE = clip.get("grade", {})   # dark episode: {"gamma": 1.15, "bright": 0.03} lifts it; the first 2 s must not be a dark screen
notes_ev = []   # on-screen writing translated for the viewer (a sign, a letter): clip "notes" [[src_t0, src_t1, "text"]]
for i, q in enumerate(segs):
    a, b, v = q["a"], q["b"], q["v"]; d = b - a
    sp = q.get("speed", 1.0); fz = q.get("freeze", 0.0)
    od = d / sp + fz
    fr = q["fr"]; mode = fr["mode"]
    def clampx(c, w): return int(min(max(c - w / 2, 0), SW - w))
    x = clampx(fr.get("cx", SW / 2), CW)
    f = [f"crop={CW}:{SH}:{x}:0", f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}"]
    if mode == "pan":   # the crop follows a subject that crosses the frame (eased start and stop)
        x0, x1 = clampx(fr["cx0"], CW), clampx(fr["cx1"], CW)
        f[0] = f"crop={CW}:{SH}:x='{x0}+({x1}-{x0})*(1-cos(PI*min(t/{d:.3f},1)))/2':y=0"
    if mode in ("fit", "full"):   # wider than the crop: show it all, scaled down, black above/below inside the picture
        cw = SW if mode == "full" else int(max(CW, min(SW, fr.get("cw", SW))) // 2 * 2)
        fh = int(W * SH / cw) // 2 * 2
        f = [f"crop={cw}:{SH}:{clampx(fr.get('cx', SW / 2), cw)}:0", f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}",
             f"scale={W}:{fh}:flags=lanczos", f"pad={W}:{PH}:0:{(PH - fh)//2}:black"]
    z0, z1 = q.get("zoom", [1, 1])
    if mode in ("fit", "full"):
        pass
    elif z0 != 1 or z1 != 1:
        n = max(1, round(d / sp * FPS))
        zexpr = f"{z0}+({z1}-{z0})*on/{n}"
        zy = q.get("zy", 0.5)   # vertical anchor of the punch-in: 0 = keep the top (cuts burnt-in titles at the bottom)
        f += [f"scale={W*2}:{PH*2}:flags=lanczos",
              f"zoompan=z='{zexpr}':x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*{zy}':d=1:s={W}x{PH}:fps={FPS}"]
    else:
        f += [f"scale={W}:{PH}:flags=lanczos"]
    if q.get("shake"):
        s0, sd = q.get("shake_at", 0.0), q["shake"]
        amp = f"(between(t,{s0},{s0+sd})*18*exp(-4*(t-{s0})))"
        f += [f"scale={int(W*1.05)//2*2}:{int(PH*1.05)//2*2}",
              f"crop={W}:{PH}:x='(iw-ow)/2+{amp}*sin(t*71)':y='(ih-oh)/2+{amp}*cos(t*53)'"]
    f += ["unsharp=5:5:0.5:5:5:0.0", f"eq=contrast={1.05 * GRADE.get('contrast', 1):.3f}:saturation={1.12 * GRADE.get('sat', 1):.3f}:brightness={GRADE.get('bright', 0)}:gamma={GRADE.get('gamma', 1)}"]
    for o in q.get("impact", []):   # 2-frame white impact frame at offset o (output seconds inside the piece)
        f += [f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.9:t=fill:enable='between(t,{o},{o+0.067})'"]
    if fz > 0: f += [f"tpad=stop_mode=clone:stop_duration={fz}"]
    tin, tout = q.get("in", "cut"), q.get("out", "cut")
    if tin == "flash": f += ["fade=t=in:st=0:d=0.28:color=white"]
    FD = q.get("fade", 0.22)   # cold open: 0.4 s in and out, so the teaser arrives and leaves softly
    if tin == "black": f += [f"fade=t=in:st=0:d={FD}:color=black"]
    if tout == "black": f += [f"fade=t=out:st={max(0, od - FD):.3f}:d={FD}:color=black"]
    if tout == "flash": f += [f"fade=t=out:st={od-0.12:.3f}:d=0.12:color=white"]
    f += [f"pad={W}:{H}:0:{TOP}:black", "setsar=1", "format=yuv420p"]
    vf = f"{wd}/v{i:03d}.mkv"
    if clip.get("upscale") and SH < 900 and mode not in ("fit", "full"):   # 1080p sources and wide modes need no upscale (<=1.25x). crop -> Real-ESRGAN anime x4 -> rest of the chain (sharp lines instead of blur)
        # cached by source span + crop: re-renders after edits only upscale the shots that changed
        key = hashlib.md5(f"{SRC}|{v:.3f}|{d:.3f}|{f[0]}".encode()).hexdigest()[:12]
        cf_, uf_ = f"{wd}/c{i:03d}.mkv", f"{wd}/up_{key}.mkv"
        legacy = f"{wd}/u{i:03d}.mkv"
        if not os.path.exists(uf_) and os.environ.get("ADOPT") and os.path.exists(legacy):
            os.replace(legacy, uf_)   # one-time: adopt upscales made before the cache existed (same JSON)
        if not os.path.exists(uf_):
            run(["ffmpeg", "-v", "error", "-y", "-ss", f"{v:.3f}", "-t", f"{d:.3f}", "-i", SRC, "-an", "-vf", f[0],
                 "-c:v", "libx264", "-crf", "10", "-preset", "veryfast", cf_])
            run([sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "upscale.py"), cf_, uf_ + ".tmp.mkv"])
            os.replace(uf_ + ".tmp.mkv", uf_)
        g = ["null"] + [x for x in f[1:] if not x.startswith("unsharp")]
        run(["ffmpeg", "-v", "error", "-y", "-i", uf_, "-an", "-vf", ",".join(g),
             "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-t", f"{od:.3f}", vf])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{v:.3f}", "-t", f"{d:.3f}", "-i", SRC, "-an",
             "-vf", ",".join(f), "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-t", f"{od:.3f}", vf])
    real = dur(vf)
    # audio for the piece
    af = f"{wd}/a{i:03d}.wav"; vol = q.get("vol", 1.0) if sp == 1.0 else 0.0
    XF = clip.get("xfade", 0.12); h = XF / 2; a0 = max(0.0, a - h) if i > 0 else a; ad = d + (a - a0) + h
    AIN = q.get("fade", 0.22) + 0.05 if tin == "black" else XF      # sound follows a fade from/to black
    AOUT = q.get("fade", 0.22) + 0.05 if tout == "black" else XF
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a0:.3f}", "-t", f"{ad:.3f}", "-i", SRC, "-vn",
         "-af", f"aresample=48000,aformat=channel_layouts=stereo,volume={vol},afade=t=in:st=0:d={AIN:.3f},"
                f"afade=t=out:st={max(0, ad - AOUT):.3f}:d={AOUT:.3f}", af])
    alist_xf.append((af, t_out - (a - a0)))
    # captions sit mid-picture; on a full-frame card they go under the card so they never cover its text
    # captions sit in the centre of the picture; "cap_low" moves them under a full-frame text card
    ycap = TOP + PH - (PH - int(W * SH / SW)) // 4 + 10 if q.get("cap_low") else TOP + int(PH * LAYOUT["caption_y"])   # a little above centre: the button column starts at y ~1040
    for n0, n1, ntxt in clip.get("notes", []):
        o0, o1 = max(n0, v), min(n1, v + d)
        if o1 - o0 > 0.1: notes_ev.append([t_out + (o0 - v) / sp, t_out + (o1 - v) / sp, ntxt])
    if sp == 1.0 and vol >= 0.8 and not q.get("nosub"):
        for w in words:
            if a - 0.05 <= w[0] < b - 0.05:
                subs.append([t_out + max(0.0, w[0] - a), w[2], ycap, t_out + max(0.0, min(w[1], b) - a)])
                if VADS and not any(x - 0.15 <= w[0] <= y + 0.05 for x, y in VADS): offv.append(f"{w[0]:.2f} {w[2]}")
    pos.append((t_out, real)); vlist.append(f"file '{vf}'"); t_out += real
TOTAL = t_out
open(f"{wd}/vlist.txt", "w").write("\n".join(vlist) + "\n")
# dialogue = overlapping pieces mixed at their exact output times (crossfaded joins)
for k0 in range(0, len(alist_xf), 40):   # mix in batches to keep the filter graph small
    chunk = alist_xf[k0:k0 + 40]; ins = sum((["-i", f] for f, _ in chunk), [])
    fl = [f"[{n}:a]adelay={max(0,int(st*1000))}|{max(0,int(st*1000))}[p{n}]" for n, (_, st) in enumerate(chunk)]
    fl.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{TOTAL:.3f}[z]")
    fl.append("[z]" + "".join(f"[p{n}]" for n in range(len(chunk))) + f"amix=inputs={len(chunk)+1}:normalize=0,atrim=0:{TOTAL:.3f}[o]")
    run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fl), "-map", "[o]", "-c:a", "pcm_f32le", f"{wd}/dia_{k0:03d}.wav"])
parts = [f"{wd}/dia_{k0:03d}.wav" for k0 in range(0, len(alist_xf), 40)]
if len(parts) == 1: os.replace(parts[0], f"{wd}/dia.wav")
else:
    run(["ffmpeg", "-v", "error", "-y", *sum((["-i", p] for p in parts), []), "-filter_complex",
         "".join(f"[{n}:a]" for n in range(len(parts))) + f"amix=inputs={len(parts)}:normalize=0[o]", "-map", "[o]", "-c:a", "pcm_f32le", f"{wd}/dia.wav"])

# --- captions (yellow, black outline, one word, quick pop) ---
fix = clip.get("fix", {}); drop = set(clip.get("drop_words", []))
def censor(w):
    for pat, masked in clip["censor"].items(): w = re.sub(pat, masked, w)
    return w
def clean(s): return re.sub(r"[^\w\-]+", "", s.strip().lower()).strip("-")
ev = []
LEAD = clip.get("caption_lead", 0.06)   # a caption lands a frame or two before the voice: reads as in sync
for k, (t, w, yc, te) in enumerate(subs):
    c = clean(w)
    if not c or c in drop: continue
    rep = fix.get(c, c).split()
    nxt = subs[k + 1][0] if k + 1 < len(subs) else t + 0.5
    step = min(nxt - t, max(0.9, te - t)) / max(1, len(rep))
    ev += [(max(0.0, t + j * step - LEAD), censor(r), yc, te - LEAD) for j, r in enumerate(rep)]
# group into 1-2 word chunks: join two short words only when the second follows within 0.3 s (else it shows too early)
grp = []; k = 0
while k < len(ev):
    t0, w0, y0, e0 = ev[k]
    if k + 1 < len(ev) and len(w0) + len(ev[k + 1][1]) <= 13 and ev[k + 1][0] - t0 < 0.3 and ev[k + 1][2] == y0 and clip.get("words_per_sub", 2) >= 2:
        grp.append((t0, w0 + " " + ev[k + 1][1], y0, ev[k + 1][3])); k += 2
    else:
        grp.append((t0, w0, y0, e0)); k += 1
ev = grp
def ts(t):
    cs = int(round(t * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
def bar_text(txt):
    """'Его назвали *уродом*\\nи выкинули' -> ASS: *word* in yellow, \\n line breaks."""
    return re.sub(r"\*([^*]+)\*", r"{\\c&H0028DCFF&}\1{\\c&HFFFFFF&}", txt.replace("\n", "\\N"))

def write_ass(path, size=92, dy=0, z=1.0, title=None):
    ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
           "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
           f"Style: W,Montserrat ExtraBold,{size},&H0028DCFF,&H0028DCFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,6,2,5,40,40,0,1",
           "Style: T,Montserrat ExtraBold,62,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,4,0,2,60,60,0,1",
           "Style: P,Montserrat ExtraBold,44,&H0028DCFF,&H0028DCFF,&H40000000,&H00000000,0,0,0,0,100,100,2,0,3,10,0,7,40,40,0,1",
           "Style: X,Montserrat ExtraBold,48,&H00FFFFFF,&H00FFFFFF,&H40000000,&H00000000,0,0,0,0,100,100,0,0,3,14,0,5,40,40,0,1",
           "Style: N,Montserrat ExtraBold,50,&H00FFFFFF,&H00FFFFFF,&H00000000,&H90000000,0,0,0,0,100,100,0,0,3,12,0,5,40,40,0,1",
           "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    # the part plate sits 90 px in: TikTok crops ~45 px per side on tall phones
    # retention: a hook title in the top black bar for the whole clip, the part label in the bottom bar,
    # and on a part that continues, "продолжение" in the last seconds
    def zy(y): return H / 2 + (y - H / 2) * z      # the double zooms the whole frame around its centre before the text
    def zx(x): return W / 2 + (x - W / 2) * z
    ptop, pbot = zy(TOP), zy(TOP + PH)
    if title:
        ass.append(f"Dialogue: 1,{ts(0)},{ts(TOTAL / z_speed(z))},T,,0,0,0,,{{\\pos(540,{ptop - 22:.0f})}}{bar_text(title)}")
    part, nxt = clip.get("part"), clip.get("next")
    if nxt is True:
        n = int(re.findall(r"\d+", part or "1")[0]) + 1
        nxt = clip["next_text"].format(n=n)
    if part:
        end_p = TOTAL / z_speed(z)   # the plate stays to the very end
        ass.append(f"Dialogue: 1,{ts(0)},{ts(end_p)},P,,0,0,0,,{{\\pos({LAYOUT["part_x"]},{ptop + 30:.0f})}}{bar_text(part.upper())}")
    for n0, n1, ntxt in notes_ev:   # translation of on-screen writing: boxed, near the bottom of the picture
        ass.append(f"Dialogue: 2,{ts(n0)},{ts(n1)},N,,0,0,0,,{{\\pos(540,{pbot - 230:.0f})}}{bar_text(ntxt)}")
    if nxt:
        e = TOTAL / z_speed(z)
        ass.append(f"Dialogue: 1,{ts(e - 3.0)},{ts(e)},X,,0,0,0,,{{\\pos(540,{pbot - 110:.0f})\\fad(150,0)}}{bar_text(nxt)}")
    for k, (t, w, yc, te) in enumerate(ev):
        # on screen until the next caption, at least to the end of the spoken word, at most 1.6 s
        end = min(ev[k + 1][0] if k + 1 < len(ev) else te + 0.3, max(t + 0.9, te + 0.15), t + 1.6)
        end = max(end, t + 0.08)
        ass.append(f"Dialogue: 0,{ts(t)},{ts(end)},W,,0,0,0,,{{\\pos(540,{yc + dy})\\fscx84\\fscy84\\t(0,70,\\fscx100\\fscy100)}}{w}")
    open(path, "w").write("\n".join(ass) + "\n")
def z_speed(z): return 1.0   # captions are burnt before the speed change: times stay in clip time
write_ass(f"{wd}/subs.ass", title=clip.get("title"))

# --- loudness: -14 LUFS (TikTok / Shorts) ---
run(["ffmpeg", "-v", "error", "-y", "-i", f"{wd}/dia.wav", "-af", "alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", f"{wd}/mix.wav"])

# --- final files: the original (suffix Kawa) and a unique double (suffix InFlight) ---
# The double is the same cut made different enough for TikTok's duplicate detection: mirrored picture, 5 % punch-in,
# a slightly different grade, a light fixed grain pattern (temporal grain would cost ~20x the bitrate), 2 % faster with the pitch moved with it (new audio fingerprint, still in
# sync), captions a little smaller and lower, different encode settings, no metadata. Clip key "uniq" overrides any value;
# "flip": false keeps the picture unmirrored (on-screen writing that must stay readable).
FONTS = os.path.join(SKILL, "assets")
UNIQ = dict(clip["uniq"])
if "flip" in clip: UNIQ["flip"] = clip["flip"]
def post_tags(post):
    """post "tags" as given, else tags_base + post "tag" (one mood tag); unique, at most 5."""
    t = post.get("tags") or clip["tags_base"] + [post.get("tag", "")]
    return list(dict.fromkeys(x for x in t if x))[:5]

outs = []
for var in clip["variants"]:
    out = f"{PROJ}/out/{name}_{var}.mp4"
    if var == "Kawa":
        vf = f"ass={wd}/subs.ass:fontsdir={FONTS}"; af = "anull"; enc = ["-crf", "16", "-preset", "slow", "-maxrate", "12M", "-bufsize", "24M"]; dur_out = TOTAL
    else:
        u = UNIQ; write_ass(f"{wd}/subs_{var}.ass", u["sub_size"], u["sub_dy"], u["zoom"], clip.get("title_alt", clip.get("title")))
        z = u["zoom"]; zw, zh = int(W * z) // 2 * 2, int(H * z) // 2 * 2
        vf = ",".join(([] if not u["flip"] else ["hflip"]) + [
            f"scale={zw}:{zh}:flags=lanczos", f"crop={W}:{H}",
            f"eq=brightness={u['bright']}:saturation={u['sat']}:gamma={u['gamma']}", f"hue=h={u['hue']}",
            f"noise=alls={u['grain']}", f"ass={wd}/subs_{var}.ass:fontsdir={FONTS}",
            f"setpts=PTS/{u['speed']}", f"fps={FPS}"])
        af = f"asetrate={48000 * u['speed']:.0f},aresample=48000,equalizer=f=6000:t=h:w=2000:g=1.5,equalizer=f=120:t=h:w=80:g=-1"
        enc = ["-crf", "18", "-preset", "medium", "-g", "48", "-maxrate", "10M", "-bufsize", "20M"]; dur_out = TOTAL / u["speed"]
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{wd}/vlist.txt", "-i", f"{wd}/mix.wav",
         "-map", "0:v", "-map", "1:a", "-vf", vf, "-af", af, "-map_metadata", "-1",
         "-c:v", "libx264", *enc, "-tune", "animation", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
         "-t", f"{dur_out:.3f}", "-movflags", "+faststart", out])
    post = clip.get("posts", {}).get(var)
    if post:   # unique description + up to 5 tags for this file
        tags = post_tags(post)
        txt = ["TikTok:", post["text"].strip() + " " + " ".join(tags), "",
               "YouTube Shorts (заголовок):", post.get("yt", post["text"]).strip(), "",
               "YouTube Shorts (описание):", " ".join(tags)]
        if clip.get("when"): txt += ["", "Когда выкладывать: " + clip["when"]]
        open(out[:-4] + ".txt", "w").write("\n".join(txt) + "\n")
    outs.append(out)
json.dump({"total": TOTAL, "pieces": [[round(p[0], 2), round(p[1], 2)] for p in pos]}, open(f"{wd}/timeline.json", "w"))
open(f"{wd}/sync.txt", "w").write("\n".join(offv) + "\n")
print(name, f"{TOTAL:.2f}s", len(segs), "segments", len(ev), "captions", ("aligned" if ALIGNED else "WHISPER TIMES (run align.py)"),
      f"| {len(offv)} off voice" + (f" ({', '.join(offv[:6])})" if offv else ""), "->", ", ".join(os.path.basename(o) for o in outs))
