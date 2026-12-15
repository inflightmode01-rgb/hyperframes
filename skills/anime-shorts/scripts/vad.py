#!/usr/bin/env python3
"""Where does anyone speak? Silero VAD (bundled with faster-whisper) over the whole episode, independent of the
transcript. Whisper drops short words, interjections and overlapping lines, so a cut placed between ASR words can
still land in the middle of a word. scene2pieces never cuts inside these spans and check.py fails any cut inside one.
Usage: python3 vad.py src/ep.wav            -> work/vad.json  [[start, end], ...] seconds
"""
import json, subprocess, sys
import numpy as np
from faster_whisper.vad import VadOptions, get_speech_timestamps

wav = sys.argv[1] if len(sys.argv) > 1 else "src/ep.wav"
x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", wav, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
                                 capture_output=True).stdout, np.float32)
# threshold 0.5: speech, not the music bed (0.3 marks most of an anime soundtrack as speech); 80 ms gaps split lines
opts = VadOptions(threshold=0.5, min_speech_duration_ms=60, min_silence_duration_ms=80, speech_pad_ms=30)
ts = get_speech_timestamps(x, opts)
spans = [[round(t["start"] / 16000, 3), round(t["end"] / 16000, 3)] for t in ts]
json.dump(spans, open("work/vad.json", "w"))
print(len(spans), "speech spans,", round(sum(b - a for a, b in spans), 1), "s of speech")
