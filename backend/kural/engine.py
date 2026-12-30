"""Loads the speech models on demand and keeps as many in memory as this computer has room for."""
import ctypes
import gc
import logging
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np

from . import db, hardware, tags, tamil
from .config import SR
from .tags import MOODS, Chunk

log = logging.getLogger(__name__)

SPEECH_LIMIT = {"turbo": 260, "nano": 260, "mtl": 220, "tamil": 200}
_models: OrderedDict = OrderedDict()
_voices: dict = {}  # (model, voice id) -> prepared voice, so a voice is only analysed once per model
_forced_cpu = False


def device() -> str:
    import torch
    if _forced_cpu:
        return "cpu"
    choice = db.settings()["device"]
    # Left on automatic, a card too small for the voice models is not used
    if torch.cuda.is_available() and (choice == "cuda" or (choice == "auto" and hardware.card_gb() >= 5.5)):
        return "cuda"
    if choice in ("auto", "mps") and torch.backends.mps.is_available():
        return "mps"
    return "cpu"


def unload() -> None:
    global _forced_cpu
    _models.clear()
    _voices.clear()
    _forced_cpu = False
    _free()


def _free() -> None:
    gc.collect()
    if sys.platform == "linux":  # glibc keeps freed memory unless told to give it back
        try:
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except (OSError, AttributeError):
            pass
    import torch
    if torch.cuda.is_available():
        torch.cuda.empty_cache()
    elif torch.backends.mps.is_available():
        torch.mps.empty_cache()


def forget_voice(voice_id: str) -> None:
    for key in [k for k in _voices if k[1] == str(voice_id)]:
        del _voices[key]


def cached_first(load):
    """Use the copy on disk without contacting the internet; go online only if something is missing."""
    import huggingface_hub.constants as hub
    before, hub.HF_HUB_OFFLINE = hub.HF_HUB_OFFLINE, True
    try:
        return load()
    except Exception as e:
        if before:
            raise
        log.info("not in the local cache yet, downloading (%s)", type(e).__name__)
    finally:
        hub.HF_HUB_OFFLINE = before
    return load()


def _load(name: str):
    dev = device()
    log.info("loading %s on %s", name, dev)
    if name in ("turbo", "nano"):
        from chatterbox.tts_turbo import ChatterboxTurboTTS
        return ChatterboxTurboTTS.from_pretrained(dev, nano=name == "nano")
    if name == "mtl":
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS
        return ChatterboxMultilingualTTS.from_pretrained(dev, t3_model="v3")
    if name == "vc":
        from chatterbox.vc import ChatterboxVC
        return ChatterboxVC.from_pretrained(dev)
    if name == "tamil":
        from transformers import AutoTokenizer, VitsModel
        repo = "facebook/mms-tts-tam"
        return VitsModel.from_pretrained(repo).eval(), AutoTokenizer.from_pretrained(repo)
    if name == "demucs":
        from demucs.api import Separator
        return Separator("htdemucs", device=dev)
    if name.startswith("whisper:"):
        from faster_whisper import WhisperModel
        gpu = dev == "cuda"
        return WhisperModel(name.split(":")[1], device="cuda" if gpu else "cpu",
                            compute_type="float16" if gpu else "int8")
    if name == "singer":
        from .singer import Singer
        return Singer(dev)
    if name == "sounds":
        from . import sounds
        return sounds.load()  # small and quick, so it stays on the processor
    if name == "encoder":
        from chatterbox.models.voice_encoder import VoiceEncoder
        from huggingface_hub import hf_hub_download
        from safetensors.torch import load_file
        ve = VoiceEncoder()
        ve.load_state_dict(load_file(hf_hub_download("ResembleAI/chatterbox", "ve.safetensors")))
        return ve.eval()
    raise KeyError(name)


def get(name: str):
    if name in _models:
        _models.move_to_end(name)
        return _models[name]
    room, free = hardware.budget(), hardware.free_gb()
    if device() == "cuda":
        room = min(room, hardware.card_gb() * 0.9)
    old = hardware.to_unload(list(_models), name, room, free)
    for m in old:
        del _models[m]
        for key in [k for k in _voices if k[0] == m]:
            del _voices[key]
    if old or hardware.NEEDS[name][0] > free:
        tags.unload()
        _free()
    log.info("%s needs %.1f GB of the %.1f GB set aside; unloaded %s", name, hardware.NEEDS[name][0], room, old or "nothing")
    _models[name] = cached_first(lambda: _load(name))
    return _models[name]


def on_device(fn):
    """Run fn; if the Apple or NVIDIA GPU cannot do it, switch to the CPU and run it once more."""
    global _forced_cpu
    try:
        return fn()
    except (RuntimeError, NotImplementedError, TypeError) as e:
        if device() == "cpu":
            raise
        log.warning("GPU failed (%s); continuing on the CPU", e)
        unload()
        _forced_cpu = True
        return fn()


def _seed(seed: int) -> None:
    import torch
    torch.manual_seed(seed)
    np.random.seed(seed % 2**32)


def engine_for(language: str, quality: str | None = None) -> str:
    if language == "en":
        if quality in (None, "auto"):
            quality = db.settings()["english_quality"]
        if quality == "auto":
            return hardware.english_model(hardware.budget())
        return "nano" if quality == "fast" else "turbo"
    return "tamil" if language == "ta" else "mtl"


def convert(x: np.ndarray, voice: dict, seed: int = 0) -> np.ndarray:
    """Speech in, the same speech in the cloned voice out. Timing is kept. x is 24 kHz mono."""
    import librosa
    import torch

    def run():
        vc = get("vc")
        key = ("vc", str(voice["id"]))
        if key not in _voices:
            vc.set_target_voice(voice["ref_path"])
            _voices[key] = vc.ref_dict
        _seed(seed)
        with torch.inference_mode():
            y = librosa.resample(x, orig_sr=SR, target_sr=16000).astype(np.float32)
            tokens, _ = vc.s3gen.tokenizer(torch.from_numpy(y).to(vc.device)[None])
            wav, _ = vc.s3gen.inference(speech_tokens=tokens, ref_dict=_voices[key])
        out = vc.watermarker.apply_watermark(wav.squeeze(0).cpu().numpy(), sample_rate=vc.sr)
        return np.asarray(out, dtype=np.float32)

    return on_device(run)


def singer():
    return get("singer")


def singer_voice(voice: dict, ref: np.ndarray) -> dict:
    model, key = get("singer"), ("singer", str(voice["id"]))
    if key not in _voices:
        _voices[key] = model.learn(ref)
    return _voices[key]


def sing(x: np.ndarray, pitch: np.ndarray, voice: dict, ref: np.ndarray, seed: int) -> np.ndarray:
    """A part of a song (44.1 kHz mono), sung by the cloned voice on the notes in `pitch`."""
    def run():
        y = get("singer").sing(x, pitch, singer_voice(voice, ref), seed)
        _free()  # a song has many parts, and leftovers add up
        return y

    return on_device(run)


def _tamil(text: str, voice: dict, seed: int) -> np.ndarray:
    import librosa
    import torch
    model, tok = get("tamil")
    inputs = tok(tamil.spell_numbers(text), return_tensors="pt")
    if inputs.input_ids.shape[-1] < 4:
        return np.zeros(0, dtype=np.float32)
    _seed(seed)
    with torch.inference_mode():
        base = model(**inputs).waveform[0].numpy()
    base = librosa.resample(base, orig_sr=model.config.sampling_rate, target_sr=SR)
    return convert(base, voice, seed)


def speak(chunk: Chunk, voice: dict, language: str, name: str, seed: int) -> np.ndarray:
    """One short piece of text, spoken in the cloned voice. Returns 24 kHz mono."""
    if name == "tamil":
        return _tamil(chunk.text, voice, seed)

    def run():
        model = get(name)
        key = (name, str(voice["id"]))
        if key not in _voices:
            model.prepare_conditionals(voice["ref_path"])
            _voices[key] = model.conds
        model.conds = _voices[key]
        _seed(seed)
        if name in ("turbo", "nano"):
            text = f"[{chunk.mood}] {chunk.text}" if chunk.mood else chunk.text
            wav = model.generate(text)
        else:
            ex, cfg, temp = MOODS.get(chunk.mood, (0.5, 0.5, 0.8))
            if voice["language"] != language:
                cfg = 0.0  # stops the accent of the recording leaking into the new language
            wav = model.generate(chunk.text, language_id=language, exaggeration=ex, cfg_weight=cfg, temperature=temp)
        return wav[0].numpy().astype(np.float32)

    return on_device(run)


def similarity(a: Path, b: Path) -> float:
    """How alike two recordings sound, 0 to 1 (cosine similarity of speaker embeddings)."""
    import librosa
    ve = get("encoder")
    ea, eb = (ve.embeds_from_wavs([librosa.load(str(p), sr=16000)[0]], sample_rate=16000).mean(0) for p in (a, b))
    return float(ea @ eb / (np.linalg.norm(ea) * np.linalg.norm(eb)))
