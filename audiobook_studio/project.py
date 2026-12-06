"""Audiobook project: a book + a voice per chapter + export settings.

This is the heart of the studio. It turns a loaded :class:`Book` into
real audio files: one per chapter, plus a combined file, a playlist
and a metadata file describing the whole audiobook.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .audio import (
    SAMPLE_RATE, duration_seconds, format_duration, is_silent,
    join_chapters, silence, write_audio, write_wav,
)
from .book import Book, Chapter, load_book
from .engine import TTSEngine
from .voices import DEFAULT_VOICE, get_voice


@dataclass
class ChapterResult:
    """Result of narrating one chapter."""

    chapter_number: int
    title: str
    voice: str
    file_name: str
    duration_seconds: float
    words: int

    def to_dict(self) -> dict:
        return {
            "number": self.chapter_number,
            "title": self.title,
            "voice": self.voice,
            "file": self.file_name,
            "duration_seconds": round(self.duration_seconds, 2),
            "duration": format_duration(self.duration_seconds),
            "words": self.words,
        }


@dataclass
class AudiobookProject:
    """A book ready to be narrated."""

    book: Book
    narrator_voice: str = DEFAULT_VOICE
    speed: float = 1.0
    pause_seconds: float = 1.0
    output_format: str = "mp3"  # "mp3" or "wav"
    chapter_voices: dict[int, str] = field(default_factory=dict)
    results: list[ChapterResult] = field(default_factory=list)

    def __post_init__(self) -> None:
        self._last_samples: np.ndarray = np.zeros(0, dtype=np.float32)

    # -- setup ------------------------------------------------------------
    @classmethod
    def from_file(cls, path: str | Path, **kwargs) -> "AudiobookProject":
        return cls(book=load_book(path), **kwargs)

    def voice_for(self, chapter_number: int) -> str:
        return self.chapter_voices.get(chapter_number, self.narrator_voice)

    def set_voice(self, chapter_number: int, voice: str) -> None:
        get_voice(voice)  # raises ValueError for unknown voices
        self.book.chapter(chapter_number)  # raises for unknown chapters
        self.chapter_voices[chapter_number] = voice

    def set_narrator(self, voice: str) -> None:
        get_voice(voice)
        self.narrator_voice = voice

    @property
    def total_minutes(self) -> float:
        return self.book.total_minutes / self.speed

    @property
    def total_words(self) -> int:
        return self.book.total_words

    def chapter_plan(self) -> list[dict]:
        """Chapter list with voice + estimated duration, for the UI/CLI."""
        return [
            {
                "number": c.number,
                "title": c.title,
                "words": c.words,
                "voice": self.voice_for(c.number),
                "estimated_seconds": round(c.estimated_seconds / self.speed, 1),
                "estimated": format_duration(c.estimated_seconds / self.speed),
            }
            for c in self.book.chapters
        ]

    # -- generation -------------------------------------------------------
    def generate_chapter(
        self, chapter: Chapter, engine: TTSEngine, output_dir: Path
    ) -> ChapterResult:
        """Narrate one chapter and write its audio file."""
        voice = self.voice_for(chapter.number)
        samples, _sr = engine.synthesize(
            chapter.text, voice=voice, speed=self.speed
        )
        if is_silent(samples):
            raise RuntimeError(f"Chapter {chapter.number} produced silent audio.")
        self._last_samples = samples
        ext = self.output_format.lower().lstrip(".")
        file_name = f"{chapter.number:02d} - {self._safe_title(chapter.title)}.{ext}"
        out_path = output_dir / file_name
        write_audio(samples, out_path)
        return ChapterResult(
            chapter_number=chapter.number,
            title=chapter.title,
            voice=voice,
            file_name=file_name,
            duration_seconds=duration_seconds(out_path),
            words=chapter.words,
        )

    def generate(
        self,
        output_dir: str | Path,
        engine: TTSEngine | None = None,
        progress_cb=None,
    ) -> list[ChapterResult]:
        """Narrate every chapter, then write combined audio + metadata.

        ``progress_cb`` is called as ``(done_chapters, total_chapters, title)``.
        """
        out = Path(output_dir)
        out.mkdir(parents=True, exist_ok=True)
        engine = engine or TTSEngine()
        self.results = []
        chapter_audios: list[np.ndarray] = []
        for i, chapter in enumerate(self.book.chapters):
            if progress_cb:
                progress_cb(i, len(self.book.chapters), chapter.title)
            result = self.generate_chapter(chapter, engine, out)
            self.results.append(result)
            chapter_audios.append(self._last_samples)
            if progress_cb:
                progress_cb(i + 1, len(self.book.chapters), chapter.title)
        self._write_combined(out, chapter_audios)
        self._write_metadata(out)
        self._write_playlist(out)
        return self.results

    # -- internals --------------------------------------------------------
    @staticmethod
    def _safe_title(title: str) -> str:
        safe = "".join(ch if ch.isalnum() or ch in (" ", "-", "_") else "" for ch in title)
        safe = "_".join(safe.split())[:60]
        return safe or "Chapter"

    def _write_combined(self, out: Path, chapter_audios: list[np.ndarray]) -> Path:
        combined = join_chapters(chapter_audios, pause_seconds=self.pause_seconds)
        ext = self.output_format.lower().lstrip(".")
        path = out / f"00 - Full Audiobook.{ext}"
        write_audio(combined, path)
        return path

    def _write_metadata(self, out: Path) -> Path:
        total = sum(r.duration_seconds for r in self.results)
        meta = {
            "title": self.book.title,
            "author": self.book.author,
            "narrator_voice": self.narrator_voice,
            "speed": self.speed,
            "pause_seconds_between_chapters": self.pause_seconds,
            "format": self.output_format,
            "total_words": self.total_words,
            "total_duration_seconds": round(total, 2),
            "total_duration": format_duration(total),
            "chapters": [r.to_dict() for r in self.results],
        }
        path = out / "audiobook.json"
        path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return path

    def _write_playlist(self, out: Path) -> Path:
        lines = ["#EXTM3U", f"#PLAYLIST:{self.book.title}"]
        for r in self.results:
            lines.append(f"#EXTINF:{int(r.duration_seconds)},{r.title}")
            lines.append(r.file_name)
        lines.append("00 - Full Audiobook." + self.output_format.lower().lstrip("."))
        path = out / "audiobook.m3u"
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return path
