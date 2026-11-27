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
  nosub       true = no captions for this piece
  impact      [offsets] 2-frame white impact frames      mstop/mresume  silence / bring back the music bed here
Clip keys: name, aspect (picture w/h, default 0.82), music {file, start, gain, stop:[t_out...], resume:[t_out...], fade_out},
           fix {asr_word: "replacement"}, drop_words [...]
"""
import json, subprocess, sys, os, re
import numpy as np

PROJ = os.environ.get("PROJ", os.getcwd())
SRC = os.environ.get("SRC", f"{PROJ}/src/ep.mp4")
SFXD = "/root/.claude/skills/ghost-editor/library/sfx/"
W, H, FPS = 1080, 1920, 30
SW, SH = 1024, 576
clip = json.load(open(sys.argv[1])); name = clip["name"]
PH = int(round(W / clip.get("aspect", 0.82) / 2) * 2)
CW = int(round(SH * W / PH / 2) * 2)
TOP = (H - PH) // 2
shots = json.load(open(f"{PROJ}/work/shots.json"))
asr = json.load(open(f"{PROJ}/src/ep_asr.json"))
words = [w for s in asr for w in s["w"]]
cuts = sorted({s["a"] for s in shots} | {shots[-1]["b"]})
wd = f"{PROJ}/work/{name}"; os.makedirs(wd, exist_ok=True)

def run(cmd): subprocess.run(cmd, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))

def face_cx(a, b):
    m = (a + b) / 2
    sh = next((s for s in shots if s["a"] <= m < s["b"]), None)
    if not sh or not sh["faces"]: return SW / 2
    big = max(f[3] for f in sh["faces"])
    fs = [f for f in sh["faces"] if f[3] >= big * 0.75]
    if len({round(f[1] / 150) for f in fs}) > 1: fs = [max(fs, key=lambda f: f[3])]
    return sum(f[1] for f in fs) / len(fs)

# Split pieces at shot cuts (video side) so each shot gets its own crop; effects stay on the right sub-piece.
segs = []
for p in clip["pieces"]:
    a, b = p["a"], p["b"]; v0 = p.get("v", a); d = b - a
    inner = [c - v0 for c in cuts if v0 + 0.05 < c < v0 + d - 0.05] if "cx" not in p else []
    edges = [0.0] + inner + [d]
    parts = [(x, y) for x, y in zip(edges[:-1], edges[1:]) if y - x >= 0.1] or [(0.0, d)]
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
        q["cx"] = p.get("cx", face_cx(q["v"], q["v"] + (y - x)))
        segs.append(q)

vlist, alist, t_out, subs, sfx_abs, pos, mstops, mresumes = [], [], 0.0, [], [], [], [], []
for i, q in enumerate(segs):
    a, b, v = q["a"], q["b"], q["v"]; d = b - a
    sp = q.get("speed", 1.0); fz = q.get("freeze", 0.0)
    od = d / sp + fz
    x = int(min(max(q["cx"] - CW / 2, 0), SW - CW))
    f = [f"crop={CW}:{SH}:{x}:0", f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}"]
    z0, z1 = q.get("zoom", [1, 1]); whip = q.get("in") == "whip"
    if z0 != 1 or z1 != 1 or whip:
        n = max(1, round(d / sp * FPS))
        zexpr = f"{z0}+({z1}-{z0})*on/{n}"
        if whip: zexpr = f"if(lt(on,5),({zexpr})*(1.3-0.3*on/5),{zexpr})"   # snap-in over 5 frames
        f += [f"scale={W*2}:{PH*2}:flags=lanczos",
              f"zoompan=z='{zexpr}':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={W}x{PH}:fps={FPS}"]
    else:
        f += [f"scale={W}:{PH}:flags=lanczos"]
    if q.get("shake"):
        s0, sd = q.get("shake_at", 0.0), q["shake"]
        amp = f"(between(t,{s0},{s0+sd})*18*exp(-4*(t-{s0})))"
        f += [f"scale={int(W*1.05)//2*2}:{int(PH*1.05)//2*2}",
              f"crop={W}:{PH}:x='(iw-ow)/2+{amp}*sin(t*71)':y='(ih-oh)/2+{amp}*cos(t*53)'"]
    f += ["unsharp=5:5:0.5:5:5:0.0", "eq=contrast=1.05:saturation=1.12"]
    for o in q.get("impact", []):   # 2-frame white impact frame at offset o (output seconds inside the piece)
        f += [f"drawbox=x=0:y=0:w=iw:h=ih:color=white@0.9:t=fill:enable='between(t,{o},{o+0.067})'"]
    if fz > 0: f += [f"tpad=stop_mode=clone:stop_duration={fz}"]
    tin, tout = q.get("in", "cut"), q.get("out", "cut")
    if tin == "flash": f += ["fade=t=in:st=0:d=0.28:color=white"]
    if tin == "black": f += ["fade=t=in:st=0:d=0.22:color=black"]
    if tout == "black": f += [f"fade=t=out:st={od-0.22:.3f}:d=0.22:color=black"]
    if tout == "flash": f += [f"fade=t=out:st={od-0.12:.3f}:d=0.12:color=white"]
    f += [f"pad={W}:{H}:0:{TOP}:black", "setsar=1", "format=yuv420p"]
    vf = f"{wd}/v{i:03d}.mkv"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{v:.3f}", "-t", f"{d:.3f}", "-i", SRC, "-an",
         "-vf", ",".join(f), "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-t", f"{od:.3f}", vf])
    real = dur(vf)
    # audio for the piece
    af = f"{wd}/a{i:03d}.wav"; vol = q.get("vol", 1.0) if sp == 1.0 else 0.0
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", SRC, "-vn",
         "-af", f"aresample=48000,aformat=channel_layouts=stereo,volume={vol},afade=t=in:st=0:d=0.012,"
                f"afade=t=out:st={max(0, d-0.015):.3f}:d=0.015,apad=whole_dur={real:.3f},atrim=0:{real:.3f}", af])
    if sp == 1.0 and vol >= 0.8 and not q.get("nosub"):
        for w in words:
            if a - 0.05 <= w[0] < b - 0.05: subs.append([t_out + max(0.0, w[0] - a), w[2]])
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
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{wd}/alist.txt", "-c", "pcm_s16le", f"{wd}/dia.wav"])

# --- captions (yellow, black outline, one word, quick pop) ---
fix = clip.get("fix", {}); drop = set(clip.get("drop_words", []))
def clean(s): return re.sub(r"[^\w\-]+", "", s.strip().lower()).strip("-")
ev = []
for k, (t, w) in enumerate(subs):
    c = clean(w)
    if not c or c in drop: continue
    rep = fix.get(c, c).split()
    nxt = subs[k + 1][0] if k + 1 < len(subs) else t + 0.5
    step = min(nxt - t, 0.9) / max(1, len(rep))
    ev += [(t + j * step, r) for j, r in enumerate(rep)]
def ts(t):
    cs = int(round(t * 100)); return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"
ass = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 2", "", "[V4+ Styles]",
       "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
       "Style: W,Montserrat ExtraBold,92,&H0028DCFF,&H0028DCFF,&H00000000,&H64000000,0,0,0,0,100,100,0,0,1,6,2,5,40,40,0,1",
       "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
for k, (t, w) in enumerate(ev):
    end = min(ev[k + 1][0] if k + 1 < len(ev) else t + 0.6, t + 0.9)
    end = max(end, t + 0.08)
    ass.append(f"Dialogue: 0,{ts(t)},{ts(end)},W,,0,0,0,,{{\\pos(540,{TOP + PH//2 + 40})\\fscx84\\fscy84\\t(0,70,\\fscx100\\fscy100)}}{w}")
open(f"{wd}/subs.ass", "w").write("\n".join(ass) + "\n")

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

out = f"{PROJ}/out/{name}.mp4"
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{wd}/vlist.txt", "-i", f"{wd}/mix.wav",
     "-map", "0:v", "-map", "1:a", "-vf", f"ass={wd}/subs.ass:fontsdir={os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")}",
     "-c:v", "libx264", "-crf", "18", "-preset", "medium", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
     "-t", f"{TOTAL:.3f}", "-movflags", "+faststart", out])
json.dump({"total": TOTAL, "pieces": [[round(p[0], 2), round(p[1], 2)] for p in pos], "sfx": sfx_abs}, open(f"{wd}/timeline.json", "w"))
print(name, f"{TOTAL:.2f}s", len(segs), "segments", len(ev), "words", len(sfx_abs), "sfx")
