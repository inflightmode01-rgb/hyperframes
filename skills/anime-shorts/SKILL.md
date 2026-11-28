---
name: anime-shorts
description: Cut 2-3 standalone vertical 45-60 s story clips (TikTok / Reels / Shorts) from a full anime episode with a dub (one file or several parts) — finds the strongest scenes (the underdog shows real power, conflict, twist, fight, gag with a punchline), keeps each clip ONE continuous chronological scene with setup, development and payoff, removes only empty pauses, keeps hits, magic and reactions, 0.3 s air around every line, 0.12 s audio crossfades, action-aware framing (faces, bodies, motion and effects such as a burning sword, never the face alone), 9:16 with black bars, yellow 1-2 word centre captions. Use when the user hands over an anime episode and asks for narezki, clips, edits, «нарезка аниме», «сделай рилсы/тикток из серии», fight edits, isekai edits.
---

# Anime shorts

Episode in → 2-3 finished 9:16 clips out, each a separate file. Everything runs locally on CPU, no keys.
`<SKILL_DIR>` = this skill folder (`~/.claude/skills/anime-shorts`). Run every script from the project folder.

## Setup (once per container)

```bash
bash <SKILL_DIR>/scripts/setup.sh   # faster-whisper + large-v3-turbo, OpenCV venv /root/cv4, scenedetect, YOLO anime face/person detectors, Real-ESRGAN, font
```

Project layout: `src/ep.mp4`, `src/ep.wav`, `src/ep_asr.json`, `work/`, `clips/`, `out/`.

## Pipeline

0. **Episode in parts**: the user often sends one episode as several files, in order. Join them first
   (`ffmpeg -f concat -safe 0 -i list.txt -c copy src/ep.mp4`; re-encode with `-c:v libx264 -crf 14 -c:a aac` if codecs or sizes differ).
   Check order by the picture at the joins and by the story; ask if unclear.
1. **Transcript with word timings** (background, ~25 min per 17 min of dub on 4 CPU):
   `ffmpeg -i src/ep.mp4 -ac 1 -ar 16000 src/ep.wav` → `python3 <SKILL_DIR>/scripts/asr.py src/ep.wav src/ep_asr.json large-v3-turbo ru`
2. **Shots, people, motion, framing**: `/root/cv4/bin/python <SKILL_DIR>/scripts/shots.py` (cuts + anime faces and bodies per shot)
   → `python3 <SKILL_DIR>/scripts/analyze.py 0.82` (`work/motion.npy` + `work/framing.json`: a framing mode per shot, see Framing).
3. **Pick 2-3 scenes** (Scene choice below). Read the transcript (`python3 <SKILL_DIR>/scripts/words.py 185 275`), then LOOK at the
   pictures (`python3 <SKILL_DIR>/scripts/shotsheet.py 150 275 work/ss.png`): hits, spells and gags live in the pictures, not the transcript.
4. **One clip JSON per scene**: `clips/NAME.json` with `"scene": [start, end]` (the whole scene, from its cause to its payoff)
   → `python3 <SKILL_DIR>/scripts/scene2pieces.py clips/NAME.json` removes only empty pauses (no speech, no motion, > 1.6 s), keeps
   0.3 s around every phrase and 0.75 s of reaction on each side of a cut pause. Add effects or framing overrides to the pieces after.
5. **Gate**: `python3 <SKILL_DIR>/scripts/check.py clips/*.json` — no cut inside a word, 0.3 s air, chronological, no overlap between clips,
   length. Fix every ERROR; look at every WARN.
6. **Render**: `python3 <SKILL_DIR>/scripts/edit.py clips/NAME.json` → `out/NAME_Kawa.mp4` (the clip) + `out/NAME_InFlight.mp4`
   (its unique double) + a `.txt` per file with its description and tags (see Deliverables). Review drafts with
   `"variants": ["Kawa"]` and no upscale; final renders with `"upscale": true` (background, cached per shot).
7. **Review every clip** before handing it over:
   - framing: `ffmpeg -i out/NAME.mp4 -vf "fps=2,scale=120:213,tile=20x5" -frames:v 1 sheet.png` and read it; compare doubtful shots
     with the source frame (`shotsheet.py`). Is the thing the scene is about (weapon, spell, hit, the other character) in the picture?
   - words: re-transcribe the output (`asr.py out/NAME.mp4 /tmp/x.json small ru`) and compare with the source lines: nothing clipped.
   - story: would someone who never saw the show understand who, why, what happened and how it ended?
     Fix, re-render, then deliver each clip as its own file.

Who speaks when the picture does not show it: `python3 <SKILL_DIR>/scripts/pitch.py src/ep.wav 668.6-670.8` (female ~250-350 Hz, male ~100-160 Hz).

## Deliverables (the user's rules)

For every clip two files and two posts:

- `NAME_Kawa.mp4` — the clip as cut.
- `NAME_InFlight.mp4` — a unique double so TikTok does not mark two videos with one idea as duplicates: mirrored picture,
  5 % punch-in, slightly different grade (hue, saturation, gamma), light temporal grain, 2 % faster with the pitch moving with it
  (new audio fingerprint, lips stay in sync), captions a bit smaller and lower, different encode, metadata stripped.
  Mirroring flips burnt-in writing (signs, letters, on-screen titles): set `"flip": false` for a clip where readable writing matters.
  Fine-tune with `"uniq": {"zoom": 1.06, "hue": -5, ...}`.
- A short unique description and 1-5 tags for EACH file, written into the clip JSON `posts` and saved next to the video as
  `NAME_Kawa.txt` / `NAME_InFlight.txt`. The two variants of a clip get different wording and a different tag set (a hook question
  vs a statement, other tags), no two files in the batch share a text or a tag set (check.py enforces it). Russian, 1-2 lines,
  no spoilers of the punchline, names of the show/characters where they help search.

## Scene choice (the user's rules)

- 2-3 different moments of the episode. Clips never overlap in source time and never retell each other.
- Only 2 strong moments → 2 strong clips. Never pad with a third clip of plain talk.
- Priority: (1) the hero is underestimated, provoked or cornered, then shows real power or puts the others in their place;
  (2) open conflict, a sharp plot twist, a spectacular fight; (3) a funny or absurd situation with a clear punchline at the end.
- Length 45-60 s, longer when the scene needs it. Never cut the payoff to hit a length.

## Hard rules for every clip

- **One continuous scene, in order.** Never stitch dialogue from different parts of the episode into one clip.
  (An L-cut or a reaction shot from the SAME scene over a line is fine: piece key `v`.)
- **Three beats**: setup (why it starts) → development and the key detail (the action, the turn) → payoff or punchline (how it ends).
  A viewer who never saw the anime must follow every step: keep the line that sets up each reply, cut exposition only.
- **Keep the silent moments that carry the scene**: hits, spells, transformations, a change of expression, shock on faces, a key
  object in frame — at least 1-2 s each. Do not keep only talking shots. scene2pieces never cuts a pause that has motion in it.
- **Never cut tight to words**: 0.3 s before and after every important phrase. Never cut a line in half.
- **Cut only real dead air**: empty pauses, silence and static passages longer than 1.5-2 s.
- **Every join gets a short audio crossfade** (0.12 s, `xfade` in the clip JSON) — no clicks, no chopped breaths.
- **No added music, SFX, gags, songs, cold-open hook or flash transitions** unless the user asks (clip key `"sfx": true` enables
  music/SFX). The user adds background music himself; the job is a perfect cut.

## Picture size

Output 1080x1920. The 16:9 episode is NEVER stretched: a crop of the full height, aspect `aspect` (default 0.82 ≈ 4:5, picture
1080x1316, ~300 px black bars above and below — the same proportion as the reference channels, 0.76-0.89). Captions in the centre
of the picture. `aspect` 1.0 gives a square picture with more of the frame and bigger bars; use it for a fight-heavy clip.

## Framing (why not the face only)

A face-only crop loses what the shot is about: a hero holding a burning sword, a spell cast from the side, the opponent who gets hit.
`analyze.py` builds for every shot a profile across the width from anime faces, bodies (YOLO), local motion (not camera pans) and
bright saturated effects (fire, magic, energy), and chooses:

| mode   | when                                                                           | picture                                                                 |
| ------ | ------------------------------------------------------------------------------ | ----------------------------------------------------------------------- |
| `crop` | faces + action fit the vertical crop                                           | crop centred on all of it (two people side by side are framed together) |
| `pan`  | a subject crosses the frame (a run, a thrown spell)                            | the crop follows it, eased                                              |
| `fit`  | the action is wider than the crop                                              | a wider crop scaled down, extra black inside the picture                |
| `full` | it needs most of the frame (two fighters apart, a wide battle, text on screen) | the whole 16:9 frame, letterboxed                                       |

Override per piece when the sheet shows a miss: `"cx": 1250` (crop centre, source px), `"frame": "fit"` with `"cw": 1400`,
`"frame": "full"`, `"frame": "pan"` with `"cx0"`/`"cx1"`. An editor's alternative for a wide moment: split the piece in two at a
natural point and crop each half on its own subject (face, then sword) — two vertical shots instead of one small wide one.
Dark scenes, back views and overlapping characters fool the detectors: always check the sheet.

## Clip JSON

```json
{
  "name": "ep3_duel",
  "aspect": 0.82,
  "xfade": 0.12,
  "upscale": true,
  "scene": [612.4, 668.9],
  "pad": 0.3,
  "gap_min": 1.6,
  "keep": 0.75,
  "fix": { "хури": "хори" },
  "drop_words": [],
  "pieces": [
    { "a": 612.4, "b": 618.2 },
    { "a": 618.2, "b": 621.0, "frame": "full" },
    { "a": 623.1, "b": 627.9, "cx": 1310 },
    { "a": 627.9, "b": 629.4, "zoom": [1.0, 1.1], "nosub": true },
    { "a": 631.0, "b": 636.5, "v": 640.2 }
  ]
}
```

Piece keys (full list in the `edit.py` header): `a`/`b` source span, `v` video start for an L-cut, `cx`/`frame`/`cw`/`cx0`/`cx1`
framing, `zoom` push, `shake`, `impact`, `speed` (slow motion, muted), `freeze`, `in`/`out` (cut | black | flash | whip),
`vol`, `nosub`, `sfx`. Captions: 1-2 words, yellow Montserrat ExtraBold with a black outline, centre of the picture, timed from the
ASR words; fix misheard names with `fix`, whole misheard spans with `"texts": [[t0, t1, "правильный текст"]]`.

## Quality

- `"upscale": true` (used only for sources below 900p, where the crop is enlarged 1.5x or more) runs Real-ESRGAN animevideov3 (x4, CPU ~1.4 s per frame, ~30 min per 60 s clip; run in background) on the
  cropped picture: clean lines instead of blur on 480p-720p sources. Re-renders only upscale changed shots.
- Burnt-in source text (episode title, dub credits) cut in half by the crop: use `"frame": "full"`, or hide it with
  `"zoom": [1.25, 1.25], "zy": 0`.

## Limits

- Source quality decides sharpness: ask for 1080p episodes.
- Scene detection misses dissolves and dark cuts; framing and words still need the review step.
- Dub audio and picture belong to their owners: platforms may mute clips, limit reach or strike the account.
