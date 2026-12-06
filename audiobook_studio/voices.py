"""Curated voice catalogue for the Audiobook Studio.

Kokoro-82M ships 54 voices. We curate 14 of the best for audiobook
narration across 5 languages so the picker stays usable; the full list
is still available through ``TTSEngine.voices()``.

Voice id prefixes (Kokoro naming): a = American, b = British,
h = Hindi, j = Japanese, z = Mandarin. Second letter: f = female,
m = male.
"""

from dataclasses import dataclass

LANG_CODES = {
    "en-us": "English (US)",
    "en-gb": "English (UK)",
    "hi": "Hindi",
    "ja": "Japanese",
    "zh": "Mandarin",
}


@dataclass(frozen=True)
class Voice:
    """One curated narration voice."""

    id: str
    name: str
    gender: str
    accent: str
    lang: str
    blurb: str = ""

    @property
    def label(self) -> str:
        return f"{self.name} — {self.gender}, {self.accent}"


VOICES = [
    Voice("af_heart", "Heart", "Female", "American", "en-us", "Warm, clear narrator"),
    Voice("af_bella", "Bella", "Female", "American", "en-us", "Bright storyteller"),
    Voice("af_sarah", "Sarah", "Female", "American", "en-us", "Calm, steady pace"),
    Voice("af_sky", "Sky", "Female", "American", "en-us", "Soft and gentle"),
    Voice("am_adam", "Adam", "Male", "American", "en-us", "Deep narrator"),
    Voice("am_michael", "Michael", "Male", "American", "en-us", "Confident, classic"),
    Voice("am_eric", "Eric", "Male", "American", "en-us", "Friendly and warm"),
    Voice("bf_emma", "Emma", "Female", "British", "en-gb", "Elegant narrator"),
    Voice("bf_alice", "Alice", "Female", "British", "en-gb", "Crisp storyteller"),
    Voice("bm_george", "George", "Male", "British", "en-gb", "Rich, classic voice"),
    Voice("bm_lewis", "Lewis", "Male", "British", "en-gb", "Measured and calm"),
    Voice("hf_alpha", "Alpha", "Female", "Hindi", "hi", "Hindi narrator"),
    Voice("hm_omega", "Omega", "Male", "Hindi", "hi", "Hindi narrator"),
    Voice("zf_xiaoxiao", "Xiaoxiao", "Female", "Mandarin", "zh", "Mandarin narrator"),
]

DEFAULT_VOICE = "af_heart"

_BY_ID = {v.id: v for v in VOICES}


def get_voice(voice_id: str) -> Voice:
    try:
        return _BY_ID[voice_id]
    except KeyError:
        raise ValueError(
            f"Unknown voice {voice_id!r}. Run with --list-voices to see all voices."
        ) from None


def voices_for_lang(lang: str) -> list[Voice]:
    if not lang:
        return list(VOICES)
    return [v for v in VOICES if v.lang == lang]


def voice_lang(voice_id: str) -> str:
    """Kokoro lang code for a voice id, from its prefix."""
    if voice_id in _BY_ID:
        return _BY_ID[voice_id].lang
    prefix = voice_id[0] if voice_id else "a"
    return {
        "a": "en-us", "b": "en-gb", "e": "es", "f": "fr",
        "h": "hi", "i": "it", "j": "ja", "p": "pt-br", "z": "zh",
    }.get(prefix, "en-us")
