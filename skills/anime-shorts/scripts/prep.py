#!/usr/bin/env python3
"""Step 1. Prepare an episode in one command (run from an empty project folder):
    python3 prep.py part1.mp4 part2.mp4 ...      (parts in order; one file is fine)
Makes src/ep.mp4 + src/ep.wav, then in parallel: the transcript (src/ep_asr.json, ~1 min per minute of video on 4 CPU)
and VAD -> shots -> framing (work/vad.json, work/shots.json, work/framing.json, work/motion.npy). Steps already done
are skipped, so re-running after a crash continues. Prints the transcript as "seconds text" when done.
"""
import os, subprocess, sys

SK = os.path.dirname(os.path.abspath(__file__))
for d in ("src", "work", "clips", "out", "drafts"): os.makedirs(d, exist_ok=True)

def run(cmd, **kw): subprocess.run(cmd, check=True, **kw)

if not os.path.exists("src/ep.mp4"):
    parts = [os.path.abspath(p) for p in sys.argv[1:]]
    if not parts: sys.exit("usage: prep.py part1.mp4 [part2.mp4 ...]")
    # Phone recordings and re-saved files carry stream offsets (video starting at -1.0 s, audio at 0, per part different).
    # Stream-copy concat keeps those offsets and drifts picture against sound by up to ~1 s, and ep.wav (the transcript's
    # time base) then disagrees with the picture: captions early or late. Such parts are first rebuilt with both
    # streams trimmed to presentation time 0 and the audio padded to the picture.
    def probe(p):
        out = subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,start_time,duration",
                                       "-of", "csv=p=0", p]).decode().split()
        st = {}
        for l in out:
            k, s0, d = (l.split(",") + ["0", "0"])[:3]
            st.setdefault(k, (float(s0 or 0) if s0 != "N/A" else 0.0, float(d or 0) if d != "N/A" else 0.0))
        return st
    fixed = []
    for i, p in enumerate(parts):
        st = probe(p); (vs, vd), (as_, ad) = st.get("video", (0, 0)), st.get("audio", (0, 0))
        if abs(vs) > 0.005 or abs(as_) > 0.005 or abs((vs + vd) - (as_ + ad)) > 0.1:
            vlen = vd + min(vs, 0.0)   # picture from presentation time 0 to its end (pre-roll frames before 0 dropped)
            q = os.path.abspath(f"work/part{i:02d}.mp4"); fixed.append(f"{os.path.basename(p)} (video {vs:+.3f}s, audio {as_:+.3f}s)")
            if not os.path.exists(q):
                run(["ffmpeg", "-v", "error", "-y", "-i", p, "-filter_complex",
                     "[0:v]trim=start=0,setpts=PTS-STARTPTS[v];[0:a]atrim=start=0,asetpts=PTS-STARTPTS,"
                     f"aresample=48000:async=1:first_pts=0,apad=whole_dur={vlen:.3f}[a]", "-map", "[v]", "-map", "[a]",
                     "-t", f"{vlen:.3f}",
                     "-c:v", "libx264", "-crf", "12", "-preset", "veryfast", "-pix_fmt", "yuv420p",
                     "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", q + ".tmp.mp4"])
                os.replace(q + ".tmp.mp4", q)
            parts[i] = q
    if fixed and len(fixed) < len(parts):   # mixed: rebuild every part so the stream-copy concat sees one format
        for i, p in enumerate(parts):
            if not p.endswith(f"part{i:02d}.mp4"):
                q = os.path.abspath(f"work/part{i:02d}.mp4")
                run(["ffmpeg", "-v", "error", "-y", "-i", p, "-c:v", "libx264", "-crf", "12", "-preset", "veryfast",
                     "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2", q]); parts[i] = q
    if fixed: print("re-synced parts with stream offsets:", "; ".join(fixed))
    open("work/list.txt", "w").write("".join(f"file '{p}'\n" for p in parts))
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", "work/list.txt", "-c", "copy", "src/ep.mp4"])
    st = probe("src/ep.mp4")
    if abs(st["video"][0] - st["audio"][0]) > 0.05:
        sys.exit(f"src/ep.mp4: video starts at {st['video'][0]:.3f}s, audio at {st['audio'][0]:.3f}s - out of sync")
if not os.path.exists("src/ep.wav"):
    run(["ffmpeg", "-v", "error", "-y", "-i", "src/ep.mp4", "-ac", "1", "-ar", "16000", "src/ep.wav"])

jobs = []
if not os.path.exists("src/ep_asr.json"):
    jobs.append(subprocess.Popen([sys.executable, f"{SK}/asr.py", "src/ep.wav", "src/ep_asr.json", "large-v3-turbo", "ru"],
                                 stderr=open("work/asr.log", "w")))
if not os.path.exists("work/framing.json"):
    script = (f"[ -f work/vad.json ] || {sys.executable} {SK}/vad.py src/ep.wav; "
              f"[ -f work/shots.json ] || /root/cv4/bin/python {SK}/shots.py; {sys.executable} {SK}/analyze.py")
    env = dict(os.environ)   # detectors already downloaded: no Hugging Face API calls (anonymous rate limit)
    if os.path.isdir(os.path.expanduser("~/.cache/huggingface/hub/models--deepghs--anime_face_detection")): env["HF_HUB_OFFLINE"] = "1"
    jobs.append(subprocess.Popen(["bash", "-c", script], stdout=open("work/analysis.log", "w"), stderr=subprocess.STDOUT, env=env))
for j in jobs: j.wait()
bad = [j.args for j in jobs if j.returncode]
if bad: sys.exit(f"failed: {bad} (see work/asr.log, work/analysis.log)")
if not os.path.exists("work/words.json"):   # exact word times for the captions (forced alignment, ~1 min)
    run([sys.executable, f"{SK}/align.py"], stderr=open("work/align.log", "w"))
run([sys.executable, "-c", "import json\nfor s in json.load(open('src/ep_asr.json')): print(int(s['s']), s['t'].strip()[:110])"])
print("ready: src/ep_asr.json, work/vad.json, work/shots.json, work/framing.json")
