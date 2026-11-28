#!/usr/bin/env python3
"""Dating POV edit — picture and sound cut (base video for the HyperFrames gag layer).
Usage: cut.py edit.json            (run from the project folder)
Writes work/base.mp4 (1080x1920, graded, cut, dialogue levelled) and work/map.json (piece -> output times,
crop geometry, words with output times and speaker) for overlay.py.

edit.json:
  name, fps (30), crop_w (source px of the 9:16 window; default = source height * 9/16)
  sources: {"v1": {"file": "src/v1.mp4", "asr": "src/v1_asr.json", "grade": "night"|"dark"|"none"}}
  speakers: [[src, t0, t1, "he"|"she"], ...]   word speaker by source time (default "he")
  fix: {"asr word": "replacement"}  drop_words: [...]  hide: [[src, t0, t1], ...] words never captioned
  pieces: [{src, a, b,                      source seconds
            speed (1), vol (1),             speed>1: sped-up travel, audio atempo, no captions
            cx (crop centre x, source px), zoom (1) + zy (0..1 vertical anchor of the zoomed window),
            push [z0, z1] slow push over the piece, freeze (s, held last frame, silent),
            grade (overrides the source grade), nosub, in/out: "black" | "cut"}]
Grades: none, night (light lift), dark (strong lift), black (near-black close-ups: lift + blur + grain).
"""
import json, os, re, subprocess, sys
P = os.getcwd()
E = json.load(open(sys.argv[1]))
W, H, FPS = 1080, 1920, E.get("fps", 30)
XF = E.get("xfade", 0.1)
GRADES = {  # range-expanded curves; hqdn3d first so the lift does not amplify sensor noise
    "none": "",
    "night": "hqdn3d=3:2:5:4,curves=all='0/0 0.05/0.09 0.22/0.32 0.55/0.66 1/1',eq=saturation=1.1",
    "dark": "hqdn3d=8:6:10:8,curves=all='0/0 0.02/0.12 0.06/0.36 0.15/0.6 0.4/0.84 1/1',eq=saturation=1.15",
    # near-black close-ups (faces under one street lamp): lift + soft blur + fine grain; a harder lift turns
    # the 8-bit macroblocks into posterized 'lava', grain dithers them away
    "black": "hqdn3d=6:5:12:10,curves=all='0/0 0.02/0.14 0.05/0.34 0.12/0.56 0.35/0.8 1/1',eq=saturation=0.85,gblur=sigma=1.0,noise=alls=8:allf=t",
}
def run(c): subprocess.run(c, check=True)
def dur(f): return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", f]))
def probe(f):
    w, h = subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", f]).decode().strip().split(",")[:2]
    return int(w), int(h)
def atempo(s):
    out = []
    while s > 2.0: out.append("atempo=2.0"); s /= 2.0
    while s < 0.5: out.append("atempo=0.5"); s /= 0.5
    return out + [f"atempo={s:.4f}"]

wd = f"{P}/work/{E['name']}"; os.makedirs(wd, exist_ok=True)
srcs = E["sources"]; words = {}
for k, s in srcs.items():
    s["w"], s["h"] = probe(f"{P}/{s['file']}")
    ws = [w for seg in json.load(open(f"{P}/{s['asr']}")) for w in seg["w"]] if s.get("asr") else []
    words[k] = ws
spk = E.get("speakers", []); hide = E.get("hide", [])
def speaker(src, t):
    for s_, a, b, who in spk:
        if s_ == src and a <= t < b: return who
    return "he"

vl, al, mp, subs, t_out = [], [], [], [], 0.0
for i, q in enumerate(E["pieces"]):
    s = srcs[q["src"]]; f = f"{P}/{s['file']}"; SW, SH = s["w"], s["h"]
    a, b = q["a"], q["b"]; d = b - a; sp = q.get("speed", 1.0); fz = q.get("freeze", 0.0)
    cw = E.get("crop_w") or int(round(SH * 9 / 16 / 2) * 2)
    z = q.get("zoom", 1.0); zw, zh = int(cw / z) // 2 * 2, int(SH / z) // 2 * 2
    cx = q.get("cx", SW / 2); x0 = int(min(max(cx - zw / 2, 0), SW - zw))
    y0 = int((SH - zh) * q.get("zy", 0.5))
    g = GRADES[q.get("grade", s.get("grade", "night"))]   # piece grade overrides the source grade
    vf = ["scale=in_range=tv:out_range=pc", "format=yuv444p"] + ([g] if g else [])
    vf += [f"crop={zw}:{zh}:{x0}:{y0}"]
    if q.get("push"):
        z0, z1 = q["push"]; n = max(1, round(d / sp * FPS))
        vf += [f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}", f"scale={W*2}:{H*2}:flags=lanczos",
               f"zoompan=z='{z0}+({z1}-{z0})*on/{n}':x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*0.3':d=1:s={W}x{H}:fps={FPS}"]
    else:
        vf += [f"setpts=(PTS-STARTPTS)/{sp}", f"fps={FPS}", f"scale={W}:{H}:flags=lanczos"]
    vf += ["unsharp=5:5:0.45:5:5:0.0"]
    od = d / sp + fz
    if fz > 0: vf += [f"tpad=stop_mode=clone:stop_duration={fz}"]
    if q.get("in") == "black": vf += ["fade=t=in:st=0:d=0.25:color=black"]
    if q.get("out") == "black": vf += [f"fade=t=out:st={od-0.25:.3f}:d=0.25:color=black"]
    vf += ["scale=out_range=tv", "format=yuv420p", "setsar=1"]
    v = f"{wd}/v{i:03d}.mkv"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a:.3f}", "-t", f"{d:.3f}", "-i", f, "-an", "-vf", ",".join(vf),
         "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-t", f"{od:.3f}", v])
    real = dur(v)
    # audio: piece extended by XF/2 each side, faded, overlap-mixed at its output time (crossfaded joins)
    h = XF / 2 if sp == 1.0 else 0.0
    a0 = max(0.0, a - h) if i > 0 else a; ad = d + (a - a0) + h
    vol = q.get("vol", 1.0 if sp == 1.0 else 0.45)
    af = ["aresample=48000", "aformat=channel_layouts=stereo", f"volume={vol}"] + (atempo(sp) if sp != 1.0 else [])
    od_a = ad / sp
    af += [f"afade=t=in:st=0:d={XF}", f"afade=t=out:st={max(0, od_a - XF):.3f}:d={XF}"]
    aw = f"{wd}/a{i:03d}.wav"
    run(["ffmpeg", "-v", "error", "-y", "-ss", f"{a0:.3f}", "-t", f"{ad:.3f}", "-i", f, "-vn", "-af", ",".join(af), aw])
    al.append((aw, t_out - (a - a0) / sp))
    if sp == 1.0 and not q.get("nosub"):
        for w in words[q["src"]]:
            if a - 0.05 <= w[0] < b - 0.05 and not any(h_[0] == q["src"] and h_[1] <= w[0] < h_[2] for h_ in hide):
                subs.append({"t": round(t_out + max(0.0, w[0] - a), 3), "e": round(t_out + min(w[1], b) - a, 3),
                             "w": w[2].strip(), "who": speaker(q["src"], w[0]), "src": q["src"], "st": w[0]})
    scale = W / zw
    mp.append({"i": i, "src": q["src"], "a": a, "b": b, "speed": sp, "out": round(t_out, 3), "dur": round(real, 3),
               "freeze": fz, "x0": x0, "y0": y0, "scale": scale})
    vl.append(f"file '{v}'"); t_out += real

TOTAL = t_out
open(f"{wd}/vlist.txt", "w").write("\n".join(vl) + "\n")
ins = sum((["-i", f] for f, _ in al), [])
fl = [f"[{n}:a]adelay={max(0, int(st * 1000))}|{max(0, int(st * 1000))}[p{n}]" for n, (_, st) in enumerate(al)]
fl.append(f"anullsrc=r=48000:cl=stereo,atrim=0:{TOTAL:.3f}[z]")
fl.append("[z]" + "".join(f"[p{n}]" for n in range(len(al))) + f"amix=inputs={len(al)+1}:normalize=0,atrim=0:{TOTAL:.3f}[o]")
run(["ffmpeg", "-v", "error", "-y", *ins, "-filter_complex", ";".join(fl), "-map", "[o]", "-c:a", "pcm_f32le", f"{wd}/dia_raw.wav"])
# dialogue: rumble cut, light denoise, level the quiet voice up to the loud one, then platform loudness
run(["ffmpeg", "-v", "error", "-y", "-i", f"{wd}/dia_raw.wav", "-af",
     "highpass=f=80,afftdn=nr=10:nf=-40,dynaudnorm=f=150:g=11:p=0.9:m=12,loudnorm=I=-14:TP=-1.5:LRA=9",
     "-ar", "48000", f"{wd}/dia.wav"])
run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", f"{wd}/vlist.txt", "-i", f"{wd}/dia.wav",
     "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-crf", "14", "-preset", "medium", "-pix_fmt", "yuv420p",
     "-c:a", "aac", "-b:a", "256k", "-t", f"{TOTAL:.3f}", "-movflags", "+faststart", f"{P}/work/base.mp4"])
fix = E.get("fix", {}); drop = set(E.get("drop_words", []))
for s_ in subs:
    c = re.sub(r"[^\w\-]+", "", s_["w"].lower()).strip("-")
    s_["c"] = fix.get(c, c)
subs = [s_ for s_ in subs if s_["c"] and s_["c"] not in drop]
json.dump({"total": round(TOTAL, 3), "W": W, "H": H, "fps": FPS, "pieces": mp, "words": subs},
          open(f"{P}/work/map.json", "w"), ensure_ascii=False, indent=1)
print(f"{E['name']}: {TOTAL:.2f}s, {len(mp)} pieces, {len(subs)} caption words")
