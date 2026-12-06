"""Local Kokoro-82M text-to-speech engine (offline after first run).

Kokoro-82M is a small neural TTS model. It runs here natively with
onnxruntime on CPU: no upload, no queue, no API key, no per-minute cost.

First run downloads two files (~338 MB) from the official kokoro-onnx
GitHub release and caches them; after that the studio works offline.
If the model already exists in a sibling ClingoVoice install it is
reused, so you do not download it twice.
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import numpy as np

from .voices import voice_lang

MODEL_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/"
    "download/model-files-v1.0/kokoro-v1.0.onnx"
)
VOICES_URL = (
    "https://github.com/thewh1teagle/kokoro-onnx/releases/"
    "download/model-files-v1.0/voices-v1.0.bin"
)
MODEL_FILE = "kokoro-v1.0.onnx"
VOICES_FILE = "voices-v1.0.bin"
SAMPLE_RATE = 24000


def default_model_dir() -> Path:
    """Where model files live.

    Priority: $AUDIOBOOK_MODEL_DIR, ./models next to the project,
    a sibling ClingoVoice models folder (reuse, no re-download),
    then ~/.cache/audiobook-studio/models.
    """
    env = os.environ.get("AUDIOBOOK_MODEL_DIR")
    if env:
        return Path(env).expanduser()
    here = Path(__file__).resolve().parent.parent / "models"
    if (here / MODEL_FILE).exists():
        return here
    sibling = Path.home() / "workspace" / "job-projects" / "clingovoice-desktop" / "models"
    if (sibling / MODEL_FILE).exists():
        return sibling
    return Path.home() / ".cache" / "audiobook-studio" / "models"


def _download(url: str, dest: Path, progress_cb=None) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(dest.suffix + ".download")

    def hook(block_num, block_size, total_size):
        if progress_cb and total_size:
            progress_cb(min(block_num * block_size, total_size), total_size)

    urllib.request.urlretrieve(url, tmp, reporthook=hook if progress_cb else None)
    tmp.replace(dest)


def split_sentences(text: str, max_chars: int = 600) -> list[str]:
    """Split long text into synthesis-friendly chunks at sentence ends."""
    import re

    text = " ".join((text or "").split())
    if not text:
        return []
    sentences = re.split(r"(?<=[.!?])\s+", text)
    chunks: list[str] = []
    current = ""
    for s in sentences:
        if current and len(current) + len(s) + 1 > max_chars:
            chunks.append(current.strip())
            current = s
        else:
            current = f"{current} {s}".strip() if current else s
    if current:
        chunks.append(current.strip())
    return chunks


class TTSEngine:
    """Lazy-loading wrapper around kokoro-onnx's Kokoro class."""

    def __init__(self, model_dir: str | Path | None = None, progress_cb=None):
        self.model_dir = Path(model_dir) if model_dir else default_model_dir()
        self.progress_cb = progress_cb
        self._kokoro = None

    @property
    def model_path(self) -> Path:
        return self.model_dir / MODEL_FILE

    @property
    def voices_path(self) -> Path:
        return self.model_dir / VOICES_FILE

    def model_ready(self) -> bool:
        return self.model_path.exists() and self.voices_path.exists()

    def ensure_model(self, progress_cb=None) -> None:
        cb = progress_cb or self.progress_cb
        if not self.voices_path.exists():
            if cb:
                cb(f"Downloading voices ({VOICES_FILE}) …")
            _download(VOICES_URL, self.voices_path)
        if not self.model_path.exists():
            if cb:
                cb(f"Downloading model ({MODEL_FILE}, ~311 MB) …")
            _download(MODEL_URL, self.model_path)

    def _load(self):
        if self._kokoro is None:
            self.ensure_model()
            from kokoro_onnx import Kokoro

            self._kokoro = Kokoro(str(self.model_path), str(self.voices_path))
        return self._kokoro

    def voices(self) -> list[str]:
        return sorted(self._load().get_voices())

    def synthesize(
        self,
        text: str,
        voice: str = "af_heart",
        speed: float = 1.0,
        lang: str | None = None,
        progress_cb=None,
    ) -> tuple[np.ndarray, int]:
        """Synthesize text to audio. Returns (float32 mono samples, 24 kHz)."""
        text = (text or "").strip()
        if not text:
            raise ValueError("No text to synthesize.")
        if not 0.5 <= speed <= 2.0:
            raise ValueError("speed must be between 0.5 and 2.0")
        kokoro = self._load()
        lang = lang or voice_lang(voice)
        chunks = split_sentences(text)
        parts: list[np.ndarray] = []
        gap = np.zeros(int(SAMPLE_RATE * 0.15), dtype=np.float32)
        for i, chunk in enumerate(chunks):
            samples, _sr = kokoro.create(
                chunk, voice=voice, speed=float(speed), lang=lang
            )
            parts.append(np.asarray(samples, dtype=np.float32))
            if i < len(chunks) - 1:
                parts.append(gap)
            if progress_cb:
                progress_cb(i + 1, len(chunks))
        audio = np.concatenate(parts) if parts else np.zeros(0, dtype=np.float32)
        return np.clip(audio, -1.0, 1.0).astype(np.float32), SAMPLE_RATE
