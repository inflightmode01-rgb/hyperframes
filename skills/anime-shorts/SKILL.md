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
   `ffmpeg -i src/ep.mp4 -ac 1 -ar 16000 src/ep.wav` → `python3 <SKILL_DIR>/scripts/asr.py src/ep.wav src/ep_asr.json large-v3-turbo ru`.
   Noisy stretches (a crowd, shouting over each other, music) come back as one long lowercase segment with smeared word times
   and missing lines. Re-transcribe each such stretch of the chosen scenes with short VAD chunks
   (`vad_parameters={"min_silence_duration_ms": 150-250, "max_speech_duration_s": 5-8}`, audio passed as a float32 array)
   and patch those words into `src/ep_asr.json`.
   Then `python3 <SKILL_DIR>/scripts/vad.py src/ep.wav` → `work/vad.json`: where anyone actually speaks (Silero VAD, ~1 min).
   Whisper word starts run 0.2-0.4 s early and it drops short words; cuts placed by words alone clipped words in the second
   episode («обрывает на полуслове»). scene2pieces snaps every cut into a VAD silence of 0.24 s or more (the 0.12 s crossfade
   reaches 0.06 s past the cut), check.py fails any cut inside speech. «NO CLEAN CUT near t» = the lines run into each other
   there: move that beat boundary to another pause, or keep both lines.
2. **Shots, people, motion, framing** (scene threshold 0.15: at 0.28 dark scenes lost two cuts in three and one crop covered
   several shots; scene2pieces now removes pauses only as whole shots, never mid-shot, so no «she reaches for food — jump —
   she is eating»; shorten a moving shot by ending a beat inside it and starting the next beat on a new shot): `/root/cv4/bin/python <SKILL_DIR>/scripts/shots.py` (cuts + anime faces and bodies per shot)
   → `python3 <SKILL_DIR>/scripts/analyze.py 0.82` (`work/motion.npy` + `work/framing.json`: a framing mode per shot, see Framing).
3. **Pick 2-3 scenes** (Scene choice below). Read the transcript (`python3 <SKILL_DIR>/scripts/words.py 185 275`), then LOOK at the
   pictures (`python3 <SKILL_DIR>/scripts/shotsheet.py 150 275 work/ss.png`): hits, spells and gags live in the pictures, not the transcript.
4. **One clip JSON per scene**: `clips/NAME.json` with `"scene": [start, end]` (the whole scene, from its cause to its payoff)
   → `python3 <SKILL_DIR>/scripts/scene2pieces.py clips/NAME.json` removes only empty pauses (no speech, no motion, > 1.6 s), keeps
   0.3 s around every phrase and 0.75 s of reaction on each side of a cut pause. Add effects or framing overrides to the pieces after.
   A dialogue scene of 3-5 minutes does not fit by pause removal alone: list `"beats"` — chronological stretches of the SAME scene —
   and leave out secondary lines between them (exposition, a repeated insult, a side remark), never the setup of a kept reply.
   Put every beat boundary in real silence: `python3 <SKILL_DIR>/scripts/quiet.py src/ep.wav 384.65 427.2` shows the loudness
   around each time and the quietest point (whisper stretches word ends into the following silence; trust the waveform). When two
   lines run into each other with no gap, keep both or drop both — never cut between them.
5. **Gate**: `python3 <SKILL_DIR>/scripts/check.py clips/*.json` — no cut inside a word, 0.3 s air, chronological, no overlap between clips,
   length. Fix every ERROR; look at every WARN.
6. **Render**: `python3 <SKILL_DIR>/scripts/edit.py clips/NAME.json` → `out/NAME_Kawa.mp4` (the clip) + `out/NAME_InFlight.mp4`
   (its unique double) + a `.txt` per file with its description and tags (see Deliverables). Review drafts with
   `"variants": ["Kawa"]` and no upscale; final renders with `"upscale": true` (background, cached per shot).
7. **Review every shot's framing on the source**: `python3 <SKILL_DIR>/scripts/framesheet.py clips/NAME.json work/fs.png 5` draws
   the crop each shot will get on its 16:9 source frame. Go tile by tile: is a face cut in half, the food or the object the
   line is about outside, the one who speaks outside, a sign the scene turns on outside? Fix with `reframe` (a wider `cw`, or
   `"frame": "full"`). Mix tight crops and wider shots like an editor: a wide shot when the room, two people or an action matter,
   a crop for a face and its reaction. Translate on-screen writing the viewer must read (a Japanese sign «亜人立ち入り禁止») with
   `"notes": [[t0, t1, "«Нелюдям вход запрещён»"]]` and show the sign whole.
8. **Review every clip** before handing it over:
   - framing: `ffmpeg -i out/NAME.mp4 -vf "fps=2,scale=120:213,tile=20x5" -frames:v 1 sheet.png` and read it; compare doubtful shots
     with the source frame (`shotsheet.py`). Is the thing the scene is about (weapon, spell, hit, the other character) in the picture?
   - words: re-transcribe the output (`asr.py out/NAME.mp4 /tmp/x.json small ru`) and compare with the source lines: nothing clipped.
     The `small` model mishears; confirm a suspected clipped word with `quiet.py` and the large model on that span before changing a cut.
   - captions: read the whole caption text (`grep Dialogue work/NAME/subs.ass | sed 's/.*}//'`) like a proofreader: misheard words
     («от ремья» → «отребье»), lost words at cuts, names. Fix with `fix`, `drop_words` or `texts`.
   - story: would someone who never saw the show understand who, why, what happened and how it ended? Every kept line serves
     the clip's one thread; a line that starts another topic («С вас девять медяков») goes, even inside the scene.
   - captions for every voice: screams, crying and a quiet voice under the score are missed by whisper and even by the VAD
     (a girl's «Не умирай!» over battle music). Listen for long caption-less stretches with speech in them: transcribe those
     seconds raw (`vad_filter=False`, 6-7 s windows) or with `python3 <SKILL_DIR>/scripts/reasr.py T0 T1`, and add the lines.
     Fix, re-render, then deliver each clip as its own file.

Who speaks when the picture does not show it: `python3 <SKILL_DIR>/scripts/pitch.py src/ep.wav 668.6-670.8` (female ~250-350 Hz, male ~100-160 Hz).

## Deliverables (the user's rules)

For every clip two files and two posts:

- `NAME_Kawa.mp4` — the clip as cut.
- `NAME_InFlight.mp4` — a unique double so TikTok does not mark two videos with one idea as duplicates: mirrored picture,
  5 % punch-in, slightly different grade (hue, saturation, gamma), a light fixed grain pattern, 2 % faster with the pitch moving with it
  (new audio fingerprint, lips stay in sync), captions a bit smaller and lower, different encode, metadata stripped.
  Mirroring flips burnt-in writing (signs, letters, on-screen titles): set `"flip": false` for a clip where readable writing matters.
  Fine-tune with `"uniq": {"zoom": 1.06, "hue": -5, ...}`.
- A short unique description, a YouTube title and 1-5 tags for EACH file, written into the clip JSON `posts`
  (`{"text", "yt", "tags"}`) and saved next to the video as `NAME_Kawa.txt` / `NAME_InFlight.txt` with the posting time. The two variants of a clip get different wording and a different tag set (a hook question
  vs a statement, other tags), no two files in the batch share a text or a tag set (check.py enforces it). Russian, 1-2 lines,
  no spoilers of the punchline, names of the show/characters where they help search.

## Scene choice (the user's rules)

- 2-3 different moments of the episode. Clips never overlap in source time and never retell each other.
- Only 2 strong moments → 2 strong clips. Never pad with a third clip of plain talk.
- Priority: (1) the hero is underestimated, provoked or cornered, then shows real power or puts the others in their place;
  (2) open conflict, a sharp plot twist, a spectacular fight; (3) a funny or absurd situation with a clear punchline at the end.
- Length 45-60 s per video, 65 s at most. People swipe away from 90-100 s clips (first episode: ~100 s clips got 100 views on
  TikTok). A scene that needs more becomes a series: `NAME_p1`, `NAME_p2` (same scene, consecutive, non-overlapping). Never cut
  the payoff to hit a length and never squeeze a scene until it is crumpled — split it.

## Retention (what makes people watch to the end)

Results so far (3-day-old accounts): ~100 s clips stalled at 100 views on TikTok; 60 s «Часть 1» with an intriguing
description reached 5.3K; Shorts sit at 1.2-1.9K per clip. Both platforms score a test audience: TikTok weighs full watches and
rewatches most, then shares and saves, then comments, likes least; Shorts weighs «viewed vs swiped away» (first 2-3 s) and
average percentage viewed.

- **Length 45-55 s** (check.py warns over 55, fails over 60). Shorter clips reach 80-100 % retention and 25 %+ full watches.
  A scene that needs more becomes parts.
- **Pace like the channels that win** (four reference clips with 100K+ likes, measured): a cut every 1-2 s, no pause longer
  than 0.5 s anywhere (one held reaction of <= 1 s at the payoff), the first line already raises a question («Я переродилась…»,
  «Ну хорошо, продемонстрирую свои способности»), 35-50 s. Viewers said our clips had «скучные длинные места» and the important
  moment came at the end where many never get: pick moments with conflict, action or a turn, cut set-up talk to the bone,
  and put the payoff by 70 % of the clip at the latest.
- **Cold open** (`"cold_open": [t0, t1]`, 2-3 s of the strongest moment of the same scene, with its line): it plays first, then a
  white flash, then the scene from its start; the moment plays again in its place. It answers «why should I stay».
- **Phone-safe layout** (measured on a Samsung A55 screenshot in TikTok): TikTok fills the screen height and crops ~45 px per
  side; y 0-215 sit under the status bar and the tabs, y > 1600 under the nickname and the description, x > 905 (y 1040-1750)
  under the buttons. So: hook title bottom-anchored just above the picture (y ~230-390), picture 1080x1190 at y 410-1600 (wider
  than 4:5: more of the scene, fewer cut faces), «ЧАСТЬ N» plate inside the picture 90 px from the left edge, captions at 45 %
  of the picture height, «Продолжение» 110 px above the picture bottom, nothing below 1600. `"layout": {"top", "height"}` overrides;
  analyze.py defaults to this picture's aspect (0.9076).
- **The first 1-2 s decide.** Start on the hook line itself (an accusation, a threat, «Именно он твоих родителей убил»), never on
  an establishing shot, a walk or silence. Context comes after the hook, not before.
- **Hook title in the top black bar** (`"title"`), key word in yellow, no spoiler; other wording for the double (`"title_alt"`).
- **Series**: `"part"` label, part 1 ends on the sharpest open moment with `"next"`; part 2 opens on what part 1 left open.
- **End on the payoff and stop**: a hard end makes the loop restart, which counts as a rewatch.
- **Never name the show** in descriptions, YouTube titles or tags, nor its characters (`"show_words"` in the clip JSON makes
  check.py enforce it): «что за аниме?» is the comment that pushes the clip. Generic tags: #аниме #исекай #анименарезки
  #анимемоменты plus one mood tag. Every description ends with a question to the viewer.
- **YouTube title** (`posts.VAR.yt`): the same hook phrase that works on TikTok, not the show's name.
- **Schedule** (`"when"`, written into the .txt): 20:00-21:00 local; part 2 the next day at the same time, never 2 hours after
  part 1; one clip per evening per platform.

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

How it decides: a close-up (face at least ~45 % of the crop width) is cropped on the face, never shrunk. In a dialogue two-shot
whose people do not fit, the crop goes to the one who speaks (the face with the most lip/head motion under it). `fit` and `full`
are only for strong, concentrated action or effects; motion over the whole width is a camera move and does not count. Pictures
that keep changing size read as ragged, so most of a clip should be `crop`.

Fix misses after the contact-sheet review with clip-level `"reframe": [[src_t0, src_t1, {"cx": 600}], [t0, t1, {"cx": 470, "cw": 540}],
[t0, t1, {"frame": "full"}]]` (per source shot; find `cx` on a source frame with a 100 px grid:
`ffmpeg -ss T -i src/ep.mp4 -frames:v 1 -vf drawgrid=w=100:h=ih:t=1:c=yellow g.png`). Per piece: `"cx"`, `"frame"`, `"cw"`,
`"cx0"`/`"cx1"` (a piece-level `cx` disables the per-shot split). An editor's alternative for a wide moment: split the piece in two at a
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
ASR words, lowercase. Fix misheard words with `fix` (`{"май": "майн"}`), drop a word whose audio was cut with `drop_words`, and
replace a whole line with `"texts": [[t0, t1, "Молчать, отребье"]]` where t0/t1 are the real audio onset/offset of that line
(`quiet.py`): its words are spread over that span.

## Quality

- `"upscale": true` (used only for sources below 900p, where the crop is enlarged 1.5x or more) runs Real-ESRGAN animevideov3 x4
  on the cropped picture: clean lines instead of blur on 480p-720p sources. bf16 on CPUs with AMX / AVX512-bf16 (~0.3 s per 394x480
  frame, 5x faster than fp32, same look) and held drawings reuse the previous upscale (~55 % of anime frames), so three 80-100 s
  clips from a 480p episode take ~30-40 min. Run it in the background; re-renders only upscale changed shots. Review drafts without it.
- Burnt-in source text (episode title, dub credits) cut in half by the crop: use `"frame": "full"`, or hide it with
  `"zoom": [1.25, 1.25], "zy": 0`.

## Limits

- Source quality decides sharpness: ask for 1080p episodes.
- Scene detection misses dissolves and dark cuts; framing and words still need the review step.
- Dub audio and picture belong to their owners: platforms may mute clips, limit reach or strike the account.
