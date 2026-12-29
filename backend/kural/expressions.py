"""Marks a transcript with the expression tags that Speak understands.

pauses      measured from the silence between lines
sounds      laughs, sighs, coughs and throat clearing, heard in the recording (English)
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


def pause_after(line: dict, following: dict | None, busy: float = 0.0) -> str:
    """A pause tag for the silence after a line. `busy` seconds of it are filled by sounds such as a laugh."""
    gap = following["start"] - line["end"] - busy if following else 0
    return f" [pause {min(round(gap * 2) / 2, 10):g}]" if gap >= PAUSE else ""


def place_sounds(lines: list[dict], heard: list[tuple[float, str]]) -> tuple[list[str], list[float]]:
    """Write each sound between the words where it was heard. Lines need their `words`: (start, end, text).
    Returns the text of every line, and the seconds of silence after it that sounds fill."""
    # Whisper lets the first word of a line start too early, over the sound before it, so only its end counts
    spots = [(i, j, w[1] if j == 0 else (w[0] + w[1]) / 2) for i, line in enumerate(lines) for j, w in enumerate(line["words"])]
    put: dict[tuple[int, int], list[str]] = {}
    busy = [0.0] * len(lines)
    for at, tag in heard:
        before = [s for s in spots if s[2] < at]
        i, j = (before[-1][0], before[-1][1] + 1) if before else (0, 0)
        put.setdefault((i, j), []).append(f"[{tag}]")
        if j == len(lines[i]["words"]):
            busy[i] += 1.0
    texts = []
    for i, line in enumerate(lines):
        if not any(k[0] == i for k in put):
            texts.append(line["text"])
            continue
        out = ""
        for j in range(len(line["words"]) + 1):
            for tag in put.get((i, j), []):
                out = out.rstrip() + f" {tag}"
            if j < len(line["words"]):
                word = line["words"][j][2]
                out += word if word.startswith(" ") or not out.endswith("]") else f" {word}"
        texts.append(out.strip())
    return texts, busy


def annotate(lines: list[dict], x: np.ndarray, language: str, load_audio=None) -> list[dict]:
    """`x` is the recording at 16 kHz. Every line carries its own tags, so lines can be edited or moved.
    `load_audio` gives the recording at 32 kHz, in which sounds are looked for."""
    allowed = tags.tags_for(language)
    found: list[str | None] = [None] * len(lines)
    if allowed["moods"]:
        found = tags.moods_of([line["text"] for line in lines], language, CLEAR)
        for i, line in enumerate(lines):
            if voiced_share(x[int(line["start"] * 16000): int(line["end"] * 16000)]) < WHISPER_VOICED:
                found[i] = "whispering"
    texts, busy = [line["text"] for line in lines], [0.0] * len(lines)
    if allowed["sounds"] and load_audio:
        from . import engine, sounds
        heard = sounds.find(engine.get("sounds"), load_audio())
        texts, busy = place_sounds(lines, [(at, tag) for at, tag in heard if tag in allowed["sounds"]])
    return [line | {"text": (f"[{mood}] " if mood else "") + text + pause_after(line, following, filled)}
            for line, text, mood, following, filled in zip(lines, texts, found, [*lines[1:], None], busy)]
