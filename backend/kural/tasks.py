"""The long-running work behind each screen."""
import random
import shutil
import uuid
from pathlib import Path

from . import db, dub, engine, media, sing, stt, synth
from .config import DIRS, SR
from .jobs import Job, handler

_SAMPLE = {
    "en": "Hello! This is my cloned voice, and it is ready to read anything you write.",
    "fr": "Bonjour ! Voici ma voix clonée, prête à lire tout ce que vous écrivez.",
    "de": "Hallo! Das ist meine geklonte Stimme. Sie liest alles vor, was du schreibst.",
    "it": "Ciao! Questa è la mia voce clonata, pronta a leggere tutto quello che scrivi.",
    "ko": "안녕하세요! 이것은 복제된 제 목소리입니다. 무엇이든 읽을 준비가 되었습니다.",
    "ta": "வணக்கம்! இது என் குரலின் நகல். நீங்கள் எழுதும் எதையும் இது வாசிக்கும்.",
    "zh": "你好！这是我的克隆声音，已经准备好朗读你写的任何内容。",
}


def _voice(voice_id: str) -> dict:
    v = db.one("SELECT * FROM voices WHERE id = %s", voice_id)
    if not v:
        raise media.MediaError("That voice has been deleted. Choose another one.")
    return v


def _new_seed() -> int:
    return random.randint(1, 2**31 - 20_000)


@handler("voice")
def voice_sample(job: Job) -> dict:
    """Try the new voice out: speak a greeting and measure how close it sounds."""
    voice = _voice(job.params["voice_id"])
    lang = voice["language"]
    job.progress(0.1, "Loading the voice model")
    x = synth.speak_text(_SAMPLE[lang], voice, lang, None, 7,
                         progress=lambda i, n: job.progress(0.2 + 0.6 * i / n, "Speaking a sample"))
    path = Path(voice["ref_path"]).with_name("sample.mp3")
    media.write_mp3(path, x)
    job.progress(0.9, "Comparing it with your recording")
    match = round(engine.similarity(Path(voice["ref_path"]), path), 3)
    db.query("UPDATE voices SET sample_path = %s, quality = quality || %s WHERE id = %s",
             str(path), {"match": match}, voice["id"])
    return {"voice_id": str(voice["id"])}


@handler("speech")
def speech(job: Job) -> dict:
    p = job.params
    voice = _voice(p["voice_id"])
    seed = p.get("seed") or _new_seed()
    job.progress(0.02, "Loading the voice model")
    x = synth.speak_text(p["text"], voice, p["language"], p.get("quality"), seed, p.get("speed", 1.0),
                         progress=lambda i, n: job.progress(0.05 + 0.9 * i / n, f"Speaking part {min(i + 1, n)} of {n}"))
    gen_id = str(uuid.uuid4())
    path = DIRS["speech"] / f"{gen_id}.mp3"
    media.write_mp3(path, x)
    db.insert("generations", id=gen_id, voice_id=voice["id"], voice_name=voice["name"], text=p["text"],
              language=p["language"], audio_path=str(path), duration=len(x) / SR,
              settings={"seed": seed, "speed": p.get("speed", 1.0), "quality": p.get("quality"),
                        "agent": p.get("agent")})
    return {"generation_id": gen_id}


@handler("transcript")
def transcript(job: Job) -> dict:
    p = job.params
    job.progress(0.02, "Loading the transcription model")
    marked = bool(p.get("expressions"))
    share = 0.8 if marked else 0.94
    segments, model = stt.transcribe(p["path"], p["language"], expressions=marked,
                                     progress=lambda f: job.progress(0.05 + share * f, "Listening"),
                                     mark=lambda: job.progress(0.87, "Marking expressions"))
    if not segments:
        raise media.MediaError("No speech was found in this file. Check that the language is right.")
    row = db.insert("transcripts", filename=p["filename"], media_path=p["path"], kind=p["kind"],
                    language=p["language"], model=model, duration=p["duration"], segments=segments,
                    expressions=marked)
    return {"transcript_id": str(row["id"])}


@handler("dub_script")
def dub_script(job: Job) -> dict:
    """Write down what is said, so the lines can be edited before dubbing."""
    d = db.one("SELECT * FROM dubs WHERE id = %s", job.params["dub_id"])
    job.progress(0.02, "Loading the transcription model")
    segments, _ = stt.transcribe(d["media_path"], job.params["language"],
                                 progress=lambda f: job.progress(0.05 + 0.94 * f, "Listening"))
    if not segments:
        raise media.MediaError("No speech was found in this file. Check that the language is right.")
    db.query("UPDATE dubs SET segments = %s, language = %s WHERE id = %s", segments, job.params["language"], d["id"])
    return {"dub_id": str(d["id"])}


@handler("dub")
def dub_take(job: Job) -> dict:
    p = job.params
    d = db.one("SELECT * FROM dubs WHERE id = %s", p["dub_id"])
    if not d:
        raise media.MediaError("That dubbing project has been deleted.")
    voice = _voice(p["voice_id"])
    source = Path(d["media_path"])
    seed = _new_seed()
    take_id = str(uuid.uuid4())
    folder = source.parent / take_id
    folder.mkdir()
    try:
        backing = None
        speech_path = source
        if p["keep_background"]:
            job.progress(0.03, "Separating the voice from music and background")
            speech_path, backing = dub.separate(source, source.parent)
        job.progress(0.25, "Loading the voice model")

        def report(i, n):
            job.progress(0.28 + 0.62 * i / n, f"Dubbing part {min(i + 1, n)} of {n}")

        original = media.read_audio(speech_path)
        if p["mode"] == "performance":
            track = dub.performance(original, voice, seed, report)
        else:
            previous = None
            if p.get("base_take_id"):
                base = db.one("SELECT audio_path FROM dub_takes WHERE id = %s", p["base_take_id"])
                previous = Path(base["audio_path"]).parent if base else None
            redo = set(p["redo"]) if p.get("redo") is not None and previous else None
            track = dub.script(p["segments"], len(original), voice, p["language"], p.get("quality"),
                               seed, folder, redo, previous, report)
        job.progress(0.92, "Mixing")
        wav, mp3 = dub.mix(track, backing, folder)
        output = mp3
        if d["kind"] == "video":
            job.progress(0.95, "Adding the new voice to the video")
            output = folder / "dub.mp4"
            media.mux(source, wav, media.probe(source)["vcodec"], output)
        wav.unlink()
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    db.query(
        "INSERT INTO dub_takes (id, dub_id, number, voice_id, voice_name, settings, segments, audio_path, output_path) "
        "SELECT %s, %s, coalesce(max(number), 0) + 1, %s, %s, %s, %s, %s, %s FROM dub_takes WHERE dub_id = %s",
        take_id, d["id"], voice["id"], voice["name"],
        {"mode": p["mode"], "keep_background": p["keep_background"], "language": p.get("language"),
         "quality": p.get("quality"), "seed": seed, "agent": p.get("agent")},
        p.get("segments"), str(mp3), str(output), d["id"])
    return {"dub_id": str(d["id"]), "take_id": take_id}


def _song(song_id: str) -> dict:
    s = db.one("SELECT * FROM songs WHERE id = %s", song_id)
    if not s:
        raise media.MediaError("That song has been deleted.")
    return s


@handler("split")
def split_song(job: Job) -> dict:
    """Separate a song into vocal and music."""
    s = _song(job.params["song_id"])
    source = Path(s["media_path"])
    job.progress(0.05, "Separating the vocal from the music")
    vocals, music = sing.split(source, source.parent)
    db.query("UPDATE songs SET vocals_path = %s, music_path = %s WHERE id = %s", str(vocals), str(music), s["id"])
    return {"song_id": str(s["id"])}


@handler("sing")
def sing_take(job: Job) -> dict:
    """Sing the vocal of a song in a cloned voice."""
    p = job.params
    s, voice = _song(p["song_id"]), _voice(p["voice_id"])
    if not s["vocals_path"]:
        raise media.MediaError("Wait until the song has been split.")
    seed, take_id = _new_seed(), str(uuid.uuid4())
    job.progress(0.03, "Listening to the melody")
    x = media.read_audio(Path(s["vocals_path"]), sr=sing.STEREO)
    y, shift = sing.vocal(x, voice, seed, p.get("shift"),
                          lambda i, n: job.progress(0.1 + 0.85 * i / n, f"Singing part {min(i + 1, n)} of {n}"))
    path = Path(s["media_path"]).parent / f"take-{take_id}.wav"
    media.write_wav(path, y, sing.STEREO)
    db.query("INSERT INTO song_takes (id, song_id, number, voice_id, voice_name, settings, vocals_path) "
             "SELECT %s, %s, coalesce(max(number), 0) + 1, %s, %s, %s, %s FROM song_takes WHERE song_id = %s",
             take_id, s["id"], voice["id"], voice["name"], {"seed": seed, "shift": shift}, str(path), s["id"])
    return {"song_id": str(s["id"]), "take_id": take_id}


@handler("unload")
def unload(job: Job) -> dict:
    """Drop loaded models, for example after the processor setting changed."""
    engine.unload()
    return {}
