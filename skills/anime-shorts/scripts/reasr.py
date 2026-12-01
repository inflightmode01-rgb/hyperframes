#!/usr/bin/env python3
"""Re-transcribe a stretch line by line: every VAD speech span (work/vad.json) separately, with a little air around it.
Whisper on a long noisy stretch (music, a fight, screams, a quiet girl's voice under the score) skips whole lines and the
captions go silent for 30 s. One short span at a time it hears them.
Usage: python3 reasr.py T0 T1 [--patch] [--model large-v3-turbo]
Prints each span and its words; --patch replaces the transcript words between T0 and T1 in src/ep_asr.json.
"""
import json, subprocess, sys
import numpy as np
from faster_whisper import WhisperModel

t0, t1 = float(sys.argv[1]), float(sys.argv[2]); patch = "--patch" in sys.argv
model = sys.argv[sys.argv.index("--model") + 1] if "--model" in sys.argv else "large-v3-turbo"
vad = [s for s in json.load(open("work/vad.json")) if s[1] > t0 and s[0] < t1]
m = WhisperModel(model, device="cpu", compute_type="int8", cpu_threads=4)
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", "src/ep.wav", "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                 capture_output=True).stdout, np.float32)
words = []
for a, b in vad:
    a0, b0 = max(0.0, a - 0.25), b + 0.25
    seg = x[int(a0 * 16000):int(b0 * 16000)]
    res, _ = m.transcribe(seg, language="ru", word_timestamps=True, beam_size=5, condition_on_previous_text=False,
                          no_speech_threshold=0.9, log_prob_threshold=-2.0)
    ws = [[round(w.start + a0, 2), round(w.end + a0, 2), " " + w.word.strip(), round(w.probability, 2)] for s in res for w in s.words]
    ws = [w for w in ws if w[2].strip()]
    print(f"{a:7.2f}-{b:7.2f}  " + (" ".join(w[2].strip() for w in ws) or "(nothing)"))
    words += ws
if patch:
    asr = json.load(open("src/ep_asr.json")); out = []
    for s in asr:
        keep = [w for w in s["w"] if not (t0 <= w[0] < t1)]
        if keep: out.append({"s": keep[0][0], "e": keep[-1][1], "t": "".join(w[2] for w in keep), "w": keep})
    if words: out.append({"s": words[0][0], "e": words[-1][1], "t": "".join(w[2] for w in words), "w": words})
    json.dump(sorted(out, key=lambda s: s["s"]), open("src/ep_asr.json", "w"), ensure_ascii=False)
    print("patched", len(words), "words")
