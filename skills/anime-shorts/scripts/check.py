#!/usr/bin/env python3
"""Hard-rule gate for a batch of clips from one episode. Run before rendering and fix every ERROR.
Usage: python3 check.py clips/a.json clips/b.json ...
Checks
  ERROR  a cut lands inside a word (a line is clipped)
  WARN   less than `pad` (0.3 s) of air before/after a phrase at a cut
  ERROR  pieces of one clip go back in time (one clip = one continuous scene, chronological)
  WARN   a jump of more than 25 s between pieces (still the same scene?)
  ERROR  two clips share source time (clips must not overlap or repeat each other)
  WARN   a clip shorter than 45 s
  ERROR  a variant (Kawa / InFlight) without its own description, more than 5 tags, or a description/tag set
         repeated in another file (every posted video gets a unique short text and tags)
"""
import json, os, sys
from common import load_clip

P = os.environ.get("PROJ", os.getcwd())
# word edges: the forced alignment (align.py) when present, whisper otherwise (its edges run up to 0.8 s off)
_wf = f"{P}/work/words.json"
asr = json.load(open(_wf if os.path.exists(_wf) else f"{P}/src/ep_asr.json")); words = [w for s in asr for w in s["w"]]
errors = 0; spans = []; texts = []
import subprocess, numpy as np
WAV = f"{P}/src/ep.wav"
def quiet_at(t):
    """True when the audio around t is quiet (whisper stretches word ends into silence: trust the waveform)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{max(0, t - 0.6):.3f}", "-t", "1.2", "-i", WAV, "-ac", "1",
                          "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout
    x = np.frombuffer(raw, np.float32)
    if len(x) < 4000: return False
    db = 20 * np.log10(np.array([np.sqrt((x[i:i + 320] ** 2).mean()) for i in range(0, len(x) - 320, 320)]) + 1e-6)
    k = min(int(0.6 / 0.02), len(db) - 2)
    here = db[max(0, k - 1):k + 2].mean()
    return here < -40 or here < db.max() - 22

def say(kind, name, msg):
    global errors
    errors += kind == "ERROR"
    print(f"{kind:5} {name}: {msg}")

VAD = json.load(open(f"{P}/work/vad.json")) if os.path.exists(f"{P}/work/vad.json") else []
def speech_near(t):
    """Distance from a cut to the nearest speech span (0 when inside one)."""
    d = 9.0
    for x, y in VAD:
        if x <= t <= y: return 0.0
        d = min(d, abs(t - x), abs(t - y))
    return d

for cf in sys.argv[1:]:
    c = load_clip(cf); name = c["name"]; pad = c["pad"]; ps = c.get("pieces", [])
    if not ps: say("ERROR", name, "no pieces (run scene2pieces.py)"); continue
    total = sum((p["b"] - p["a"]) / p.get("speed", 1.0) + p.get("freeze", 0.0) for p in ps)
    for i, p in enumerate(ps):
        a, b = p["a"], p["b"]
        if i and a < ps[i - 1]["b"] - 0.01 and not c.get("allow_reorder") and not ps[i - 1].get("cold"):
            say("ERROR", name, f"piece {i} at {a:.2f} goes back before {ps[i-1]['b']:.2f}")
        if i and a - ps[i - 1]["b"] > 25: say("WARN", name, f"jump of {a - ps[i-1]['b']:.0f}s before piece {i} ({a:.1f}): same scene?")
        if p.get("speed", 1.0) != 1.0 or p.get("vol", 1.0) < 0.8: continue
        for t, side in ((a, "starts"), (b, "ends")):
            if i and side == "starts" and abs(ps[i - 1]["b"] - a) < 0.02: continue      # continuous: no real cut
            if i + 1 < len(ps) and side == "ends" and abs(ps[i + 1]["a"] - b) < 0.02: continue
            dn = speech_near(t)
            exact = any(abs(t - x) < 0.02 for x in c.get("exact_cuts", []))
            if VAD and dn < 0.1:
                say("WARN" if exact and quiet_at(t) else "ERROR", name, f"piece {i} {side} at {t:.2f} {'inside' if dn == 0 else f'{dn:.2f}s from'} speech (VAD): a word is clipped - run scene2pieces (it snaps cuts) or move the cut")
        for w in words:
            if w[0] < a < w[1] - 0.04: say("WARN" if (VAD and speech_near(a) >= 0.1) or quiet_at(a) else "ERROR", name, f"piece {i} starts inside «{w[2].strip()}» ({w[0]:.2f}-{w[1]:.2f}) at {a:.2f}")
            if w[0] + 0.04 < b < w[1]: say("WARN" if (VAD and speech_near(b) >= 0.1) or quiet_at(b) else "ERROR", name, f"piece {i} ends inside «{w[2].strip()}» ({w[0]:.2f}-{w[1]:.2f}) at {b:.2f}")
        first = next((w for w in words if a <= w[0] < b), None)
        last = next((w for w in reversed(words) if a < w[1] <= b), None)
        prev_in = i and abs(ps[i - 1]["b"] - a) < 0.02         # continuous with the previous piece: no real cut
        if first and first[0] - a < pad - 0.02 and not prev_in and not any(w[1] > a - 0.5 and w[0] < a for w in words):
            say("WARN", name, f"piece {i}: only {first[0]-a:.2f}s before «{first[2].strip()}»")
        nxt_in = i + 1 < len(ps) and abs(ps[i + 1]["a"] - b) < 0.02
        if last and b - last[1] < pad - 0.02 and not nxt_in: say("WARN", name, f"piece {i}: only {b-last[1]:.2f}s after «{last[2].strip()}»")
    if c.get("cold_open") or any(p.get("cold") for p in ps):
        say("ERROR", name, "cold open / hook teaser is banned (user's rule): remove cold_open and re-run scene2pieces")
    L = c["length"]
    if total < L["target"][0]: say("WARN", name, f"{total:.1f}s long (target {L['target'][0]}-{L['target'][1]} s)")
    if total > L["max"]: say("ERROR", name, f"{total:.1f}s long: over {L['max']} s people swipe away - cut or split into parts (_p1, _p2)")
    elif total > L["warn_over"]: say("WARN", name, f"{total:.1f}s: over {L['warn_over']} s")
    if not c.get("title"): say("WARN", name, "no hook title for the top bar")
    body = [p for p in ps if not p.get("cold")] or ps
    spans.append((body[0]["a"], max(p["b"] for p in body), name))
    print(f"ok    {name}: {len(ps)} pieces, {total:.1f}s, source {spans[-1][0]:.1f}-{spans[-1][1]:.1f}")
    for var in c.get("variants", ["Kawa", "InFlight"]):
        post = c.get("posts", {}).get(var)
        if not post or not post.get("text", "").strip(): say("ERROR", name, f"no description for {var} (posts.{var}.text)"); continue
        tags = post.get("tags") or list(dict.fromkeys(x for x in c["tags_base"] + [post.get("tag", "")] if x))[:5]
        if not tags or len(tags) > 5: say("ERROR", name, f"{var}: {len(tags)} tags (1-5)")
        if len(post["text"]) > 150: say("WARN", name, f"{var}: description {len(post['text'])} chars, keep it short")
        if "?" not in post["text"]: say("WARN", name, f"{var}: no question in the description - questions bring comments")
        if not post.get("yt"): say("WARN", name, f"{var}: no YouTube title (posts.{var}.yt)")
        # the show's name, its characters and its hashtags give the answer to «что за аниме?» - that question is the comment
        for bad in c.get("show_words", []):
            hit = [x for x in [post["text"], post.get("yt", "")] + tags if bad.lower() in x.lower()]
            if hit: say("ERROR", name, f"{var}: «{bad}» names the show/character ({hit[0][:40]}) - keep it out so people ask in comments")
        texts.append((post["text"].strip().lower(), " ".join(sorted(tags)).lower(), f"{name}_{var}"))
for i, (t0, g0, n0) in enumerate(texts):
    for t1, g1, n1 in texts[i + 1:]:
        if t0 == t1: say("ERROR", f"{n0}+{n1}", "same description")
        if g0 == g1: say("ERROR", f"{n0}+{n1}", "same tag set")
spans.sort()
for (a0, b0, n0), (a1, b1, n1) in zip(spans, spans[1:]):
    if a1 < b0: say("ERROR", f"{n0}+{n1}", f"overlap in source time {a1:.1f}-{min(b0, b1):.1f}")
sys.exit(1 if errors else 0)
