"""Audio file helpers: WAV/MP3 writing, concatenation, measurement.

All audio here is 24 kHz mono float32 from the Kokoro engine.
MP3 export uses ffmpeg when available; WAV always works without it.
"""

from __future__ import annotations

import math
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SAMPLE_RATE = 24000


def write_wav(samples: np.ndarray, path: str | Path) -> Path:
    """Write float32 samples to a 16-bit WAV file."""
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    sf.write(str(p), np.asarray(samples, dtype=np.float32), SAMPLE_RATE,
             subtype="PCM_16")
    return p


def write_audio(samples: np.ndarray, path: str | Path) -> Path:
    """Write WAV or MP3 (via ffmpeg) based on the file extension."""
    p = Path(path)
    if p.suffix.lower() == ".mp3":
        return write_mp3(samples, p)
    return write_wav(samples, p)


def write_mp3(samples: np.ndarray, path: str | Path) -> Path:
    """Write MP3 via ffmpeg. Raises RuntimeError if ffmpeg is missing."""
    if not shutil.which("ffmpeg"):
        raise RuntimeError("ffmpeg is required for MP3 export and was not found.")
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp_wav = p.with_suffix(".tmp.wav")
    write_wav(samples, tmp_wav)
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-i", str(tmp_wav),
             "-codec:a", "libmp3lame", "-q:a", "3", str(p)],
            check=True,
        )
    finally:
        tmp_wav.unlink(missing_ok=True)
    return p


def read_wav(path: str | Path) -> tuple[np.ndarray, int]:
    """Read a WAV file, returning (float32 samples, sample rate)."""
    data, sr = sf.read(str(path), dtype="float32")
    if data.ndim > 1:
        data = data[:, 0]
    return np.asarray(data, dtype=np.float32), int(sr)


def duration_seconds(path: str | Path) -> float:
    """Duration of an audio file in seconds (WAV or MP3)."""
    p = Path(path)
    if p.suffix.lower() == ".mp3":
        import subprocess

        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration",
             "-of", "csv=p=0", str(p)],
            capture_output=True, text=True, check=True,
        )
        return float(out.stdout.strip())
    data, sr = read_wav(p)
    return len(data) / sr


def rms(samples: np.ndarray) -> float:
    """Root-mean-square loudness; 0.0 = silence."""
    if len(samples) == 0:
        return 0.0
    return float(math.sqrt(float(np.mean(np.asarray(samples, dtype=np.float64) ** 2))))


def is_silent(samples: np.ndarray, threshold: float = 0.001) -> bool:
    return rms(samples) < threshold


def silence(seconds: float) -> np.ndarray:
    """A block of silence (pause between chapters)."""
    return np.zeros(max(0, int(SAMPLE_RATE * seconds)), dtype=np.float32)


def join_chapters(chapter_audios: list[np.ndarray], pause_seconds: float = 1.0) -> np.ndarray:
    """Join chapter audios with a pause between chapters."""
    if not chapter_audios:
        return np.zeros(0, dtype=np.float32)
    pause = silence(pause_seconds)
    parts: list[np.ndarray] = []
    for i, audio in enumerate(chapter_audios):
        parts.append(np.asarray(audio, dtype=np.float32))
        if i < len(chapter_audios) - 1:
            parts.append(pause)
    return np.concatenate(parts)


def format_duration(seconds: float) -> str:
    """Seconds -> 'H:MM:SS' or 'M:SS'."""
    total = int(round(seconds))
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"
