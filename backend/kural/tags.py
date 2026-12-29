"""Expression tags: parsing what the user wrote, and suggesting tags with a local emotion model.

Sounds     [laugh] [sigh] ...      played once, where they are written. English only.
Moods      [happy] [whispering]... colour everything after them until another mood, [neutral],
                                   or the end of the paragraph.
Pauses     [pause] [pause 1.5]     silence, in seconds. Every language.
"""
import re
import threading
from dataclasses import dataclass

SOUNDS = ["laugh", "chuckle", "sigh", "gasp", "cough", "groan", "sniff", "shush", "clear throat"]
# mood -> (exaggeration, cfg_weight, temperature) for the multilingual model, which has no tag tokens
MOODS = {
    "happy": (0.75, 0.45, 0.85),
    "surprised": (0.9, 0.4, 0.9),
    "angry": (1.0, 0.4, 0.85),
    "fear": (0.85, 0.4, 0.9),
    "crying": (0.8, 0.3, 0.9),
    "whispering": (0.25, 0.3, 0.7),
    "sarcastic": (0.7, 0.35, 0.9),
    "dramatic": (0.95, 0.3, 0.85),
    "narration": (0.4, 0.5, 0.7),
    "advertisement": (0.8, 0.5, 0.8),
}
_KNOWN = "|".join(re.escape(t) for t in [*SOUNDS, *MOODS, "neutral"])
TAG = re.compile(rf"\[\s*(?:(?P<name>{_KNOWN})|pause(?:\s+(?P<sec>\d+(?:\.\d+)?)\s*s?)?)\s*\]", re.I)
_SENTENCE = re.compile(r"\s*[^.!?。！？…\n]+(?:[.!?。！？…]+[\"'”’»)]*|(?=\n)|$)", re.S)


def tags_for(language: str) -> dict:
    return {
        "sounds": SOUNDS if language == "en" else [],
        "moods": [] if language == "ta" else [*MOODS, "neutral"],
        "pause": True,
        "suggest": language != "ta",
    }


@dataclass
class Chunk:
    text: str
    mood: str | None = None
    pause: float = 0.0  # silence after this chunk, in seconds


def sentences(text: str) -> list[str]:
    """Split on sentence endings, without breaking decimals such as 3.5."""
    guarded = re.sub(r"(?<=\d)\.(?=\d)", "\u2024", text)
    return [s.replace("\u2024", ".") for s in _SENTENCE.findall(guarded) if s.strip()]


def _pack(text: str, limit: int) -> list[str]:
    """Group sentences up to `limit` characters; split a very long sentence at commas, then words."""
    pieces: list[str] = []
    for s in (s.strip() for s in sentences(text)):
        while len(s) > limit:
            cut = max(s.rfind(c, limit // 3, limit) for c in ",;:，、；")
            if cut < 0:
                cut = s.rfind(" ", limit // 3, limit)
            if cut < 0:
                cut = limit - 1
            pieces.append(s[: cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            pieces.append(s)
    out: list[str] = []
    for p in pieces:
        if out and len(out[-1]) + len(p) + 1 <= limit:
            out[-1] += " " + p
        else:
            out.append(p)
    return out


def parse(text: str, language: str, limit: int) -> list[Chunk]:
    """Turn tagged text into chunks that are short enough for the models."""
    chunks: list[Chunk] = []
    allowed = tags_for(language)

    def flush(buffer: str, mood: str | None) -> None:
        if re.search(r"\w", TAG.sub("", buffer)) or re.search(r"\[", buffer):
            for piece in _pack(buffer, limit):
                chunks.append(Chunk(piece, mood, 0.15))

    for para in re.split(r"\n+", text.strip()):
        mood, buffer, pos = None, "", 0
        for m in TAG.finditer(para):
            buffer += para[pos: m.start()]
            pos = m.end()
            name = re.sub(r"\s+", " ", m["name"].lower()) if m["name"] else None
            if name is None:  # pause
                flush(buffer, mood)
                buffer = ""
                sec = min(float(m["sec"] or 0.7), 10)
                if chunks:
                    chunks[-1].pause = sec
                else:
                    chunks.append(Chunk("", None, sec))
            elif name in SOUNDS:
                if name in allowed["sounds"]:
                    buffer += f"[{name}]"
            else:
                flush(buffer, mood)
                buffer = ""
                mood = name if name in MOODS and name in allowed["moods"] else None
        flush(buffer + para[pos:], mood)
        if chunks:
            chunks[-1].pause = max(chunks[-1].pause, 0.45)
    return chunks


def strip_tags(text: str) -> str:
    return re.sub(r"[ \t]{2,}", " ", TAG.sub("", text)).strip()


# --- suggestions -----------------------------------------------------------------------------

_lock = threading.Lock()
_models: dict = {}

_ENGLISH = {  # GoEmotions label -> (tag, is_mood)
    "amusement": ("chuckle", False), "anger": ("angry", True), "annoyance": ("groan", False),
    "disappointment": ("sigh", False), "disgust": ("groan", False), "excitement": ("happy", True),
    "joy": ("happy", True), "fear": ("fear", True), "nervousness": ("fear", True),
    "grief": ("crying", True), "sadness": ("sigh", False), "remorse": ("sigh", False),
    "relief": ("sigh", False), "surprise": ("gasp", False),
}
_OTHER = {"anger": ("angry", True), "fear": ("fear", True), "joy": ("happy", True), "sadness": ("crying", True)}


def unload() -> None:
    with _lock:
        _models.clear()


def _classifier(language: str):
    name = "SamLowe/roberta-base-go_emotions" if language == "en" else "MilaNLProc/xlm-emo-t"
    with _lock:
        if name not in _models:
            from transformers import pipeline

            from .engine import cached_first
            _models.clear()  # keep one at a time
            _models[name] = cached_first(
                lambda: pipeline("text-classification", model=name, top_k=None, device="cpu"))
        return _models[name]


def _threshold(language: str, amount: float) -> float:
    return (0.75 - 0.5 * amount) if language == "en" else (0.97 - 0.27 * amount)


def place(sents: list[str], scores: list[dict[str, float]], language: str, amount: float) -> str:
    """Write tags in front of the sentences whose emotion is clear. `amount` runs 0 (few) to 1 (many)."""
    table = _ENGLISH if language == "en" else _OTHER
    threshold = _threshold(language, amount)
    out, mood, last_sound = "", None, None
    for s, sc in zip(sents, scores):
        lead = s[: len(s) - len(s.lstrip())]
        body = s[len(lead):]
        if "\n" in lead:
            mood = None  # moods end with the paragraph
        if TAG.search(body):  # the writer already decided
            found = [m["name"].lower() for m in TAG.finditer(body) if m["name"]]
            mood = next((f for f in reversed(found) if f in MOODS), mood)
            out, last_sound = out + s, None
            continue
        label, value = max(((k, sc.get(k, 0)) for k in table), key=lambda kv: kv[1])
        tag, is_mood = table[label] if value >= threshold else (None, False)
        if label == "amusement" and value > 0.8:
            tag = tag and "laugh"
        if tag and is_mood:
            prefix, mood, last_sound = ("" if mood == tag else f"[{tag}] "), tag, None
        else:
            prefix, mood = ("[neutral] " if mood else ""), None
            if tag and tag != last_sound:
                prefix += f"[{tag}] "
            last_sound = tag
        out += lead + prefix + body
    return out


def moods_of(lines: list[str], language: str, amount: float) -> list[str | None]:
    """The mood of each line, or None where it is not clear."""
    if not lines:
        return []
    table = {k: tag for k, (tag, is_mood) in (_ENGLISH if language == "en" else _OTHER).items() if is_mood}
    if language == "en":
        table |= {"sadness": "crying"}
    threshold = _threshold(language, amount)
    out = []
    for row in _classifier(language)([line[:500] or "." for line in lines]):
        best = max((r for r in row if r["label"] in table), key=lambda r: r["score"])
        out.append(table[best["label"]] if best["score"] >= threshold else None)
    return out


def suggest(text: str, language: str, amount: float = 0.5) -> str:
    if not tags_for(language)["suggest"]:
        return text
    sents = sentences(text)
    if not sents:
        return text
    results = _classifier(language)([strip_tags(s)[:500] or "." for s in sents])
    return place(sents, [{r["label"]: r["score"] for r in row} for row in results], language, amount)
