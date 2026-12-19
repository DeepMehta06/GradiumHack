# VoxSure demo video

Motion graphics in [Remotion](https://www.remotion.dev) around a live recording of the TensorTonic contest notebook (19 Dec 2026).
1920×1080, 30 fps, 2:19. English voice-over by ElevenLabs TTS; the music is synthesized with ffmpeg (royalty-free).

## Rebuild

```bash
cd video
npm install
bash cut_clips.sh                         # needs raw/voxsure_live_raw.mp4 (not in git)
npx remotion studio src/index.ts          # preview + scrub in the browser
npx remotion render src/index.ts Main out/voxsure-silent.mp4 --codec=h264 --crf=18
npx remotion still src/index.ts Thumbnail out/thumbnail.png
bash make_music.sh 139.1                  # synthesized beat → out/music.wav
python make_vo.py                         # voice-over → out/vo/NN.wav + timing.json (ELEVENLABS_API_KEY in ../.env)
python make_vo.py --check                 # transcribe every line back and compare with the script
python mix_audio.py                       # voice + ducked music onto the render → out/voxsure-demo.mp4
```

`python make_vo.py 7 8` regenerates only lines 7 and 8. `VO_VOICE=<voice id>` swaps the narrator (default: ElevenLabs "Brian").

## Honesty rules

- Every browser scene is the unedited 19 Dec screen recording of the notebook, only sped up (speeds are shown on screen).
  Each clip is cropped to the notebook area, which removes the browser's debugging banner and the file panel.
- Each scene carries a tag: **live recording**, **saved output** (an earlier session's cell output, re-shown) or **animation**.
- The invoice values in the "live read" panel and the round-3 chart are copied from the notebook's own output.
- The "how it works" animation uses a real raw transcript for try 1; try 2 illustrates how a repair works.
- All results are verifier-estimated from Gradium STT transcripts, not a human listening test, and the video says so.

## Scenes

| Scene | Source | Clip |
|---|---|---|
| Cold open, logo, problem | animation (cold-open transcripts are real) | |
| Notebook loads | 0:00–0:09 @2× + 1:06–2:57 @16× | c1_notebook |
| Self-test | 3:27–3:43 @2× | c2_selftest |
| Live invoice read | 3:45–5:16 @12× + 5:16–5:30 @1.4× | c3_invoice |
| How it works | animation | |
| Raw vs VoxSure, live | 8:05–8:51 @8× + 8:51–9:23 @2.5× | c5_live |
| Earlier run (saved output) | 6:26–6:38 @1.5× | c4_bench |
| Round 3 (saved output) | 10:28–11:04 @3× | c6_round3 |
| Results, stats, end card | animation | |
