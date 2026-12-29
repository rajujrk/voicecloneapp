"""Gives a sung vocal a cloned voice.

The voice model was made for speech: it keeps the words and the timing, but drifts off the notes. So the notes
are measured in the original vocal and put back into the converted one (WORLD analysis and synthesis).
"""
from pathlib import Path

import numpy as np

from . import dub, engine, media
from .config import SR

FRAME = 5.0  # milliseconds between pitch measurements


STEREO = 44100


def split(source: Path, folder: Path) -> tuple[Path, Path]:
    """Write vocals.wav and music.wav. Played together they are exactly the original song."""
    import soundfile as sf
    import torch
    x = media.read_audio(source, sr=STEREO, channels=2)

    def run():
        _, stems = engine.get("demucs").separate_tensor(torch.from_numpy(x), STEREO)
        return stems["vocals"].cpu().numpy()

    vocals = engine.on_device(run)
    paths = folder / "vocals.wav", folder / "music.wav"
    for path, stem in zip(paths, (vocals, x - vocals)):
        sf.write(str(path), stem.T.astype(np.float32), STEREO, subtype="FLOAT")  # keeps peaks above full scale
    return paths


def mix(vocals: Path | None, music: Path | None, vocal_level: float, music_level: float) -> np.ndarray:
    """Put the parts together as 44.1 kHz stereo. Levels are plain factors; 1 leaves a part as it is."""
    parts = [level * media.read_audio(p, sr=STEREO, channels=2) for p, level in ((vocals, vocal_level), (music, music_level)) if p]
    out = np.zeros((2, max(p.shape[1] for p in parts)), dtype=np.float32)
    for p in parts:
        out[:, : p.shape[1]] += p
    peak = float(np.abs(out).max())
    return out * (0.98 / peak) if peak > 0.98 else out


def regions(x: np.ndarray) -> list[tuple[float, float]]:
    """Where there is singing. Goes by loudness, because speech detection misses held notes."""
    import librosa
    if np.abs(x).max() < 0.01:
        return []
    found = librosa.effects.split(x, top_db=38, frame_length=2048, hop_length=512)
    return [(max(a / SR - 0.05, 0), min(b / SR + 0.05, len(x) / SR)) for a, b in found if b - a > 0.15 * SR]


def notes(x: np.ndarray) -> np.ndarray:
    """Pitch in Hz every FRAME ms; 0 where nothing is sung."""
    import pyworld as pw
    y = x.astype(np.float64)
    f0, t = pw.harvest(y, SR, f0_floor=65, f0_ceil=1100, frame_period=FRAME)
    return pw.stonemask(y, f0, t, SR)


def octave(singer: np.ndarray, voice_pitch: float) -> int:
    """Octaves to move the melody so it suits the cloned voice. Whole octaves stay in tune with the music."""
    sung = singer[singer > 0]
    if not len(sung) or voice_pitch <= 0:
        return 0
    # Comfortable singing lies between a little under and about an octave over the speaking pitch.
    # Move only as far as needed to get there
    ratio, shift = float(np.median(sung)) / voice_pitch, 0
    while ratio > 2.3 and shift > -2:
        ratio, shift = ratio / 2, shift - 1
    while ratio < 0.8 and shift < 2:
        ratio, shift = ratio * 2, shift + 1
    return shift


def retune(converted: np.ndarray, melody: np.ndarray) -> np.ndarray:
    """Sing `converted` on the notes of `melody`, keeping its voice colour."""
    import pyworld as pw
    y = converted.astype(np.float64)
    own, t = pw.harvest(y, SR, f0_floor=65, f0_ceil=1100, frame_period=FRAME)
    own = pw.stonemask(y, own, t, SR)
    colour = pw.cheaptrick(y, own, t, SR)
    breath = pw.d4c(y, own, t, SR)
    n = min(len(own), len(melody))
    target = np.zeros_like(own)
    target[:n] = melody[:n]
    voiced = target > 0
    # Where the singer holds a note but the converted voice lost it, borrow breathiness from the nearest sung frame
    good = np.flatnonzero(own > 0)
    if len(good) and voiced.any():
        lost = np.flatnonzero(voiced & (own <= 0))
        breath[lost] = breath[good[np.abs(good[:, None] - lost[None]).argmin(0)]] if len(lost) else breath[lost]
    out = pw.synthesize(target, colour, breath, SR, frame_period=FRAME).astype(np.float32)
    return np.pad(out, (0, max(0, len(converted) - len(out))))[: len(converted)]


def vocal(x: np.ndarray, voice: dict, seed: int, shift: int | None, progress) -> tuple[np.ndarray, int]:
    """The whole vocal in the cloned voice. Returns it with the octave shift that was used."""
    parts = dub.pieces(regions(x))
    if not parts:
        raise media.MediaError("No singing was found in this song.")
    melody = notes(x)
    if shift is None:
        shift = octave(melody, voice["signature"]["pitch"])
    track = np.zeros_like(x)
    for i, (a, b) in enumerate(parts):
        progress(i, len(parts))
        original = x[int(a * SR): int(b * SR)]
        new = engine.convert(original, voice, seed + i)[: len(original)]
        k = int(a * 1000 / FRAME)
        new = retune(new, melody[k: k + int(len(new) / SR * 1000 / FRAME) + 1] * 2.0 ** shift)
        loud = media.rms(new)
        if loud:
            new = new * min(media.rms(original) / loud, 6)
        dub._add(track, media.fade(new), a)
    progress(len(parts), len(parts))
    return track, shift
