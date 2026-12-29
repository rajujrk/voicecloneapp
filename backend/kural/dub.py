"""Replaces the voice in a recording.

performance  the original delivery is kept and only the voice changes (voice conversion)
script       each line of the transcript is spoken again by the cloned voice, so words can be edited
"""
from pathlib import Path

import numpy as np

from . import engine, media, synth
from .config import SR

MAX_PIECE = 18.0     # seconds converted in one go
MAX_SQUEEZE = 1.35   # fastest a re-spoken line may be played to fit its slot


def separate(media_path: Path, folder: Path) -> tuple[Path, Path]:
    """Split into voice and everything else. Cached, so retakes are quick."""
    vocals, backing = folder / "vocals.wav", folder / "backing.wav"
    if not (vocals.exists() and backing.exists()):
        import torch
        x = media.read_audio(media_path, sr=44100, channels=2)

        def run():
            _, stems = engine.get("demucs").separate_tensor(torch.from_numpy(x), 44100)
            return {k: v.cpu().numpy() for k, v in stems.items()}

        stems = engine.on_device(run)
        media.write_wav(backing, sum(v for k, v in stems.items() if k != "vocals"), 44100)
        media.write_wav(vocals, stems["vocals"], 44100)
    return vocals, backing


def pieces(regions: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Join neighbouring speech regions into pieces of at most MAX_PIECE seconds, splitting long ones."""
    out: list[tuple[float, float]] = []
    for a, b in regions:
        if out and a - out[-1][1] < 0.6 and b - out[-1][0] <= MAX_PIECE:
            out[-1] = (out[-1][0], b)
            continue
        while b - a > MAX_PIECE:
            out.append((a, a + MAX_PIECE))
            a += MAX_PIECE
        if b - a > 0.1:
            out.append((a, b))
    return out


def _add(track: np.ndarray, x: np.ndarray, at: float) -> None:
    i = int(at * SR)
    n = min(len(x), len(track) - i)
    if n > 0:
        track[i: i + n] += x[:n]


def performance(speech: np.ndarray, voice: dict, seed: int, progress) -> np.ndarray:
    regions = pieces(media.speech_regions(speech))
    if not regions:
        raise media.MediaError("No speech was found in this file.")
    track = np.zeros_like(speech)
    for i, (a, b) in enumerate(regions):
        progress(i, len(regions))
        original = speech[int(a * SR): int(b * SR)]
        new = engine.convert(original, voice, seed + i)
        loud = media.rms(new)
        if loud:
            new = new * min(media.rms(original) / loud, 6)  # follow the original loudness
        _add(track, media.fade(new[: len(original)]), a)
    progress(len(regions), len(regions))
    return track


def script(segments: list[dict], length: int, voice: dict, language: str, quality, seed: int,
           folder: Path, redo: set[int] | None, previous: Path | None, progress) -> np.ndarray:
    """Speak every line in its time slot. `redo` limits the work to some lines and reuses the rest."""
    track = np.zeros(length, dtype=np.float32)
    total = length / SR
    lines = [(i, s) for i, s in enumerate(segments) if s["text"].strip()]
    if not lines:
        raise media.MediaError("The script is empty. Write at least one line.")
    free_from = 0.0
    for n, (i, seg) in enumerate(lines):
        progress(n, len(lines))
        cached = previous / f"line-{i}.wav" if previous else None
        if redo is not None and i not in redo and cached and cached.exists():
            x = media.read_audio(cached)
        else:
            x = synth.speak_text(seg["text"], voice, language, quality, seed + i * 101)
        media.write_wav(folder / f"line-{i}.wav", x)
        start = max(seg["start"], free_from)
        following = lines[n + 1][1]["start"] if n + 1 < len(lines) else total
        slot = max(following - start - 0.05, 0.3)
        if len(x) / SR > slot:
            x = media.tempo(x, min(len(x) / SR / slot, MAX_SQUEEZE))
        _add(track, media.fade(x), start)
        free_from = start + len(x) / SR + 0.05
    progress(len(lines), len(lines))
    return track


def mix(track: np.ndarray, backing: Path | None, folder: Path) -> tuple[Path, Path]:
    """Write the finished soundtrack as wav (for the video) and mp3 (for export)."""
    import librosa
    if backing:
        bed = media.read_audio(backing, sr=44100, channels=2)
        voice = librosa.resample(track, orig_sr=SR, target_sr=44100)
        n = min(len(voice), bed.shape[1])
        bed[:, :n] += voice[:n]
        out, sr = bed, 44100
    else:
        out, sr = track, SR
    peak = float(np.abs(out).max())
    if peak > 0.97:
        out = out * (0.97 / peak)
    wav, mp3 = folder / "dub.wav", folder / "dub.mp3"
    media.write_wav(wav, out, sr)
    media.write_mp3(mp3, out, sr)
    return wav, mp3
