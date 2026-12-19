"""Mix out/music.wav + out/vo/*.wav (placed by timing.json, music ducked under the voice) onto the silent render.

  python mix_audio.py   → out/voxsure-demo.mp4

Loudness is normalized in two passes (measure, then one linear gain to I=-15 LUFS, TP=-1.5) so the music stays well under the
voice; single-pass loudnorm is dynamic and lifts the music back up in every pause.
"""
import json
import re
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
timing = json.loads((OUT / "vo" / "timing.json").read_text())
keys = sorted(timing)

inputs = ["-i", str(OUT / "music.wav")]
for k in keys:
    inputs += ["-i", str(OUT / "vo" / f"{k}.wav")]
chains = []
for n, k in enumerate(keys):
    ms = int(timing[k]["start"] * 1000)
    chains.append(f"[{n + 1}:a]aformat=sample_rates=48000:channel_layouts=stereo,adelay={ms}|{ms}[v{n}]")
vo_in = "".join(f"[v{n}]" for n in range(len(keys)))
chains += [
    f"{vo_in}amix=inputs={len(keys)}:normalize=0,volume=1.6,apad[vo]",
    "[vo]asplit=2[vo_a][vo_key]",
    "[0:a]aresample=48000,aformat=sample_rates=48000:channel_layouts=stereo,volume=0.22[mus]",
    "[mus][vo_key]sidechaincompress=threshold=0.02:ratio=12:attack=15:release=450:makeup=1[ducked]",
    "[ducked][vo_a]amix=inputs=2:normalize=0:duration=first,alimiter=limit=0.9[out]",
]
mix = OUT / "mix.wav"
subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", ";".join(chains), "-map", "[out]", str(mix)], check=True)

# pass 1: measure
target = "I=-15:TP=-1.5:LRA=11"
r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(mix), "-af", f"loudnorm={target}:print_format=json", "-f", "null", "-"],
                   capture_output=True, text=True, check=True)
m = json.loads(re.findall(r"\{[^{}]*\}", r.stderr)[-1])
# pass 2: one linear gain, then mux onto the silent render
ln = (f"loudnorm={target}:measured_I={m['input_i']}:measured_TP={m['input_tp']}:measured_LRA={m['input_lra']}:"
      f"measured_thresh={m['input_thresh']}:offset={m['target_offset']}:linear=true,aresample=48000")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(OUT / "voxsure-silent.mp4"), "-i", str(mix), "-map", "0:v", "-map", "1:a",
                "-af", ln, "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart",
                str(OUT / "voxsure-demo.mp4")], check=True)
mix.unlink()
print("wrote", OUT / "voxsure-demo.mp4")
