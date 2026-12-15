#!/usr/bin/env python3
"""Exact word times for the captions: CTC forced alignment of the known text to the audio (wav2vec2 Russian).

Whisper's own word times run up to 0.8 s early or late, worst under music, so captions drifted. This aligns every ASR
segment's text, and every clip's `texts` line, to the waveform at 20 ms resolution.

    python3 align.py            # run from the project folder: src/ep_asr.json -> work/words.json, clips/*.json texts
                                # -> work/align_texts.json (cached: only new or changed lines are aligned)

Each word is [start, end, text, score]; score = mean char probability (below ~0.2 the audio did not match the text,
usually a whisper hallucination over music, and edit.py falls back to whisper + VAD for that word).
"""
import glob, json, os, re, subprocess, sys
import numpy as np

PROJ = os.environ.get("PROJ", os.getcwd())
MODEL = "jonatasgrosman/wav2vec2-large-xlsr-53-russian"
SR = 16000
STRIDE = 320 / SR   # one emission frame = 20 ms
_m = {}


def model():
    if not _m:
        import torch
        if os.path.isdir(os.path.expanduser("~/.cache/huggingface/hub/models--" + MODEL.replace("/", "--"))):
            os.environ.setdefault("HF_HUB_OFFLINE", "1")   # cached: no API calls (anonymous rate limit)
        from transformers import Wav2Vec2ForCTC
        torch.set_num_threads(int(os.environ.get("THREADS", "4")))
        _m["net"] = Wav2Vec2ForCTC.from_pretrained(MODEL).eval()
        from huggingface_hub import hf_hub_download
        _m["vocab"] = json.load(open(hf_hub_download(MODEL, "vocab.json")))
        _m["torch"] = torch
    return _m


def load_wav(path):
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"])
    return np.frombuffer(raw, np.float32)


def emissions(wav, t0, t1):
    m = model(); torch = m["torch"]
    x = wav[max(0, int(t0 * SR)):int(t1 * SR)].astype(np.float32)
    x = (x - x.mean()) / (x.std() + 1e-7)
    with torch.inference_mode():
        lg = m["net"](torch.from_numpy(x)[None]).logits[0]
    return torch.log_softmax(lg, -1).numpy()


def spoken(word):
    """A word as the model's letters: lowercase Cyrillic and '-'; numbers spelled out; '' if nothing alignable."""
    w = word.lower()
    if re.search(r"\d", w):
        try:
            from num2words import num2words
            w = re.sub(r"\d+", lambda g: " " + num2words(int(g.group()), lang="ru") + " ", w)
        except Exception:
            pass
    voc = model()["vocab"]
    w = re.sub(r"\s+", "|", w.strip())
    return re.sub(r"\|+", "|", "".join(c for c in w if c in voc)).strip("|")


WILD_PEN = 1.5   # cost per frame (nats) of the wildcard that absorbs other voices / noise before and after the line


def viterbi(lp, tok):
    """CTC forced alignment (blank = 0) with a wildcard state before and after the line, so other speech or noise in
    the window is not forced onto the first / last word. Returns per token (first frame, last frame, mean prob)."""
    T = lp.shape[0]
    if T < len(tok) + 2: return None
    ext = [-1, 0]
    for t in tok: ext += [t, 0]
    ext += [-1]
    L = len(ext); ext = np.array(ext)
    wild = lp.max(1) - WILD_PEN
    E = np.where(ext[None, :] < 0, wild[:, None], lp[:, np.maximum(ext, 0)])
    skip = np.zeros(L, bool)
    skip[2:] = (ext[2:] != 0) & (ext[2:] != ext[:-2])
    skip[L - 1] = True   # last token -> trailing wildcard
    NEG = -1e9; dp = np.full(L, NEG); dp[0], dp[1], dp[2] = E[0, 0], E[0, 1], E[0, 2]
    bp = np.zeros((T, L), np.int8)
    for t in range(1, T):
        b1 = np.concatenate([[NEG], dp[:-1]]); c2 = np.concatenate([[NEG, NEG], dp[:-2]]); c2[~skip] = NEG
        st = np.stack([dp, b1, c2]); k = st.argmax(0); dp = st[k, np.arange(L)] + E[t]; bp[t] = k
    s = int(np.argmax(dp[L - 3:])) + L - 3   # end on the last token, the last blank or the trailing wildcard
    path = np.zeros(T, int)
    for t in range(T - 1, -1, -1):
        path[t] = s; s -= int(bp[t, s])
    out = []
    for j in range(len(tok)):
        fr = np.where(path == 2 * j + 2)[0]
        if not len(fr): return None
        pr = np.exp(lp[fr, tok[j]])
        # a token held over many frames has soaked up leading noise or another sound: its onset is its peak
        first = fr[int(pr.argmax())] if len(fr) > 4 else fr[0]
        out.append((first, fr[-1], float(pr.mean())))
    return out


def align(wav, t0, t1, words):
    """Align the word list to audio [t0, t1]. Returns [[start, end, word, score], ...] (unalignable words interpolated)."""
    voc = model()["vocab"]
    sp = [spoken(w) for w in words]
    tok, owner = [], []
    for i, s in enumerate(sp):
        if not s: continue
        if tok: tok.append(voc["|"]); owner.append(-1)
        for ch in s:
            tok.append(voc[ch]); owner.append(i)
    if not tok: return None
    lp = emissions(wav, t0, t1)
    al = viterbi(lp, tok)
    if al is None: return None
    out = [None] * len(words)
    for i in range(len(words)):
        fr = [al[j] for j in range(len(tok)) if owner[j] == i]
        if fr:
            out[i] = [round(t0 + fr[0][0] * STRIDE, 3), round(t0 + (fr[-1][1] + 1) * STRIDE, 3), words[i],
                      round(float(np.mean([f[2] for f in fr])), 3)]
    for i in range(len(words)):   # numbers / symbols the model has no letters for: between the neighbours
        if out[i] is None:
            p = next((out[j][1] for j in range(i - 1, -1, -1) if out[j]), t0)
            n = next((out[j][0] for j in range(i + 1, len(words)) if out[j]), t1)
            out[i] = [round(p, 3), round(max(n, p + 0.1), 3), words[i], 0.0]
    return out


def main():
    wav = load_wav(f"{PROJ}/src/ep.wav"); end = len(wav) / SR
    asr = json.load(open(f"{PROJ}/src/ep_asr.json"))
    wf = f"{PROJ}/work/words.json"
    old = {f"{s['s']:.2f}|{s['t']}": s for s in json.load(open(wf))} if os.path.exists(wf) else {}
    res = []
    for k, s in enumerate(asr):
        key = f"{s['s']:.2f}|{s['t']}"
        if key in old: res.append(old[key]); continue
        ws = [w[2].strip() for w in s["w"]]
        # window: whisper's span with 0.8 s slack, never deep into the neighbour lines
        lo = max(0.0, s["s"] - 0.8, asr[k - 1]["e"] - 0.2 if k else 0.0)
        hi = min(end, s["e"] + 0.8, asr[k + 1]["s"] + 0.2 if k + 1 < len(asr) else end)
        al = align(wav, lo, max(hi, lo + 0.3), ws) if ws else None
        if al:
            for w, o in zip(al, s["w"]):   # a word the audio does not support keeps whisper's time (score 0)
                if w[3] < 0.05: w[0], w[1], w[3] = o[0], o[1], 0.0
        res.append({"s": s["s"], "e": s["e"], "t": s["t"], "w": al or [[o[0], o[1], o[2].strip(), 0.0] for o in s["w"]]})
        print(f"\r  words {k + 1}/{len(asr)}", end="", file=sys.stderr, flush=True)
    print(file=sys.stderr)
    json.dump(res, open(wf, "w"), ensure_ascii=False)
    # clip `texts` lines: aligned inside their own onset..offset window (+0.3 s slack)
    tf = f"{PROJ}/work/align_texts.json"
    cache = json.load(open(tf)) if os.path.exists(tf) else {}
    for f in sorted(glob.glob(f"{PROJ}/clips/*.json")):
        for t0, t1, txt in json.load(open(f)).get("texts", []):
            key = f"{t0:.2f}|{t1:.2f}|{txt}"
            if key in cache: continue
            al = align(wav, max(0.0, t0 - 0.3), min(end, t1 + 0.3), txt.split())
            cache[key] = al
    json.dump(cache, open(tf, "w"), ensure_ascii=False)
    bad = sum(1 for s in res for w in s["w"] if w[3] < 0.2)
    tot = sum(len(s["w"]) for s in res)
    print(f"aligned {tot} words, {bad} weak (kept whisper/VAD time) -> work/words.json, work/align_texts.json")


if __name__ == "__main__":
    main()
