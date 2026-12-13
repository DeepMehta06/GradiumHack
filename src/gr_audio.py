"""WAV validation and safe assembly (stdlib only)."""
from __future__ import annotations

import io
import math
import struct
import wave
from dataclasses import dataclass


@dataclass(frozen=True)
class AudioInfo:
    channels: int
    width: int
    rate: int
    frames: int
    duration_s: float
    rms: float


def fix_wav_header(data: bytes) -> tuple:
    """Gradium REST WAV uses streaming placeholders (RIFF and data sizes of 0xFFFFFFFF), observed live on 2026-12-13.
    Rewrite the sizes from the real byte count. Returns (wav_bytes, was_patched)."""
    if len(data) < 44 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return data, False
    i = 12
    while i + 8 <= len(data):
        cid, sz = struct.unpack("<4sI", data[i:i + 8])
        if cid == b"data":
            actual = len(data) - (i + 8)
            if sz == 0xFFFFFFFF or sz > actual:
                actual -= actual % 2
                out = bytearray(data[: i + 8 + actual])
                struct.pack_into("<I", out, 4, len(out) - 8)
                struct.pack_into("<I", out, i + 4, actual)
                return bytes(out), True
            return data, False
        i += 8 + sz + (sz % 2)
    return data, False


def wav_info(data: bytes) -> AudioInfo:
    data, _ = fix_wav_header(data)
    try:
        with wave.open(io.BytesIO(data), "rb") as w:
            ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
            raw = w.readframes(min(n, rate * 30))
    except (wave.Error, EOFError) as e:
        raise ValueError(f"invalid WAV: {e}") from e
    rms = 0.0
    if width == 2 and raw:
        cnt = len(raw) // 2
        samples = struct.unpack("<" + "h" * cnt, raw[: cnt * 2])
        rms = math.sqrt(sum(s * s for s in samples) / cnt) if cnt else 0.0
    return AudioInfo(ch, width, rate, n, n / rate if rate else 0.0, rms)


def validate_tts_wav(data: bytes, chars: int, chars_per_s_band=(4.0, 40.0), min_duration=0.25) -> list:
    """Return a list of problem codes (empty means plausible)."""
    problems = []
    try:
        info = wav_info(data)
    except ValueError:
        return ["INVALID_WAV"]
    if info.channels != 1 or info.width != 2:
        problems.append("UNEXPECTED_FORMAT")
    if info.rate != 48000:
        problems.append(f"UNEXPECTED_RATE_{info.rate}")
    if info.duration_s < min_duration:
        problems.append("TOO_SHORT")
    if info.rms < 20:
        problems.append("SILENT")
    if info.duration_s > 0 and chars > 15:
        cps = chars / info.duration_s
        if not (chars_per_s_band[0] <= cps <= chars_per_s_band[1]):
            problems.append("AUDIO_SUSPECT_DURATION")
    return problems


def silence_wav(duration_ms: int, rate: int = 48000) -> bytes:
    return _pack(rate, b"\x00\x00" * int(rate * duration_ms / 1000))


def _pack(rate: int, frames: bytes) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(frames)
    return buf.getvalue()


def tone_wav(duration_s: float = 1.0, freq: float = 440.0, rate: int = 48000, amp: int = 8000) -> bytes:
    """Synthetic WAV for unit tests only (labelled mock audio)."""
    n = int(duration_s * rate)
    frames = b"".join(struct.pack("<h", int(amp * math.sin(2 * math.pi * freq * i / rate))) for i in range(n))
    return _pack(rate, frames)


def assemble(wavs: list, silence_ms: int = 250) -> bytes:
    """Concatenate WAVs of identical format with silence joins; inputs are never modified."""
    if not wavs:
        raise ValueError("nothing to assemble")
    first = wav_info(wavs[0])
    out = []
    for i, w in enumerate(wavs):
        info = wav_info(w)
        if (info.channels, info.width, info.rate) != (first.channels, first.width, first.rate):
            raise ValueError(f"chunk {i} format differs from chunk 0")
        with wave.open(io.BytesIO(w), "rb") as r:
            out.append(r.readframes(r.getnframes()))
        if i < len(wavs) - 1 and silence_ms > 0:
            out.append(b"\x00\x00" * int(first.rate * silence_ms / 1000))
    return _pack(first.rate, b"".join(out))
