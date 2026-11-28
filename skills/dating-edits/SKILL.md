---
name: dating-edits
description: Edit raw POV dating / street-approach footage (a guy meets a girl on the street, phone or chest camera, often at night) into one vertical 9:16 story reel with gags - a running "chances" meter, sticker labels, stamps, repeat counters, emoji censor, hand-drawn rings, time cards, two-colour speaker captions - plus exposure rescue for dark night footage. No music and no SFX by default: the user adds sound himself. Use when the user hands over dating / pickup / «подкат» / «знакомство на улице» / «дейтинг» clips and asks for a reel, a cut with gags, «сделай с гэгами», «дейтинг видео». Not for anime (that is anime-shorts).
---

# Dating edits

Raw POV clips in -> one finished 9:16 story reel with a gag layer. Local, CPU, no keys.
Two stages: `cut.py` makes the picture and sound cut (`work/base.mp4`), `overlay.py` writes a HyperFrames
project (`hf/`) that lays the gags and captions over it; HyperFrames renders the final file.

## Setup

Needs the anime-shorts setup (faster-whisper; `asr.py`, `pitch.py` are reused from it) and HyperFrames
(`node ~/.claude/skills/hyperframes/scripts/plugin-cli.mjs`). Project: `src/v1.mp4 ...`, `work/`, `out/`, `edit.json`.

## Pipeline

1. **Transcribe every clip** with word timings: `ffmpeg -i src/v1.mp4 -ac 1 -ar 16000 src/v1.wav` ->
   `python3 ~/.claude/skills/anime-shorts/scripts/asr.py src/v1.wav src/v1_asr.json large-v3-turbo ru`.
   The girl is usually far from the mic: re-run unclear passages on levelled audio
   (`highpass=f=90,afftdn=nr=12,dynaudnorm=f=120:g=9:p=0.95:m=20`, `vad_filter=False`, an `initial_prompt`).
   Never caption a word you could not confirm: `hide` it (and put a gag there if the gap is funny).
2. **Who speaks**: `python3 ~/.claude/skills/anime-shorts/scripts/pitch.py src/v1.wav 21.1-22.0 ...`
   (him ~100-160 Hz, her ~250-350 Hz; her quiet lines show 0 frames). Fill `speakers`. Read the twist
   from it: who proposes, who asks for contacts - that is the story's turn.
3. **Look at the pictures**: 2 fps sheets with timestamps per clip; note where she is in frame (crop `cx`)
   and which passages are too dark.
4. **Story first**: approach -> first contact -> friction (rejection, awkward question) -> turn -> payoff.
   One continuous chronology. Keep every setup with its punchline; cut repeats, logistics and dead air.
   Travel / walking between beats: `speed` 2-3 (muted to ambience, no captions). Target 60-80 s.
5. **Write `edit.json`** (schemas in the headers of `scripts/cut.py` and `scripts/overlay.py`), then
   `python3 SK/scripts/cut.py edit.json` -> `work/base.mp4` + `work/map.json`;
   `python3 SK/scripts/overlay.py edit.json` -> `hf/`;
   `node ~/.claude/skills/hyperframes/scripts/plugin-cli.mjs lint` and `check` in `hf/`, then
   `render --output ../out/NAME.mp4`.
6. **Review**: contact sheet of the render, frames at every gag, caption colours against `pitch.py`,
   loudness (`ebur128`, about -14 LUFS).

## Gags (what makes the viewer stay)

- **Running meter** («ШАНСЫ» 0-100%) is the retention thread: it moves on every turn of the talk
  (answer +, rejection -, agreement ++), with a +/-% chip. The viewer stays to see it hit 100.
- **Hook title** at 0 s: what is happening + an open question («чем закончится? 👀»). No cold open,
  no flash-forward unless the user asks.
- **Sticker labels** name the subtext in 2-4 words with one emoji («без фильтров 😅», «план Б 😌»,
  ««давно» = полгода 👀»). One at a time, 1-1.6 s, on the beat after the line, never on the face.
- **Stamps** for hard verdicts («КОФЕ ❌», «МЭТЧ ❤️»), **counters** (×2, ×3) for repeated questions,
  growing punch-ins on each repeat (`zoom` 1.0 -> 1.15 -> 1.3).
- **Freeze + label** (`freeze` 0.45-0.5 s, label `at: end`) after a savage or awkward line.
- **Emoji censor** over an unclear or rude word (🤬), **ring** around the target when he spots her,
  **time card** («чуть позже…») over a black fade at a jump.
- Two caption colours: him yellow, her white, 1-3 words, uppercase, black outline, at 2/3 height.
- About one gag per 3-5 s; nothing during the payoff lines except the meter.

## Picture

- 3:4 or 16:9 phone footage -> 9:16 crop window following her (`cx`), scaled to 1080x1920.
- Night: `grade` night (light lift) / dark (strong lift) / black (near-black faces under one lamp:
  lift + soft blur + fine grain (a harder lift posterizes the 8-bit macroblocks)). Range is expanded tv->pc first. Check every graded shot on a sheet:
  a lift that turns the street into noise mush is worse than a darker frame.

## Sound

- Dialogue only: crossfaded joins (0.1 s), rumble cut, light denoise, `dynaudnorm` to lift her quiet
  voice to his level, -14 LUFS. **No music, no SFX by default** (the user adds them).

## Limits

- Detail lost in black shadows does not come back; the black grade shows shapes, faces under a lamp, grain.
- Crop is manual (`cx` per piece); no face tracking on night footage.
- Real people on camera: blur faces of bystanders if asked; the user is responsible for consent.
