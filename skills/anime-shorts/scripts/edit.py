#!/usr/bin/env python3
"""Anime short editor v2 — directed cut: transitions, punch-ins, shake, speed, freeze, L-cuts, music bed, SFX.
Usage: edit2.py clips/NAME.json
Piece keys (times in source seconds):
  a, b        audio (and default video) span            v      video start if different (L/J-cut, reaction over line)
  cx          crop centre x (source px; default: face)  zoom   [z0, z1] push over the piece (1 = no zoom)
  in          cut | flash | black | whip               out    cut | black | flash
  shake       seconds of decaying shake from the start  shake_at  offset of the shake inside the piece
  speed       <1 slow motion (dialogue muted)           freeze seconds of held last frame
  vol         dialogue/source gain (1 = normal, 0.35 = ambience)
  sfx         [[name, offset_in_piece_at_peak, gain_db], ...]
  nosub       true = no captions for this piece     zy     punch-in vertical anchor (0 top, 0.5 centre): zoom 1.25 + zy 0 hides burnt-in titles
  frame       crop | pan | fit | full: force the framing (default: work/framing.json from analyze.py)
  cw, cx0, cx1  fit width / pan start and end centre (source px)
  full        = frame full (whole 16:9 frame letterboxed in the picture)   cap_low  captions under a full-frame card
  impact      [offsets] 2-frame white impact frames      mstop/mresume  silence / bring back the music bed here
Clip keys: name, aspect (picture w/h, default 0.82), music {file, start, gain, stop:[t_out...], resume:[t_out...], fade_out},
           fix {asr_word: "replacement"}, drop_words [...],
           reframe [[src_t0, src_t1, {"cx": 450} | {"frame": "full"} | {"cx": 470, "cw": 560}]] per-shot framing fixes,
           variants ["Kawa", "InFlight"] -> out/NAME_Kawa.mp4 (original) + out/NAME_InFlight.mp4 (unique double),
           uniq {flip, zoom, hue, sat, bright, gamma, grain, speed, sub_size, sub_dy} overrides for the double, flip false,
           notes [[src_t0, src_t1, "Нелюдям вход запрещён"]] translate on-screen writing (boxed, picture bottom),
           title "hook line\\nwith *yellow* words" (top bar, whole clip), title_alt (the double's title), part "Часть 1",
           next "Продолжение — *часть 2*" (bottom bar, last 3 s),
           posts {"Kawa": {"text": "...", "tags": ["#a", ...]}, "InFlight": {...}} -> out/NAME_VAR.txt (text + up to 5 tags)
"""
import json, subprocess, sys, os, re, hashlib
import numpy as np

PROJ = os.environ.get("PROJ", os.getcwd())
SRC = os.environ.get("SRC", f"{PROJ}/src/ep.mp4")
SFXD = "/root/.claude/skills/ghost-editor/library/sfx/"
W, H = 1080, 1920
clip = json.load(open(sys.argv[1])); name = clip["name"]
_w, _h, _r = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", SRC]).decode().strip().split(",")[:3]
SW, SH = int(_w), int(_h)
FPS = clip.get("fps") or round(eval(_r), 3)   # keep the source cadence (24 fps anime -> no judder)
# Layout measured on a phone (Samsung A55, TikTok): the app fills the height and crops ~4 % per side; the top ~215 px sit
# under the status bar and the «Подписки / Рекомендации» tabs, the bottom ~320 px under the nickname and description, the
# right column x > 905 (y 1040-1750) under the buttons. So: hook title 230-390, picture 410-1600, nothing below 1600.
LAYOUT = {"top": 410, "height": 1190}
LAYOUT.update(clip.get("layout", {}))
PH = int(LAYOUT["height"]) // 2 * 2
CW = int(round(SH * W / PH / 2) * 2)
TOP = int(LAYOUT["top"])
shots = json.load(open(f"{PROJ}/work/shots.json"))
asr = json.load(open(f"{PROJ}/src/ep_asr.json"))
words = [w for s in asr for w in s["w"]]
for t0, t1, txt in clip.get("texts", []):   # the line really spoken from t0 to t1 (audio onset/offset): replaces the
    inside = [w for w in words if t0 - 0.4 <= w[0] < t1]   # ASR words there, spread by length (fixes misheard words and
    a0, b0 = t0, t1; toks = txt.split(); L = sum(len(x) + 1 for x in toks); acc = 0.0; new = []   # stretched word starts)
    for x in toks:
        s = a0 + (b0 - a0) * acc / L; acc += len(x) + 1; new.append([s, a0 + (b0 - a0) * acc / L, x, 1.0])
    words = sorted([w for w in words if not (t0 - 0.4 <= w[0] < t1)] + new, key=lambda w: w[0])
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
            e = {"mode": o.get("frame", "crop"), "cx": o.get("cx", SW / 2)}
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
        if k > 0: q["in"] = "cut"; q.pop("sfx_in", None)
        if k < len(parts) - 1: q["out"] = "cut"; q["freeze"] = 0
        q["sfx"] = [s for s in p.get("sfx", []) if x <= s[1] < y or (k == len(parts) - 1 and s[1] >= y)]
        q["sfx"] = [[s[0], s[1] - x, s[2]] for s in q["sfx"]]
        if "shake" in p:
            sa = p.get("shake_at", 0.0) - x
            if 0 <= sa < y - x: q["shake_at"] = sa
            else: q.pop("shake", None)
        if "zoom" in p:  # keep a continuous push across sub-pieces
            z0, z1 = p["zoom"]; q["zoom"] = [z0 + (z1 - z0) * x / d, z0 + (z1 - z0) * y / d]
        q["fr"] = framing(q["v"], q["v"] + (y - x), p)
        segs.append(q)

vlist, alist, alist_xf, t_out, subs, sfx_abs, pos, mstops, mresumes = [], [], [], 0.0, [], [], [], [], []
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
    z0, z1 = q.get("zoom", [1, 1]); whip = q.get("in") == "whip"
    if mode in ("fit", "full"):
        pass
    elif z0 != 1 or z1 != 1 or whip:
        n = max(1, round(d / sp * FPS))
        zexpr = f"{z0}+({z1}-{z0})*on/{n}"
        if whip: zexpr = f"if(lt(on,5),({zexpr})*(1.3-0.3*on/5),{zexpr})"   # snap-in over 5 frames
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
    ycap = TOP + PH - (PH - int(W * SH / SW)) // 4 + 10 if q.get("cap_low") else TOP + int(PH * 0.45)   # a little above centre: the button column starts at y ~1040
    for n0, n1, ntxt in clip.get("notes", []):
        o0, o1 = max(n0, v), min(n1, v + d)
        if o1 - o0 > 0.1: notes_ev.append([t_out + (o0 - v) / sp, t_out + (o1 - v) / sp, ntxt])
    if sp == 1.0 and vol >= 0.8 and not q.get("nosub"):
        for w in words:
            if a - 0.05 <= w[0] < b - 0.05: subs.append([t_out + max(0.0, w[0] - a), w[2], ycap])
    if clip.get("sfx", False):   # off by default: the user adds sound and music himself
        if tin == "flash": sfx_abs.append(["cinematic-film-flash", t_out, -16])
        if tin == "whip": sfx_abs.append(["whoosh-2", t_out, -15])
        for s in q.get("sfx", []): sfx_abs.append([s[0], t_out + s[1], s[2]])
    if q.get("mstop"): mstops.append(t_out)
    if q.get("mresume"): mresumes.append(t_out)
    pos.append((t_out, real)); vlist.append(f"file '{vf}'"); alist.append(f"file '{af}'"); t_out += real
TOTAL = t_out
open(f"{wd}/vlist.txt", "w").write("\n".join(vlist) + "\n")
open(f"{wd}/alist.txt", "w").write("\n".join(alist) + "\n")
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
def clean(s): return re.sub(r"[^\w\-]+", "", s.strip().lower()).strip("-")
ev = []
for k, (t, w, yc) in enumerate(subs):
    c = clean(w)
    if not c or c in drop: continue
    rep = fix.get(c, c).split()
    nxt = subs[k + 1][0] if k + 1 < len(subs) else t + 0.5
    step = min(nxt - t, 0.9) / max(1, len(rep))
    ev += [(t + j * step, r, yc) for j, r in enumerate(rep)]
# group into 1-2 word chunks: join two words when both are short and close in time
grp = []; k = 0
while k < len(ev):
    t0, w0, y0 = ev[k]
    if k + 1 < len(ev) and len(w0) + len(ev[k + 1][1]) <= 13 and ev[k + 1][0] - t0 < 0.45 and ev[k + 1][2] == y0 and clip.get("words_per_sub", 2) >= 2:
        grp.append((t0, w0 + " " + ev[k + 1][1], y0)); k += 2
    else:
        grp.append((t0, w0, y0)); k += 1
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
           "Style: P,Montserrat ExtraBold,44,&H0028DCFF,&H0028DCFF,&HB4000000,&H00000000,0,0,0,0,100,100,2,0,3,10,0,7,40,40,0,1",
           "Style: X,Montserrat ExtraBold,48,&H00FFFFFF,&H00FFFFFF,&HB4000000,&H00000000,0,0,0,0,100,100,0,0,3,14,0,5,40,40,0,1",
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
    if part:
        end_p = TOTAL / z_speed(z) - (3.0 if nxt else 0)
        ass.append(f"Dialogue: 1,{ts(0)},{ts(end_p)},P,,0,0,0,,{{\\pos({90:.0f},{ptop + 30:.0f})}}{bar_text(part.upper())}")
    for n0, n1, ntxt in notes_ev:   # translation of on-screen writing: boxed, near the bottom of the picture
        ass.append(f"Dialogue: 2,{ts(n0)},{ts(n1)},N,,0,0,0,,{{\\pos(540,{pbot - 230:.0f})}}{bar_text(ntxt)}")
    if nxt:
        e = TOTAL / z_speed(z)
        ass.append(f"Dialogue: 1,{ts(e - 3.0)},{ts(e)},X,,0,0,0,,{{\\pos(540,{pbot - 110:.0f})\\fad(150,0)}}{bar_text(nxt)}")
    for k, (t, w, yc) in enumerate(ev):
        end = min(ev[k + 1][0] if k + 1 < len(ev) else t + 0.6, t + 0.9)
        end = max(end, t + 0.08)
        ass.append(f"Dialogue: 0,{ts(t)},{ts(end)},W,,0,0,0,,{{\\pos(540,{yc + dy})\\fscx84\\fscy84\\t(0,70,\\fscx100\\fscy100)}}{w}")
    open(path, "w").write("\n".join(ass) + "\n")
def z_speed(z): return 1.0   # captions are burnt before the speed change: times stay in clip time
write_ass(f"{wd}/subs.ass", title=clip.get("title"))

# --- SFX placed by measured peak ---
def peak(fn):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", SFXD + fn + ".wav", "-ac", "1", "-ar", "8000", "-f", "f32le", "-"], capture_output=True).stdout
    x = np.abs(np.frombuffer(raw, np.float32)); return float(np.argmax(x)) / 8000 if len(x) else 0.0
inputs, ch, labs = ["-i", f"{wd}/dia.wav"], [], []
ch.append(f"[0:a]asplit=2[dia][key]")
m = clip.get("music") if clip.get("sfx", False) else None
if m:
    inputs += ["-i", m["file"]]
    g = 10 ** (m.get("gain", -19) / 20)
    vexpr = f"{g}"
    m.setdefault("stop", []); m["stop"] = m["stop"] + mstops; m["resume"] = m.get("resume", []) + mresumes
    for t0 in m.get("stop", []):   # silence the bed from t0 until the next resume (or the end)
        t1 = min([r for r in m.get("resume", []) if r > t0] + [TOTAL + 5])
        vexpr += f"*(1-between(t,{t0},{t1}))"
    ch.append(f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim={m.get('start',0)}:{m.get('start',0)+TOTAL+1},asetpts=PTS-STARTPTS,"
              f"volume='{vexpr}':eval=frame,afade=t=in:st=0:d=0.4,afade=t=out:st={TOTAL-m.get('at',0)-m.get('fade_out',1.2):.2f}:d={m.get('fade_out',1.2)},adelay={int(m.get('at',0)*1000)}|{int(m.get('at',0)*1000)},apad[mb]")
    ch.append("[mb][key]sidechaincompress=threshold=0.04:ratio=5:attack=30:release=350[mus]"); labs.append("[mus]")
else:
    ch.append("[key]anullsink")
for n, (fn, t, gdb) in enumerate(sfx_abs):
    st = max(0.0, t - peak(fn)); ms = int(st * 1000); idx = len(inputs) // 2
    inputs += ["-i", SFXD + fn + ".wav"]
    ch.append(f"[{idx}:a]aresample=48000,aformat=channel_layouts=stereo,volume={gdb}dB,adelay={ms}|{ms}[s{n}]"); labs.append(f"[s{n}]")
ch.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{TOTAL:.3f}[base]")
ch.append("[base][dia]" + "".join(labs) + f"amix=inputs={len(labs)+2}:normalize=0,atrim=0:{TOTAL:.3f},alimiter=limit=0.95[pre]")
run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(ch), "-map", "[pre]", "-ar", "48000", f"{wd}/mix_pre.wav"])
run(["ffmpeg", "-v", "error", "-y", "-i", f"{wd}/mix_pre.wav", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", f"{wd}/mix.wav"])

# --- final files: the original (suffix Kawa) and a unique double (suffix InFlight) ---
# The double is the same cut made different enough for TikTok's duplicate detection: mirrored picture, 5 % punch-in,
# a slightly different grade, a light fixed grain pattern (temporal grain would cost ~20x the bitrate), 2 % faster with the pitch moved with it (new audio fingerprint, still in
# sync), captions a little smaller and lower, different encode settings, no metadata. Clip key "uniq" overrides any value;
# "flip": false keeps the picture unmirrored (on-screen writing that must stay readable).
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
UNIQ = {"flip": True, "zoom": 1.05, "hue": 4, "sat": 1.07, "bright": 0.015, "gamma": 0.97, "grain": 4, "speed": 1.02,
        "sub_size": 86, "sub_dy": 34}
UNIQ.update(clip.get("uniq", {}))
if "flip" in clip: UNIQ["flip"] = clip["flip"]
outs = []
for var in clip.get("variants", ["Kawa", "InFlight"]):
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
        txt = ["TikTok:", post["text"].strip() + " " + " ".join(post["tags"][:5]), "",
               "YouTube Shorts (заголовок):", post.get("yt", post["text"]).strip(), "",
               "YouTube Shorts (описание):", " ".join(post["tags"][:5])]
        if clip.get("when"): txt += ["", "Когда выкладывать: " + clip["when"]]
        open(out[:-4] + ".txt", "w").write("\n".join(txt) + "\n")
    outs.append(out)
json.dump({"total": TOTAL, "pieces": [[round(p[0], 2), round(p[1], 2)] for p in pos], "sfx": sfx_abs}, open(f"{wd}/timeline.json", "w"))
print(name, f"{TOTAL:.2f}s", len(segs), "segments", len(ev), "words", len(sfx_abs), "sfx", "->", ", ".join(os.path.basename(o) for o in outs))
