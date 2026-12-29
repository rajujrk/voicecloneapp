"""Marks a transcript with the expression tags that Speak understands.

pauses      measured from the silence between lines
whispering  heard in the recording: whispered speech has no pitch
moods       read from the words by a local emotion model, where the emotion is clear
"""
import numpy as np

from . import tags

PAUSE = 0.9          # shortest silence worth a tag, in seconds
CLEAR = 0.5          # how sure the emotion model has to be, 0 to 1
WHISPER_VOICED = 0.12


def voiced_share(x: np.ndarray, sr: int = 16000) -> float:
    """Share of the loud part of a recording that has a pitch. Normal speech is well above a third."""
    import pyworld as pw
    if len(x) < sr * 0.4:
        return 1.0
    f0, _ = pw.dio(x.astype(np.float64), sr, f0_floor=70, f0_ceil=500, frame_period=10)
    hop = sr // 100
    frames = [np.sqrt(np.mean(x[i * hop: (i + 1) * hop] ** 2)) for i in range(min(len(f0), len(x) // hop))]
    loud = np.array(frames) > 0.25 * np.percentile(frames, 95)
    return float((f0[: len(loud)][loud] > 0).mean()) if loud.any() else 1.0


def pause_after(line: dict, following: dict | None) -> str:
    gap = following["start"] - line["end"] if following else 0
    return f" [pause {min(round(gap * 2) / 2, 10):g}]" if gap >= PAUSE else ""


def annotate(lines: list[dict], x: np.ndarray, language: str) -> list[dict]:
    """`x` is the recording at 16 kHz. Every line carries its own tags, so lines can be edited or moved."""
    moods = tags.tags_for(language)["moods"]
    found: list[str | None] = [None] * len(lines)
    if moods:
        found = tags.moods_of([line["text"] for line in lines], language, CLEAR)
        for i, line in enumerate(lines):
            if voiced_share(x[int(line["start"] * 16000): int(line["end"] * 16000)]) < WHISPER_VOICED:
                found[i] = "whispering"
    return [line | {"text": (f"[{mood}] " if mood else "") + line["text"] + pause_after(line, following)}
            for line, mood, following in zip(lines, found, [*lines[1:], None])]
