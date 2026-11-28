---
name: anime-shorts
description: Cut vertical 40-60 s story clips (Reels / TikTok / Shorts) from a full anime episode with a dub — finds mini-stories in the transcript, cuts them like a director (hook, establishing shots, reactions, L-cuts, punchline), crops 16:9 to ~4:5 between black bars on the speaker's face, yellow one-word captions with black outline, flash / black / whip transitions, punch-ins, shake, impact frames, slow motion and freeze frames. No music, no SFX and no cold-open hook by default: the user adds sound himself. Use when the user hands over an anime episode (or any dubbed series) and asks for narezki, clips, edits, «нарезка аниме», «сделай рилсы из серии», fight edits, isekai edits.
---

# Anime shorts

Episode in → several finished 9:16 story clips out. Everything runs locally on CPU, no keys.

## Setup (once per container)

```bash
bash ~/.claude/skills/anime-shorts/scripts/setup.sh     # faster-whisper, OpenCV 4 venv (/root/cv4), scenedetect, font, anime face cascade
```
Project layout (run every script from the project folder, `PROJ` = cwd): `src/ep.mp4`, `src/ep.wav`, `work/`, `clips/`, `out/`.

## Pipeline

1. **Transcribe with word timings** (Russian dub: `large-v3-turbo`, ~25 min per 17 min episode on 4 CPU):
   `ffmpeg -i src/ep.mp4 -ac 1 -ar 16000 src/ep.wav` → `python3 SK/scripts/asr.py src/ep.wav src/ep_asr.json large-v3-turbo ru` (run in background; prints lines as it goes — start reading the story while it runs).
2. **Shots + faces**: `/root/cv4/bin/python SK/scripts/shots.py` → `work/shots.json` (cut list, anime faces per shot for the crop).
3. **Find stories**: read the transcript; `python3 SK/scripts/words.py 185 275` prints word timings for a range. Then LOOK at the pictures: `python3 SK/scripts/shotsheet.py 150 275 work/ss.png` (timestamped thumbnail per shot). Visual gags and action live in the pictures, not the transcript.
4. **Who speaks** when the picture does not show it (night scenes, cutaways): `python3 SK/scripts/pitch.py src/ep.wav 668.6-670.8 ...` (female ~250-350 Hz, male ~100-160 Hz). Fix gendered caption words accordingly.
5. **Write the clip** as `clips/NAME.json` (schema in `scripts/edit.py` header) and render: `python3 SK/scripts/edit.py clips/NAME.json` → `out/NAME.mp4`.
6. **Review**: contact sheet `ffmpeg -i out/NAME.mp4 -vf "fps=2,scale=120:213,tile=20x5" -frames:v 1 sheet.png` and read it; re-transcribe the output with `asr.py ... small ru` to catch clipped words; `earshot timeline out/NAME.mp4 --detail low` for the mix. Fix crops (`cx`), cut points and captions, re-render.

## Director's rules (what makes it not "dry")

The references the user likes (AniDep-style story cuts, isekai fight edits) all share these. Apply every one:

- **User preference (hard rule): no added music, no SFX, no cold-open hook** unless he asks. Clip JSON `"sfx": true` turns music/SFX on.
- **Optional hook (only on request)**: the loudest/funniest/most violent moment of the story as a cold open (often a gag or a hit), freeze 0.3-0.4 s + `reaction-tape-rewind`, then a `flash` into the start. Use a stronger picture under the hook line with `v` if the source shot under it is weak.
- **Establish where and when**: 1-1.5 s establishing shot (house exterior, school, street) at the start and after every location/time jump (ambience `vol` 0.35). Time skip = `out: black` → `in: black`; flashback = `in: flash` (and out with flash/black).
- **Keep the visual gags and actions**: falls, throws, punches, spills, chibi/flower/fire backgrounds, speed-line shots. They are the payoff; dialogue-only cuts read as nonsense ("нелепо"). Set them `nosub` and lift them with SFX.
- **Every line needs its setup**: never keep a reply without the line it answers ("Ни капли" needs "Такая жестокость"). Cut exposition, not setups.
- **Reactions and L-cuts**: put a line over the listener's face when the reaction is the story (`v` = video start elsewhere, same length). Replace long cutaways (sky, stars, walls) under dialogue with the speakers' faces from the same scene.
- **Punch-ins**: shock/gag lines → `zoom` [1.2, 1.3] (instant punch) + SFX; emotional lines → slow push [1.0, 1.1].
- **Music (only on request, `"sfx": true`)**: a bed (`music.gain` -19..-21 dB, ducked by the dialogue). Comedy/tension → trap/hip-hop (`/home/user/anime/music/*.mp3`, Mixkit), romance → piano/strings (`ghost-editor/library/music`: miss-you, staring-at-the-night-sky). `mstop` on the setup of the punchline (silence makes it land), `mresume` on the payoff.
- **Ending**: the punchline/realisation on a face, push-in, `freeze` 0.7-0.9 s + a sting (`cc0-piano-sting`, `cc0-dark-sting`, `reaction-rimshot`, `cc0-swell-short`).
- **Pace**: no dead air between lines (cut 0.05 s before / 0.1 s after words), shots 1-3 s, but let a gag or a reaction breathe 0.5-1 s. Target 45-50 s.
- **Crop**: the speaker or the actor of the action in the centre; for exits/entrances split the piece and follow (`cx`). Check every shot on the contact sheet.

## Fights (isekai)

- **Build → hit → release.** Riser or heartbeat (`cinematic-rumble-riser`, `cc0-riser-short`) under the wind-up, 0.3-0.5 s of silence (`mstop`) right before the big hit, the music drop (`mresume`) exactly on the impact.
- **The hit**: `impact` [offset] 2-frame white frame + `shake` 0.4-0.6 s + layered SFX (`whoosh-2`/`cc0-whip-crack` 0.1 s before, `impact-1`/`impact-2`/`cinematic-cine-hit`, `cc0-deep-boom` under). Cut ON the action, about a third into the move.
- **Speed ramp**: split the move into a normal piece and a `speed` 0.4-0.5 piece for the key frames (slow-mo pieces are muted; SFX carry them), snap back to 1.0 on the hit.
- **Power-up / spell**: `in: flash`, push-in [1.0, 1.15], `cinematic-film-flash`, glow shots kept whole.
- **Finishing blow**: freeze 0.8-1 s on the winner or the blow, `cinematic-deep-boom` / `cc0-gong-hit`.
- **Clarity**: keep the 180° direction of attacks across cuts, show attacker → hit → victim reaction, one wide every 4-6 fast shots so the viewer knows where they are.

## Clip JSON (short)

```json
{"name": "a2_chika", "aspect": 0.82,
 "music": {"file": "/home/user/anime/music/cbpd.mp3", "gain": -21, "at": 2.6, "fade_out": 1.0},
 "fix": {"хури": "хори"}, "drop_words": [],
 "pieces": [
  {"a": 261.45, "b": 263.4, "v": 251.7, "shake": 0.6, "shake_at": 0.75, "freeze": 0.4,
   "sfx": [["cc0-whip-crack", 0.6, -12], ["impact-1", 0.77, -11], ["reaction-tape-rewind", 2.0, -12]]},
  {"a": 43.7, "b": 45.0, "vol": 0.35, "in": "flash"},
  {"a": 61.1, "b": 61.65, "zoom": [1.25, 1.32], "sfx": [["cc0-vinyl-scratch", 0.05, -13]]},
  {"a": 269.15, "b": 271.35, "v": 265.0, "mstop": true},
  {"a": 271.9, "b": 273.05, "zoom": [1.06, 1.14], "freeze": 0.9, "sfx": [["cc0-piano-sting", 0.95, -15]]}
 ]}
```
SFX names = files in `~/.claude/skills/ghost-editor/library/sfx/` (placed by their measured peak at the given offset). Captions come from the ASR words of each piece; fix names with `fix` (whisper mishears names: Хори→"Хури", Кёко→"Кёка").

## Quality

- `"upscale": true` in the clip JSON runs Real-ESRGAN animevideov3 (x4, CPU ~1.4 s per frame: ~30 min per 60 s clip, run in background) on the cropped picture before scaling: clean lines instead of blur on 480p/576p sources. Use it for every final render. Upscales are cached per shot (`work/NAME/up_*.mkv`), so re-renders after edits only upscale the changed shots.
- Burnt-in source text (episode title, dub credits) cut in half by the crop looks sloppy: split the shot into its own piece and hide it with `"zoom": [1.25, 1.25], "zy": 0`, or show the whole frame with `"full": true`.

## Limits

- Source quality decides sharpness: a 576p screen recording is upscaled ~2.4x for the 4:5 crop. Ask for 1080p sources.
- Face crop = the largest anime face, not the speaker; dark scenes and back views need manual `cx`.
- Scene detection misses dissolves and dark cuts; check sheets.
- Dub audio and picture are someone else's: platforms may mute or limit reach.
