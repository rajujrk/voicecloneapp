"""Text to speech for text of any length."""
import re

import numpy as np

from . import engine, media, tags
from .config import SR

# Rough speaking rates, characters per second; used only to catch a take that went wrong
_RATE = {"en": 15, "fr": 15, "de": 14, "it": 15, "ko": 7, "zh": 4.5, "ta": 13}


def _plausible(x: np.ndarray, text: str, language: str) -> bool:
    letters = len(re.sub(r"[\W_]", "", tags.strip_tags(text)))
    if letters < 12:
        return len(x) > 0.15 * SR
    expected = letters * 1.2 / _RATE[language]
    return 0.4 * expected < len(x) / SR < 2.6 * expected + 1.5


def speak_text(text: str, voice: dict, language: str, quality: str | None, seed: int,
               speed: float = 1.0, progress=lambda done, total: None) -> np.ndarray:
    name = engine.engine_for(language, quality)
    chunks = tags.parse(text, language, engine.SPEECH_LIMIT[name])
    if not any(c.text for c in chunks):
        raise media.MediaError("There is nothing to read. Add some words as well as tags.")
    parts = []
    for i, chunk in enumerate(chunks):
        progress(i, len(chunks))
        if chunk.text:
            x = engine.speak(chunk, voice, language, name, seed + i)
            if not _plausible(x, chunk.text, language):  # skipped or rambling: one more try
                x = engine.speak(chunk, voice, language, name, seed + i + 10_007)
            parts.append(media.fade(media.trim(x)))
        if chunk.pause and i < len(chunks) - 1 or not chunk.text:
            parts.append(np.zeros(int(chunk.pause * SR), dtype=np.float32))
    progress(len(chunks), len(chunks))
    out = media.level(np.concatenate(parts))
    return media.tempo(out, speed)


def warnings_for(text: str, language: str) -> list[str]:
    found = []
    plain = tags.strip_tags(text)
    if language == "ta" and re.search(r"[A-Za-z]", plain):
        found.append("English letters are skipped in Tamil speech. Write those words in Tamil script.")
    unknown = {t for t in re.findall(r"\[[^\[\]\n]{1,30}\]", tags.TAG.sub("", text))}
    if unknown:
        found.append(f"Kural does not know {', '.join(sorted(unknown))}, so it may be read aloud.")
    used = {m["name"].lower() for m in tags.TAG.finditer(text) if m["name"]} - {"neutral"}
    allowed = tags.tags_for(language)
    ignored = used - set(allowed["sounds"]) - set(allowed["moods"])
    if ignored:
        found.append(f"These tags have no effect in this language: {', '.join(sorted(ignored))}.")
    return found
