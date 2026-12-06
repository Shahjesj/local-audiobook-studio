# Local AI Audiobook Studio

> **Turn any book into a narrated audiobook — on your own computer.**
> No upload. No subscription. No API key. No account.

![GUI](docs/screenshot.png)

Drop in a `.txt`, `.md`, `.pdf` or `.epub` book. The studio splits it into
chapters, lets you pick a different narrator voice for each chapter, and
generates a real audiobook — one audio file per chapter, a combined file,
a playlist and a metadata file — using the Kokoro-82M neural voice model
running locally with ONNX.

## Why local?

| | This studio | Cloud audiobook services |
|---|---|---|
| Your book | Never leaves your computer | Uploaded to a server |
| Cost | Free, forever | Per-minute / per-book fees |
| Account / API key | None | Required |
| Offline | Yes, after first run | No |
| Voice per chapter | Yes, pick any of 14 voices | Usually one voice |
| Speed / pause control | Yes | Varies |

## What it does

- **Book loading** — `.txt`, `.md`, `.pdf`, `.epub`; automatic chapter
  detection (headings, or word-count chunks), text cleaning (page numbers,
  hyphenated line-breaks, repeated headers removed).
- **Narration** — Kokoro-82M (the same 82M model behind many in-browser TTS
  tools), 14 curated voices across English (US/UK), Hindi and Mandarin.
  A different voice per chapter, speed 0.5×–2.0×, pause between chapters.
- **Output** — one MP3/WAV per chapter + a combined full-audiobook file,
  `audiobook.json` metadata (title, author, durations, chapter list) and
  an `audiobook.m3u` playlist.
- **Two ways to use it** — a modern dark GUI, or a batch-friendly CLI.
- **Estimated time upfront** — the chapter list shows word counts and
  estimated narration time before you generate anything.

## Trending inspiration — and how this is different

GitHub Trending in December 2026 is full of local voice AI. The most
visible one is **VoiceStudio** (debpalash/VoiceStudio) — an open-source,
fully-local ElevenLabs alternative with voice cloning, voice design,
video dubbing, dictation, transcription and audiobook creation.

This studio is **not** VoiceStudio, not affiliated with it, and not a copy
of it. It does one thing, and does it simply:

- **Audiobooks only.** No cloning, no dubbing, no dictation — just
  book → chapters → narrated audiobook, done well.
- **Simpler to run.** One command (`./run.sh`), no setup wizard, no
  account, model auto-downloads once (~338 MB) and then works offline.
- **Voice per chapter is front and centre.** Each chapter row has its own
  voice picker — cast a different narrator for each chapter in seconds.
- **Honest scope.** It uses the Kokoro-82M model (great English/Hindi
  narration, CPU-friendly) rather than promising studio-grade cloning.

If you want a full voice-cloning suite, VoiceStudio is the tool for that.
If you want to turn a book into an audiobook in one sitting, this is the
simpler tool.

## Quick start

```bash
git clone https://github.com/Shahjesj/local-audiobook-studio.git
cd local-audiobook-studio
./run.sh            # macOS / Linux — creates venv, installs deps, opens the GUI
# run.bat           # Windows
```

First run downloads the Kokoro model (~338 MB) once, then works offline.
Or install manually:

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m audiobook_studio        # GUI
```

## GUI

1. **Browse** for a book file.
2. Check the chapter list — words and estimated time per chapter.
3. Pick the narrator voice, or a different voice per chapter.
4. Set speed, pause and format (MP3/WAV).
5. Press **Generate audiobook** and watch per-chapter progress.

## CLI

```bash
# See the chapter plan without generating audio
python -m audiobook_studio --input book.pdf --chapters-only

# Generate the whole audiobook
python -m audiobook_studio --input book.txt --voice af_heart \
    --chapter-voice 2:am_adam --chapter-voice 3:bf_emma \
    --speed 1.0 --format mp3 --output my-audiobook/

# List voices
python -m audiobook_studio --list-voices

# WAV instead of MP3 (no ffmpeg needed)
python -m audiobook_studio --input book.epub --format wav
```

## Sample audiobook

`samples/the-lighthouse-keeper.md` is a short original story (3 chapters,
486 words, ~3 minutes). It was generated with this tool:

```bash
python -m audiobook_studio --input samples/the-lighthouse-keeper.md \
    --voice af_heart --chapter-voice 2:am_adam --chapter-voice 3:bf_emma \
    --output samples/audiobook --format mp3
```

Listen to a chapter in `samples/audiobook/` — chapter 1 is also saved as
`samples/chapter-01.wav`.

## Output layout

```
my-audiobook/
├── 01 - Chapter_1_The_Last_Light.mp3
├── 02 - Chapter_2_The_Storm.mp3
├── 03 - Chapter_3_Morning.mp3
├── 00 - Full Audiobook.mp3
├── audiobook.json        # title, author, durations, chapter list
└── audiobook.m3u         # playlist
```

## Voices

| Voice | Gender | Accent |
|---|---|---|
| Heart, Bella, Sarah, Sky | Female | American |
| Adam, Michael, Eric | Male | American |
| Emma, Alice | Female | British |
| George, Lewis | Male | British |
| Alpha, Omega | Female / Male | Hindi |
| Xiaoxiao | Female | Mandarin |

All 54 Kokoro voices are available through the engine; these 14 are
curated for narration.

## Tech

Python · Kokoro-82M (ONNX Runtime) · CustomTkinter GUI · pypdf · ebooklib ·
soundfile · ffmpeg (MP3 export only) · pytest

## Limitations

- Generation is CPU-bound (roughly real-time on a modern laptop); no GPU use.
- English voices are the strongest in Kokoro-82M; other languages vary.
- EPUB support needs clean, text-based EPUBs; scanned/image PDFs have no
  extractable text and will fail with a clear error.
- MP3 export needs `ffmpeg` installed; WAV always works without it.

## Project structure

```
audiobook_studio/
├── book.py      # loaders (.txt/.md/.pdf/.epub), cleaning, chapter splitting
├── engine.py    # Kokoro-82M TTS engine (local, offline after first run)
├── voices.py    # curated voice catalogue
├── audio.py     # WAV/MP3 writing, joining, durations
├── project.py   # audiobook project: voices per chapter, export, metadata
├── cli.py       # command-line interface
└── gui.py       # CustomTkinter dark GUI
tests/           # pytest — chapter splitting, voices, audio, CLI, real TTS
samples/         # original sample story + generated sample audiobook
docs/            # screenshots
```

## License

MIT — free and open source. Built by [Shakhar Deb](https://github.com/Shahjesj).
