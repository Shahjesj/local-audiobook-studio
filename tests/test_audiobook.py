"""Tests for the Local AI Audiobook Studio (pytest)."""

import json
from pathlib import Path

import pytest

from audiobook_studio.audio import (
    format_duration, is_silent, join_chapters, rms, silence, write_wav,
)
from audiobook_studio.book import (
    clean_text, estimate_duration_minutes, load_book, split_chapters,
)
from audiobook_studio.cli import build_parser, main as cli_main
from audiobook_studio.project import AudiobookProject
from audiobook_studio.voices import get_voice, voice_lang

SAMPLE = Path(__file__).resolve().parent.parent / "samples" / "the-lighthouse-keeper.md"


# -- book / chapters -------------------------------------------------------
def test_clean_text_fixes_hyphenation_and_page_numbers():
    raw = "The exam-\nple was on page\n12\n\n\n\nNext line."
    out = clean_text(raw)
    assert "example" in out
    assert "\n12\n" not in out


def test_split_chapters_on_headings():
    text = "# Chapter 1 — Start\n\nHello world.\n\n# Chapter 2 — Middle\n\nMore words here."
    chapters = split_chapters(text)
    assert len(chapters) == 2
    assert chapters[0].title.startswith("Chapter 1")
    assert chapters[1].title.startswith("Chapter 2")


def test_split_chapters_no_headings_splits_by_words():
    text = "\n\n".join(f"Paragraph {i} " + "word " * 40 for i in range(60))
    chapters = split_chapters(text)
    assert len(chapters) >= 2
    assert all(c.words > 0 for c in chapters)


def test_load_sample_book():
    book = load_book(SAMPLE)
    assert book.title == "The Lighthouse Keeper"
    assert len(book.chapters) == 3
    assert book.total_words > 400
    assert book.total_minutes > 2


def test_load_missing_file_raises():
    with pytest.raises(ValueError, match="not found"):
        load_book("no-such-book.txt")


def test_load_unsupported_type_raises(tmp_path):
    p = tmp_path / "book.docx"
    p.write_text("hello")
    with pytest.raises(ValueError, match="Unsupported"):
        load_book(p)


def test_estimate_duration():
    assert estimate_duration_minutes(150) == pytest.approx(1.0)
    assert estimate_duration_minutes(150, speed=2.0) == pytest.approx(0.5)
    with pytest.raises(ValueError):
        estimate_duration_minutes(100, speed=0)


# -- voices ----------------------------------------------------------------
def test_voice_lookup_and_lang():
    v = get_voice("af_heart")
    assert v.lang == "en-us"
    assert voice_lang("hf_alpha") == "hi"
    with pytest.raises(ValueError):
        get_voice("xx_nope")


# -- project ---------------------------------------------------------------
def test_chapter_plan_and_voice_assignment():
    project = AudiobookProject.from_file(SAMPLE)
    plan = project.chapter_plan()
    assert len(plan) == 3
    assert plan[0]["voice"] == "af_heart"
    project.set_voice(2, "am_adam")
    assert project.voice_for(2) == "am_adam"
    assert project.voice_for(1) == "af_heart"
    with pytest.raises(ValueError):
        project.set_voice(1, "xx_nope")
    with pytest.raises(ValueError):
        project.set_voice(99, "af_heart")


def test_project_total_minutes_scales_with_speed():
    project = AudiobookProject.from_file(SAMPLE, speed=1.0)
    fast = AudiobookProject.from_file(SAMPLE, speed=2.0)
    assert fast.total_minutes == pytest.approx(project.total_minutes / 2)


# -- audio helpers ---------------------------------------------------------
def test_format_duration():
    assert format_duration(65) == "1:05"
    assert format_duration(3661) == "1:01:01"
    assert format_duration(45) == "0:45"


def test_silence_and_join():
    a = silence(1.0)
    assert len(a) == 24000
    assert is_silent(a)
    joined = join_chapters([silence(0.5), silence(0.5)], pause_seconds=1.0)
    assert len(joined) == 48000  # 0.5 + 1.0 pause + 0.5
    assert rms(silence(1.0)) == 0.0


def test_write_wav_round_trip(tmp_path):
    import numpy as np

    from audiobook_studio.audio import read_wav

    samples = np.sin(np.linspace(0, 100, 24000)).astype("float32") * 0.5
    out = write_wav(samples, tmp_path / "test.wav")
    assert out.exists()
    back, sr = read_wav(out)
    assert sr == 24000
    assert len(back) == 24000
    assert rms(back) > 0.1


# -- CLI -------------------------------------------------------------------
def test_cli_parser_defaults():
    args = build_parser().parse_args(["--input", "book.txt"])
    assert args.voice == "af_heart"
    assert args.format == "mp3"
    assert args.speed == 1.0


def test_cli_chapters_only(capsys):
    code = cli_main(["--input", str(SAMPLE), "--chapters-only"])
    assert code == 0
    out = capsys.readouterr().out
    assert "The Lighthouse Keeper" in out
    assert "Chapter 1" in out


def test_cli_chapters_only_json(capsys):
    code = cli_main(["--input", str(SAMPLE), "--chapters-only", "--json"])
    assert code == 0
    data = json.loads(capsys.readouterr().out)
    assert len(data["chapters"]) == 3
    assert data["total_words"] > 400


def test_cli_list_voices(capsys):
    assert cli_main(["--list-voices"]) == 0
    assert "af_heart" in capsys.readouterr().out


def test_cli_missing_input_returns_error():
    assert cli_main([]) == 2
    assert cli_main(["--input", str(SAMPLE), "--speed", "9"]) == 2


# -- real generation (slow, uses the Kokoro model) --------------------------
def test_generate_one_chapter_real_audio(tmp_path):
    """End-to-end: narrate chapter 1 of the sample book for real."""
    from audiobook_studio.engine import TTSEngine

    project = AudiobookProject.from_file(SAMPLE, output_format="wav")
    chapter = project.book.chapters[0]
    engine = TTSEngine()
    result = project.generate_chapter(chapter, engine, tmp_path)
    assert result.duration_seconds > 20  # ~194 words ≈ 75 s at 1x
    assert result.voice == "af_heart"
    out_file = tmp_path / result.file_name
    assert out_file.exists() and out_file.stat().st_size > 10_000
    from audiobook_studio.audio import read_wav

    samples, _sr = read_wav(out_file)
    assert not is_silent(samples)
