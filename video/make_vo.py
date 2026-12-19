"""English voice-over via ElevenLabs TTS, one clip per scene → video/out/vo/NN.wav + timing.json.

  python make_vo.py          # all lines
  python make_vo.py 7 8      # only re-generate lines 7 and 8

Reads ELEVENLABS_API_KEY from ../.env (never printed). VO_VOICE overrides the voice ID (default: Brian, an ElevenLabs
built-in narrator; any voice from your own ElevenLabs library works). Each line has its scene start on the video timeline
and the longest it may take; a line that would overrun is sped up by at most 1.2x, beyond that the script warns.
Optional check: python make_vo.py --check transcribes every wav with ElevenLabs speech-to-text and prints it next to the text.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "out" / "vo"
VOICE = os.getenv("VO_VOICE", "nPczCjzI2devNBz1zQrb")  # Brian
MODEL = os.getenv("VO_MODEL", "eleven_multilingual_v2")

# (start_seconds, max_seconds, text); "Vox Sure" is spelled apart so the voice says both syllables; starts are the scene starts in src/Root.tsx plus a short lead-in
LINES: list[tuple[float, float, str]] = [
    (0.3, 5.4, "Voice AI reads numbers out loud. But one in six hard numbers comes back wrong."),
    (6.4, 3.8, "Say hello to Vox Sure. Voice you can be sure of."),
    (10.8, 7.4, "Invoices, doses, bookings. One wrong digit costs real money. And nobody checks what the voice actually said."),
    (18.8, 10.8, "Vox Sure runs entirely inside the TensorTonic notebook. Live Gradium speech out, live Gradium transcription back. "
                 "No pre-recorded audio."),
    (30.2, 7.5, "Before spending a single credit, it tests itself. Every injected error, caught. Zero false alarms."),
    (38.2, 17.0, "Now, live. Gradium speaks a real invoice, Gradium transcribes it, and Vox-Sure checks every value against the "
                 "transcript. Six values verified. But the transcript dropped the I-N-V prefix from the invoice number, "
                 "so Vox-Sure refuses to pass it."),
    (55.8, 15.4, "Here's the key idea. The checker never sees the expected answer. It reads the transcript completely blind, then compares "
                 "field by field. When a value fails, Vox Sure re-speaks only that value, in a new style. Words, spelled digits, "
                 "or numerals. Up to four tries."),
    (74.6, 15.2, "Three of the hardest sentences, live. Raw Gradium gets two of eight values right. Ten thirty comes back as "
                 "ten point three zero. With Vox Sure: eight out of eight. Verified."),
    (90.4, 7.4, "An earlier saved run shows the same jump. Seventy-seven percent, to one hundred."),
    (98.4, 11.4, "Then the real test. One hundred sixteen fresh sentences, one hundred fifty-two values. All chosen before the "
                 "code was frozen, and run live, once."),
    (110.4, 10.4, "Raw Gradium: eighty-four percent. With Vox Sure: ninety-eight point seven. And not one wrong value passed as "
                  "right. The last two were flagged for a human."),
    (121.4, 9.4, "Two hundred and five tests. Sixty thousand injected mistakes, and not one certified as correct. "
                 "This is engineering, not A.I. slop."),
    (131.4, 6.6, "Vox Sure. Every number spoken right, or flagged. Built on Gradium."),
]


def api_key() -> str:
    if os.getenv("ELEVENLABS_API_KEY"):
        return os.environ["ELEVENLABS_API_KEY"]
    for line in (HERE.parent / ".env").read_text(encoding="utf-8").splitlines():
        k, _, v = line.partition("=")
        if k.strip() == "ELEVENLABS_API_KEY":
            return v.strip()
    raise SystemExit("ELEVENLABS_API_KEY not found in the environment or ../.env")


def tts(key: str, text: str) -> bytes:
    body = json.dumps({
        "text": text,
        "model_id": MODEL,
        "voice_settings": {"stability": 0.42, "similarity_boost": 0.8, "style": 0.35, "use_speaker_boost": True},
    }).encode()
    url = f"https://api.elevenlabs.io/v1/text-to-speech/{VOICE}?output_format=mp3_44100_128"
    for attempt in range(4):
        req = urllib.request.Request(url, data=body, headers={"xi-api-key": key, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return r.read()
        except urllib.error.HTTPError as e:  # rate limits / transient errors: back off and retry
            print(f"   retry {attempt + 1}: HTTP {e.code} {e.read()[:160]!r}")
            time.sleep(5 * (attempt + 1))
    raise SystemExit(f"TTS failed for: {text[:60]}")


def stt(key: str, wav: Path) -> str:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="model_id"\r\n\r\nscribe_v1\r\n'.encode(),
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{wav.name}"\r\nContent-Type: audio/wav\r\n\r\n'.encode()
        + wav.read_bytes() + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    req = urllib.request.Request("https://api.elevenlabs.io/v1/speech-to-text", data=b"".join(parts),
                                 headers={"xi-api-key": key, "Content-Type": f"multipart/form-data; boundary={boundary}"})
    with urllib.request.urlopen(req, timeout=120) as r:
        return json.loads(r.read())["text"]


def trim_and_fit(src: Path, dst: Path, max_s: float) -> float:
    """Trim silence at both ends; speed up (≤ 1.2×) only if the line would overrun its scene."""
    tmp = dst.with_suffix(".trim.wav")
    trim = "silenceremove=start_periods=1:start_threshold=-45dB,areverse,silenceremove=start_periods=1:start_threshold=-45dB,areverse"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", trim, "-ar", "44100", str(tmp)], check=True)
    dur = float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(tmp)]))
    tempo = max(1.0, dur / max_s)
    if tempo > 1.2:
        print(f"   !! {dst.name}: {dur:.1f}s for a {max_s}s slot, even 1.2x overruns; shorten the text")
        tempo = 1.2
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(tmp), "-af", f"atempo={tempo:.3f}", "-ar", "44100", str(dst)], check=True)
    tmp.unlink()
    return dur / tempo


def main(args: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    key = api_key()
    if args and args[0] == "--check":
        for i, (_s, _m, text) in enumerate(LINES, 1):
            print(f"{i:02d} said : {text}\n   heard: {stt(key, OUT / f'{i:02d}.wav')}")
        return
    only = {int(a) for a in args}
    timing_path = OUT / "timing.json"
    timing = json.loads(timing_path.read_text()) if timing_path.exists() else {}
    for i, (start, max_s, text) in enumerate(LINES, 1):
        if only and i not in only:
            continue
        raw = OUT / f"{i:02d}.raw.mp3"
        final = OUT / f"{i:02d}.wav"
        print(f"{i:02d} @ {start:6.1f}s  {text[:70]}")
        raw.write_bytes(tts(key, text))
        dur = trim_and_fit(raw, final, max_s)
        raw.unlink()
        timing[f"{i:02d}"] = {"start": start, "dur": round(dur, 2), "max": max_s}
        print(f"   -> {dur:.1f}s (slot {max_s}s)")
    timing_path.write_text(json.dumps(timing, indent=1))


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main(sys.argv[1:])
