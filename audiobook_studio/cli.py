"""Command-line interface for the Local AI Audiobook Studio.

Examples:
    python -m audiobook_studio --input samples/the-lighthouse-keeper.txt
    python -m audiobook_studio --input book.pdf --voice am_adam --format wav
    python -m audiobook_studio --input book.txt --chapters-only
    python -m audiobook_studio --list-voices
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .audio import format_duration
from .engine import TTSEngine
from .project import AudiobookProject
from .voices import VOICES


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="audiobook-studio",
        description="Turn a book (.txt/.md/.pdf/.epub) into a narrated "
                    "audiobook — fully local, no API key, no upload.",
    )
    p.add_argument("--input", "-i", help="Book file: .txt, .md, .pdf or .epub")
    p.add_argument("--output", "-o", default="output",
                   help="Output folder (default: output)")
    p.add_argument("--voice", default="af_heart",
                   help="Narrator voice id (default: af_heart)")
    p.add_argument("--chapter-voice", action="append", default=[],
                   metavar="N:VOICE",
                   help="Voice for one chapter, e.g. --chapter-voice 2:am_adam "
                        "(repeatable)")
    p.add_argument("--speed", type=float, default=1.0,
                   help="Narration speed 0.5–2.0 (default: 1.0)")
    p.add_argument("--pause", type=float, default=1.0,
                   help="Pause between chapters in seconds (default: 1.0)")
    p.add_argument("--format", choices=["mp3", "wav"], default="mp3",
                   help="Output audio format (default: mp3)")
    p.add_argument("--chapters-only", action="store_true",
                   help="Only show the chapter plan, do not generate audio")
    p.add_argument("--list-voices", action="store_true",
                   help="List all curated voices and exit")
    p.add_argument("--json", action="store_true",
                   help="Print the chapter plan / results as JSON")
    return p


def list_voices() -> int:
    print(f"{'ID':<14}{'Voice':<12}{'Gender':<8}{'Accent':<10}Language")
    print("-" * 60)
    for v in VOICES:
        print(f"{v.id:<14}{v.name:<12}{v.gender:<8}{v.accent:<10}{v.lang}")
    return 0


def _parse_chapter_voices(args) -> dict[int, str]:
    out: dict[int, str] = {}
    for item in args.chapter_voice:
        try:
            num, voice = item.split(":", 1)
            out[int(num)] = voice.strip()
        except ValueError:
            raise SystemExit(f"Bad --chapter-voice {item!r}; use N:VOICE.")
    return out


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.list_voices:
        return list_voices()
    if not args.input:
        print("error: --input is required (or use --list-voices)",
              file=sys.stderr)
        return 2
    if not 0.5 <= args.speed <= 2.0:
        print("error: --speed must be between 0.5 and 2.0", file=sys.stderr)
        return 2

    try:
        project = AudiobookProject.from_file(
            args.input,
            narrator_voice=args.voice,
            speed=args.speed,
            pause_seconds=args.pause,
            output_format=args.format,
            chapter_voices=_parse_chapter_voices(args),
        )
    except (ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    plan = project.chapter_plan()
    if args.json:
        print(json.dumps(
            {"title": project.book.title, "author": project.book.author,
             "total_words": project.total_words,
             "estimated_minutes": round(project.total_minutes, 1),
             "chapters": plan},
            indent=2,
        ))
    else:
        print(f"\n{project.book.title} — {project.book.author}")
        print(f"{len(plan)} chapters · {project.total_words} words · "
              f"~{project.total_minutes:.1f} min at {args.speed}x")
        print(f"{'Ch':<4}{'Title':<42}{'Words':<8}{'Est.':<8}Voice")
        print("-" * 78)
        for c in plan:
            print(f"{c['number']:<4}{c['title'][:40]:<42}{c['words']:<8}"
                  f"{c['estimated']:<8}{c['voice']}")
    if args.chapters_only:
        return 0

    engine = TTSEngine()
    if not engine.model_ready():
        print("\nFirst run: downloading the Kokoro model (~338 MB) …")
    print(f"\nGenerating audiobook → {args.output}/")

    def progress(done, total, title):
        print(f"  [{done}/{total}] {title}")

    try:
        results = project.generate(args.output, engine=engine,
                                   progress_cb=progress)
    except (ValueError, RuntimeError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1

    total = sum(r.duration_seconds for r in results)
    print(f"\nDone: {len(results)} chapters, {format_duration(total)} total.")
    print(f"  Chapters: {args.output}/")
    print(f"  Full audiobook: {args.output}/00 - Full Audiobook.{args.format}")
    print(f"  Metadata: {args.output}/audiobook.json")
    print(f"  Playlist: {args.output}/audiobook.m3u")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
