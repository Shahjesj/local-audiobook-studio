"""Book loading, text cleaning and chapter splitting.

Supported inputs: .txt, .md, .pdf (pypdf), .epub (ebooklib).
Everything runs locally; nothing is uploaded anywhere.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

# ~150 words per minute is a realistic narration pace for Kokoro.
WORDS_PER_MINUTE = 150
# A chapter longer than this gets split on paragraph boundaries so no
# single synthesis job is huge.
MAX_CHAPTER_WORDS = 2500


@dataclass
class Chapter:
    """One chapter of a book, ready to narrate."""

    number: int
    title: str
    text: str

    @property
    def words(self) -> int:
        return len(self.text.split())

    @property
    def estimated_seconds(self) -> float:
        return self.words / WORDS_PER_MINUTE * 60.0

    @property
    def estimated_minutes(self) -> float:
        return self.estimated_seconds / 60.0


@dataclass
class Book:
    """A loaded book: title, author guess, chapters."""

    title: str
    author: str = "Unknown author"
    chapters: list[Chapter] = field(default_factory=list)
    source_path: str = ""

    @property
    def total_words(self) -> int:
        return sum(c.words for c in self.chapters)

    @property
    def total_seconds(self) -> float:
        return sum(c.estimated_seconds for c in self.chapters)

    @property
    def total_minutes(self) -> float:
        return self.total_seconds / 60.0

    def chapter(self, number: int) -> Chapter:
        for c in self.chapters:
            if c.number == number:
                return c
        raise ValueError(f"No chapter {number}")


# ---------------------------------------------------------------------------
# Cleaning
# ---------------------------------------------------------------------------

_PAGE_NUMBER_RE = re.compile(r"^\s*\d{1,4}\s*$", re.MULTILINE)
_REPEATED_HEADER_RE = re.compile(r"^(?:.*\n){0,2}?(.+)\n(?:.*\n){3,}", re.MULTILINE)


def clean_text(text: str) -> str:
    """Clean raw book text for narration.

    - fixes hyphenated line-breaks (``exam-\nple`` -> ``example``)
    - removes standalone page numbers
    - collapses 3+ blank lines to a paragraph break
    - strips stray control characters, keeps normal punctuation
    """
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # hyphenated line break: word- + newline + word -> joined word
    text = re.sub(r"([A-Za-z])-\n([A-Za-z])", r"\1\2", text)
    # standalone page-number lines
    text = _PAGE_NUMBER_RE.sub("", text)
    # collapse long blank runs
    text = re.sub(r"\n{3,}", "\n\n", text)
    # strip control chars except newline/tab
    text = "".join(ch for ch in text if ch in ("\n", "\t") or ord(ch) >= 32)
    # trim each line, drop empty lines at the edges
    lines = [ln.rstrip() for ln in text.split("\n")]
    return "\n".join(lines).strip()


def _strip_repeated_headers(text: str) -> str:
    """Drop lines that repeat identically 4+ times (running headers)."""
    from collections import Counter

    lines = [ln.strip() for ln in text.split("\n") if ln.strip()]
    counts = Counter(lines)
    repeated = {ln for ln, n in counts.items() if n >= 4 and len(ln) < 80}
    if not repeated:
        return text
    kept = [ln for ln in text.split("\n") if ln.strip() not in repeated]
    return "\n".join(kept)


# ---------------------------------------------------------------------------
# Chapter splitting
# ---------------------------------------------------------------------------

_CHAPTER_HEADING_RE = re.compile(
    r"^\s*(?:chapter|part|section|book)\s+"
    r"(?:[IVXLCDM0-9]+|[A-Za-z]+)\b.*$",
    re.IGNORECASE | re.MULTILINE,
)
_MARKDOWN_HEADING_RE = re.compile(r"^#{1,3}\s+(.+)$", re.MULTILINE)


def _split_on_headings(text: str) -> list[tuple[str, str]]:
    """Split text at chapter headings. Returns [(title, body), ...]."""
    matches = list(_CHAPTER_HEADING_RE.finditer(text))
    md_matches = list(_MARKDOWN_HEADING_RE.finditer(text))
    # Prefer markdown headings when the file is mostly markdown.
    if len(md_matches) >= 2 and len(md_matches) >= len(matches):
        return _split_by_matches(text, md_matches, group=1)
    if matches:
        return _split_by_matches(text, matches, group=0)
    return []


def _split_by_matches(text, matches, group: int) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for i, m in enumerate(matches):
        start = m.end()
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        title = m.group(group).strip().strip("#").strip()
        body = text[start:end].strip()
        if body:
            out.append((title, body))
    return out


def _split_on_blank_blocks(text: str) -> list[tuple[str, str]]:
    """No headings found: split on big blank gaps, then by word count."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    if not paras:
        return []
    # Group paragraphs into chunks of <= MAX_CHAPTER_WORDS.
    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    for p in paras:
        w = len(p.split())
        if current and current_words + w > MAX_CHAPTER_WORDS:
            chunks.append("\n\n".join(current))
            current, current_words = [], 0
        current.append(p)
        current_words += w
    if current:
        chunks.append("\n\n".join(current))
    return [(f"Part {i + 1}", chunk) for i, chunk in enumerate(chunks)]


def _split_long_chapter(title: str, body: str) -> list[tuple[str, str]]:
    """Split an over-long chapter on paragraph boundaries."""
    paras = [p.strip() for p in re.split(r"\n\s*\n", body) if p.strip()]
    chunks: list[str] = []
    current: list[str] = []
    current_words = 0
    for p in paras:
        w = len(p.split())
        if current and current_words + w > MAX_CHAPTER_WORDS:
            chunks.append("\n\n".join(current))
            current, current_words = [], 0
        current.append(p)
        current_words += w
    if current:
        chunks.append("\n\n".join(current))
    if len(chunks) <= 1:
        return [(title, body)]
    return [
        (title if i == 0 else f"{title} (continued {i + 1})", chunk)
        for i, chunk in enumerate(chunks)
    ]


def split_chapters(text: str) -> list[Chapter]:
    """Split cleaned text into chapters."""
    text = clean_text(_strip_repeated_headers(text))
    if not text:
        return []
    parts = _split_on_headings(text) or _split_on_blank_blocks(text)
    chapters: list[Chapter] = []
    for title, body in parts:
        for sub_title, sub_body in _split_long_chapter(title, body):
            chapters.append(
                Chapter(number=len(chapters) + 1, title=sub_title, text=sub_body)
            )
    if not chapters:
        chapters = [Chapter(number=1, title="Chapter 1", text=text)]
    return chapters


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def _title_from_path(path: Path) -> str:
    return path.stem.replace("_", " ").replace("-", " ").title()


def load_txt(path: Path) -> Book:
    text = path.read_text(encoding="utf-8", errors="replace")
    return Book(title=_title_from_path(path), source_path=str(path),
                chapters=split_chapters(text))


def load_md(path: Path) -> Book:
    raw = path.read_text(encoding="utf-8", errors="replace")
    # Strip markdown formatting that should not be read aloud.
    text = re.sub(r"!\[.*?\]\(.*?\)", "", raw)          # images
    text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)  # links -> text
    text = re.sub(r"[*_`~]+", "", text)                  # emphasis/code marks
    text = re.sub(r"^>\s?", "", text, flags=re.MULTILINE)
    return Book(title=_title_from_path(path), source_path=str(path),
                chapters=split_chapters(text))


def load_pdf(path: Path) -> Book:
    from pypdf import PdfReader

    reader = PdfReader(str(path))
    pages = []
    for page in reader.pages:
        pages.append(page.extract_text() or "")
    text = "\n".join(pages)
    title = _title_from_path(path)
    try:
        meta = reader.metadata
        if meta and meta.title:
            title = str(meta.title)
    except Exception:
        pass
    return Book(title=title, source_path=str(path),
                chapters=split_chapters(text))


def load_epub(path: Path) -> Book:
    import ebooklib
    from ebooklib import epub
    from bs4 import BeautifulSoup

    book = epub.read_epub(str(path))
    title = _title_from_path(path)
    author = "Unknown author"
    try:
        md = book.get_metadata("DC", "title")
        if md:
            title = str(md[0][0])
        au = book.get_metadata("DC", "creator")
        if au:
            author = str(au[0][0])
    except Exception:
        pass
    parts: list[str] = []
    for item in book.get_items():
        if item.get_type() == ebooklib.ITEM_DOCUMENT:
            soup = BeautifulSoup(item.get_content(), "html.parser")
            parts.append(soup.get_text("\n"))
    return Book(title=title, author=author, source_path=str(path),
                chapters=split_chapters("\n".join(parts)))


LOADERS = {".txt": load_txt, ".md": load_md, ".pdf": load_pdf, ".epub": load_epub}


def load_book(path: str | Path) -> Book:
    """Load a book file into chapters. Raises ValueError for bad input."""
    p = Path(path)
    if not p.exists():
        raise ValueError(f"Book file not found: {path}")
    loader = LOADERS.get(p.suffix.lower())
    if loader is None:
        raise ValueError(
            f"Unsupported file type {p.suffix!r}. Use .txt, .md, .pdf or .epub."
        )
    book = loader(p)
    if not book.chapters or book.total_words == 0:
        raise ValueError(f"No readable text found in {path}")
    return book


def estimate_duration_minutes(words: int, speed: float = 1.0) -> float:
    """Estimated narration time in minutes for a word count at a speed."""
    if speed <= 0:
        raise ValueError("speed must be > 0")
    return words / WORDS_PER_MINUTE / speed
