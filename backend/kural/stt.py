"""Speech to text and subtitle export."""
from types import SimpleNamespace

from . import db, engine, hardware, media
from .tags import strip_tags

# A punctuated phrase in each language. Whisper copies its style, so transcripts come back with
# capitals and punctuation even when there is music underneath.
_STYLE = {
    "en": "Hello, welcome. How are you today? I'm fine, thank you.",
    "fr": "Bonjour, bienvenue. Comment allez-vous ? Très bien, merci.",
    "de": "Hallo, willkommen. Wie geht es Ihnen? Danke, mir geht es gut.",
    "it": "Ciao, benvenuti. Come state oggi? Molto bene, grazie.",
    "ko": "안녕하세요, 환영합니다. 오늘 어떠세요? 네, 좋습니다.",
    "ta": "வணக்கம், வாருங்கள். எப்படி இருக்கிறீர்கள்? நான் நலம், நன்றி.",
    "zh": "你好，欢迎。今天怎么样？我很好，谢谢。",
}


def transcribe(audio_path, language: str, progress=lambda p: None, mark=lambda: None, expressions: bool = False) -> tuple[list[dict], str]:
    model_name = db.settings()["stt_model"]
    if model_name == "auto":
        model_name = hardware.transcription_model(hardware.budget(), language)
    x = media.read_audio(audio_path, sr=16000)
    total = len(x) / 16000

    segments, _ = engine.get(f"whisper:{model_name}").transcribe(
        x, language=language, vad_filter=True, beam_size=5,
        hotwords=_STYLE[language], condition_on_previous_text=False,
        word_timestamps=True)
    out = []
    for s in segments:
        out += split_lines(s.words) if s.words else [{"start": s.start, "end": s.end, "text": s.text.strip(), "words": []}]
        progress(min(s.end / total, 1.0))
    if language == "zh":
        import zhconv
        for line in out:
            line["text"] = zhconv.convert(line["text"], "zh-cn")  # Whisper mixes in traditional characters
    out = [{"start": round(max(s["start"], 0), 2), "end": round(min(s["end"], total), 2), "text": s["text"],
            "words": s["words"]} for s in out if s["text"]]
    if expressions and out:
        from .expressions import annotate
        mark()
        out = annotate(out, x, language, lambda: media.read_audio(audio_path, sr=32000))
    for line in out:
        del line["words"]
    return out, model_name


def split_lines(words, longest: float = 9.0) -> list[dict]:
    """Break Whisper's segments into subtitle-sized lines: at sentence ends, pauses, or when too long."""
    lines, current = [], []
    for i, w in enumerate(words):
        current.append(w)
        following = words[i + 1] if i + 1 < len(words) else None
        if (len(current) == 1 and following and following.start - w.end > 0.6
                and w.word.rstrip()[-1:] not in ".?!。？！,;，、"):
            # Whisper sometimes hears the first word of a sentence before the silence that comes ahead of it
            current = [SimpleNamespace(word=w.word, start=following.start - 0.25, end=following.start)]
            continue
        spoken = w.end - current[0].start
        if (following is None
                or (w.word.rstrip()[-1:] in ".?!。？！" and spoken > 1.0)
                or following.start - w.end > 0.6
                or (w.word.rstrip()[-1:] in ",;，、" and spoken > longest / 2)
                or spoken > longest):
            lines.append({"start": current[0].start, "end": w.end, "text": "".join(x.word for x in current).strip(),
                          "words": [(x.start, x.end, x.word) for x in current]})
            current = []
    return lines


def _stamp(t: float, sep: str) -> str:
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{sep}{ms % 1000:03}"


def export(segments: list[dict], fmt: str, with_tags: bool = False) -> str:
    """Subtitles never carry expression tags; plain text does if asked."""
    if fmt != "txt" or not with_tags:
        segments = [s | {"text": strip_tags(s["text"])} for s in segments]
    if fmt == "srt":
        return "\n".join(f"{i}\n{_stamp(s['start'], ',')} --> {_stamp(s['end'], ',')}\n{s['text']}\n"
                         for i, s in enumerate(segments, 1))
    if fmt == "vtt":
        return "WEBVTT\n\n" + "\n".join(f"{_stamp(s['start'], '.')} --> {_stamp(s['end'], '.')}\n{s['text']}\n"
                                        for s in segments)
    return "\n".join(s["text"] for s in segments) + "\n"
