import sys, json
from faster_whisper import WhisperModel
m = WhisperModel(sys.argv[3], device="cpu", compute_type="int8", cpu_threads=4)
import numpy as np, subprocess
audio = np.frombuffer(subprocess.run(["ffmpeg","-v","error","-i",sys.argv[1],"-ac","1","-ar","16000","-f","f32le","-"],capture_output=True).stdout, np.float32)
segs, info = m.transcribe(audio, language=(sys.argv[4] if len(sys.argv)>4 else None), word_timestamps=True, vad_filter=True, beam_size=5, condition_on_previous_text=False)
print("lang", info.language, info.language_probability, file=sys.stderr)
out = []
for s in segs:
    out.append({"s": s.start, "e": s.end, "t": s.text, "w": [[w.start, w.end, w.word, w.probability] for w in s.words]})
    print(f"{s.start:7.2f} {s.end:7.2f} {s.text}", file=sys.stderr)
json.dump(out, open(sys.argv[2], "w"), ensure_ascii=False)
