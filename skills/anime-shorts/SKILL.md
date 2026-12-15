---
name: anime-shorts
description: Cut a dubbed anime episode (one file or several parts) into standalone vertical 45-55 s TikTok / Reels / Shorts clips with a hook title, yellow 1-2 word captions, phone-safe layout, cuts only in real silence, shot-by-shot framing, a unique double per clip (Kawa + InFlight) and a description, YouTube title, tags and posting time per file. Use when the user hands over an anime episode and asks for narezki, clips, edits, «нарезка аниме», «сделай рилсы/тикток из серии».
---

# Anime shorts

Episode in → 3-5 clips out (two files each + post texts). CPU only, no keys. `<SKILL_DIR>` = this folder.
Talk to the user in short Russian: what was made, what to check, when to post. No long explanations.

## Workflow

```bash
bash <SKILL_DIR>/scripts/setup.sh                           # once per container
mkdir ep && cd ep
python3 <SKILL_DIR>/scripts/prep.py part1.mp4 part2.mp4 ...   # 1. join (re-sync), transcript, align, VAD, shots (~20 min)
#                                                              2. pick scenes, write project.json + clips/NAME.json
python3 <SKILL_DIR>/scripts/make.py draft                     # 3. pieces, gate, drafts, review sheets
#                                                              4. review, fix clip JSONs, repeat 3
python3 <SKILL_DIR>/scripts/make.py final                     # 5. finals in out/ (background, ~8 min per clip)
```

Settings: `defaults.json` (skill, every episode) < `project.json` (show: `show_words`, `tags_base`) < `clips/NAME.json`.

Tools for step 2 and 4 (run from the project folder):

| tool                                 | use                                                      |
| ------------------------------------ | -------------------------------------------------------- |
| `words.py T0 T1`                     | transcript words with times                              |
| `quiet.py src/ep.wav T ...`          | loudness around a cut, quietest point                    |
| `reasr.py T0 T1 [--patch]`           | re-transcribe line by line (noisy stretch, missed voice) |
| `synccheck.py NAME [VAR]`            | captions vs voice, measured on the rendered file         |
| `framesheet.py clips/N.json out.png` | source frame of each shot with its crop drawn            |
| `pitch.py src/ep.wav T0-T1`          | who speaks (female ~250-350 Hz, male ~100-160 Hz)        |

## 1. Scene choice

- Priority: the hero is underestimated or cornered and then shows power; open conflict, twist, fight; a gag with a punchline.
- Each clip = ONE continuous scene, chronological. Never stitch lines from different scenes. Clips never overlap.
- Only strong moments; never pad with plain talk. A scene longer than 55 s becomes parts (`NAME_p1`, `_p2`, `_p3`).
- Setup → development → payoff. A viewer who never saw the show must follow it. Payoff by 70 % of the clip at the latest.
- Pace of the references (100K+ likes): a cut every 1-2 s, no dead pause over 0.5 s, first line already raises a question.
- Cut exposition and side topics inside the scene («С вас девять медяков»), never the setup of a kept reply.
- Keep wordless action and reactions (hits, magic, transformations, shock): at least 1-2 s each.

## 2. Clip JSON

```json
{
  "name": "pauk_p1",
  "beats": [
    [543.0, 546.1],
    [628.31, 640.9],
    [673.0, 681.5]
  ],
  "title": "Дракон натравил на него\n*самого голодного монстра*",
  "title_alt": "Его магия только\n*кормила чудовище*",
  "part": "Часть 1",
  "next": true,
  "reframe": [
    [873.8, 876.9, { "cx": 500 }],
    [281.9, 287.1, { "frame": "full" }],
    [292.0, 294.3, { "cx": 470, "cw": 620 }]
  ],
  "texts": [[543.39, 546.05, "Чёрный паук, несущий разрушение."]],
  "fix": { "медиков": "медяков" },
  "drop_words": ["убийца"],
  "notes": [[281.8, 287.1, "«Нелюдям вход запрещён»"]],
  "grade": { "gamma": 1.12, "bright": 0.02 },
  "when": "7 декабря, 18:30",
  "posts": {
    "Kawa": {
      "text": "Она привела монстра нарочно. А он? Часть 1",
      "yt": "Дракон натравил на него самого голодного монстра. Часть 1",
      "tag": "#битва"
    },
    "InFlight": {
      "text": "Чем сильнее магия, тем сильнее монстр… Что бы вы сделали? Часть 1",
      "yt": "Его магия только кормила чудовище. Часть 1",
      "tag": "#экшен"
    }
  }
}
```

| key                   | meaning                                                                                                |
| --------------------- | ------------------------------------------------------------------------------------------------------ |
| `beats`               | chronological stretches of the scene; boundaries in real silence (`quiet.py`)                          |
| `title` / `title_alt` | hook above the picture (2 short lines, `*word*` yellow, no spoiler); other wording for the double      |
| `part`, `next: true`  | «ЧАСТЬ N» plate; «Продолжение — часть N+1 ▶» in the last 3 s                                           |
| `reframe`             | per source shot: `cx` (crop centre, source px), `cw` (wider), `frame: full`                            |
| `texts`               | the real line from audio onset to offset (fixes misheard and early words; wins over the transcript)    |
| `fix`, `drop_words`   | word fixes in captions                                                                                 |
| `notes`               | translation of on-screen writing (a sign), boxed at the picture bottom                                 |
| `grade`               | lift a dark clip; the first 2 s must not be a dark screen                                              |
| `exact_cuts`          | cut times checked by ear that may sit near speech                                                      |
| `mute`                | `[[t0, t1]]` source spans without captions (whisper text over music or screams)                        |
| `posts.VAR`           | `text` (ends with a question), `yt` (YouTube title), `tag` (one mood tag) or `tags` (full list, max 5) |
| `when`                | posting time, written into the .txt                                                                    |
| `flip: false`         | the double is not mirrored (readable writing matters)                                                  |

## 3. Rules the scripts enforce

- **Cuts only in silence**: `scene2pieces.py` snaps every cut into a VAD pause of 0.24 s or more within 0.8 s, keeps 0.3 s air;
  «NO CLEAN CUT near t» → move that beat boundary. Pauses are removed only as whole shots (no mid-motion jumps).
  `check.py` fails a cut inside speech, a jump back in time, overlapping clips, over 60 s, a repeated text/tag set, a show name.
- **0.12 s audio crossfade** on every join; −14 LUFS.
- **No cold open / hook teaser, ever** (check.py fails `cold_open`). The clip starts on its own first line.
- **Two picture sizes only**: tall (vertical crop) or wide (whole 16:9). Wide only for two people at opposite edges, big
  action or landscape, at least 3 s; a close-up of one face is always tall; no medium size; a tall blip under 1.5 s between
  wides joins them. edit.py enforces it; `reframe {"frame": "full"}` stays as set.
- **First 3 s safe**: no bikini, big cleavage or trigger words (it becomes the cover and trips filters).
- **Censor** in captions (defaults.json `censor`): кр*вь, извр*щенец, эр*тической, п*тки, уб*ла, удовл*творена.
- **«ЧАСТЬ N» plate**: dark box (75 % opaque) under the yellow text, to the last frame.
- **Captions on the voice**: `align.py` (run by prep and make) force-aligns every transcript line and every `texts` line
  to the audio (wav2vec2 Russian, 20 ms) → `work/words.json`; a caption lands 0.06 s before its word. Words the aligner
  cannot confirm fall back to whisper + VAD. Every draft prints `N off voice`; after a final, `synccheck.py NAME` must
  show the median within ±0.1 s.
- **Source sync**: prep.py rebuilds parts whose streams start at different times (phone recordings: video at −1.0 s,
  audio at 0) before joining; a stream-copy join of such parts put the transcript up to 1 s off the picture.
- **End air**: the clip ends 0.45 s after its last word, but never runs into the next shot: scene2pieces stops a piece
  0.04 s before a camera cut that falls in its air (else 0.2 s of another scene flashes at the cut).
  synccheck flags repeated words («доспехи… доспехи») and vowel tails as false offsets: check those on the waveform.
- **Layout** (Samsung A55 TikTok screenshot): y 0-215 tabs, y > 1600 nickname/description, x > 905 buttons, ~45 px side crop.
  Title just above the picture, picture 1080x1190 at y 410-1600, «ЧАСТЬ N» 90 px from the left, captions at 45 % of the
  picture, nothing below 1600.
- **Captions**: 1-2 words, yellow Montserrat ExtraBold, black outline, lowercase.
- **Double (InFlight)**: mirrored, 5 % zoom, grade shift, fixed grain, 2 % faster with pitch, captions smaller/lower, own title.
- **Upscale**: Real-ESRGAN anime x4 (bf16, held-frame reuse) for sources under 900p, cached per shot.
- **No added music, SFX, songs or gags.** The user adds music.

## 4. Review (every clip, before final)

`make.py draft` writes `work/review/`:

- `NAME_frames.png` — every shot's crop on the source. Half a face, the food, the speaker, a sign, a weapon outside → `reframe`.
  Mix crops with wider shots; a close-up wider than the crop steps back automatically.
- `NAME_sheet.png` — the draft. Story readable? Payoff early enough? Any dead stretch?
- `NAME_captions.txt` — proofread: misheard words, orphan words at cuts, lost words.
- Missing voices: screams, crying, a quiet voice under music are missed by whisper and the VAD. A long caption-less stretch
  with speech → `reasr.py T0 T1` or raw whisper on 6-7 s windows, then `texts`.

## 5. Posting (in every .txt)

- Never the show's or characters' names in texts, titles or tags (`show_words` in project.json): «что за аниме?» brings comments.
- Tags: `tags_base` (#аниме #исекай #анимемоменты #анименарезки) + one mood tag; Kawa and InFlight differ.
- 18:30-21:30 local; part N+1 the next day or 3+ hours later, never 2 hours after; pin «Часть 2 уже в профиле 👇».

## Lessons (why the rules exist)

- ~100 s clips: 100 views. 60 s «Часть 1» with an intriguing text: 5.3K. Shorter and earlier payoff wins.
- Whisper word starts run up to 0.8 s early and it drops short words → cuts from VAD, captions from forced alignment.
- Episode with phone-recorded parts: video started 1.0 s before the audio in each part; the joined file kept it, the
  captions ran 0.3-1 s early or late and cuts fell near words → parts are re-synced in prep, `synccheck.py` verifies.
- Scene threshold 0.28 missed most cuts in dark scenes → 0.15, else one crop covers several shots and faces get cut.
- Hooks (cold opens) tried twice, hard flash and soft fades: a repeated spoiler and a cleavage cover → banned.
- Size jumps every 1-2 s and medium-size steps read as stutter → two sizes, wide ≥ 3 s.
- The title under the TikTok tabs was unreadable → layout above.
