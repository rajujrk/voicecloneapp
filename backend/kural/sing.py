"""Gives a sung vocal a cloned voice.

A model made for singing (singer.py) sings the words and notes of the original vocal in the cloned voice. The melody
is first moved by whole octaves into the range of that voice: a voice far above its own range stops sounding like itself.
"""
from pathlib import Path

import numpy as np

from . import engine, media, voices

STEREO = 44100
MAX_PART = 14.0   # seconds sung in one go; with the voice sample it must stay under the 30 the model was trained on
OVERLAP = 0.03    # seconds over which neighbouring parts are blended
CONTEXT = 0.3     # seconds the singer hears before and after a part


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


def parts(x: np.ndarray) -> list[tuple[float, float]]:
    """Where there is singing, in pieces of at most MAX_PART seconds, cut at the quietest moment.

    Goes by loudness, because speech detection misses held notes.
    """
    import librosa
    if len(x) == 0 or np.abs(x).max() < 0.01:
        return []
    end, found = len(x) / STEREO, []
    for a, b in librosa.effects.split(x, top_db=38, frame_length=4096, hop_length=1024) / STEREO:
        if b - a < 0.15:
            continue
        a, b = max(a - 0.05, 0), min(b + 0.05, end)
        near = found and a - found[-1][1]
        if found and (near < 0.6 or (near < 2 and b - found[-1][0] <= MAX_PART)):  # longer parts keep the words clearer
            found[-1][1] = b
        else:
            found.append([a, b])
    loud = librosa.feature.rms(y=x, frame_length=4096, hop_length=441)[0]  # 100 values a second
    out = []
    for a, b in found:
        while b - a > MAX_PART:
            i, j = int((a + MAX_PART * 0.5) * 100), int((a + MAX_PART) * 100)
            cut = (i + int(np.argmin(loud[i:j]))) / 100
            out.append((a, cut))
            a = cut
        out.append((a, b))
    return out


def octave(sung: np.ndarray, spoken: float) -> int:
    """Octaves to move the melody so it lies in the range of the cloned voice. Whole octaves stay in tune with the music."""
    sung = sung[sung > 0]
    if not len(sung) or spoken <= 0:
        return 0
    # People sing a little above the pitch they speak at; take the octave that comes nearest to that
    return int(np.clip(np.round(np.log2(1.15 * spoken / float(np.median(sung)))), -2, 2))


def dynamics(new: np.ndarray, original: np.ndarray) -> np.ndarray:
    """Give `new` the loud and soft moments of `original`."""
    import librosa
    a, b = (np.convolve(librosa.feature.rms(y=y, frame_length=4096, hop_length=1024)[0], np.ones(9) / 9, "same") for y in (original, new))
    gain = np.minimum(a / np.maximum(b, 1e-4), 4)
    return (new * np.interp(np.arange(len(new)), np.arange(len(gain)) * 1024, gain)).astype(np.float32)


def vocal(x: np.ndarray, voice: dict, seed: int, shift: int | None, progress) -> tuple[np.ndarray, int]:
    """The whole vocal in the cloned voice, 44.1 kHz mono. Returns it with the octave shift that was used."""
    where = parts(x)
    if not where:
        raise media.MediaError("No singing was found in this song.")
    cut = []
    for a, b in where:  # with a little of what comes before and after
        i, j = int(max(a - CONTEXT, 0) * STEREO), int(min(b + CONTEXT, len(x) / STEREO) * STEREO)
        cut.append((i, x[i:j]))
    pitches = [engine.singer().notes(y) for _, y in cut]
    ref = voices.singing_reference(voice)
    if shift is None:
        shift = octave(np.concatenate(pitches), engine.singer_voice(voice, ref)["pitch"])
    track = np.zeros_like(x)
    for n, ((a, b), (i, y), pitch) in enumerate(zip(where, cut, pitches)):
        progress(n, len(where))
        new = dynamics(engine.sing(y, pitch * 2.0 ** shift, voice, ref, seed + n), y)
        start, stop = max(int((a - OVERLAP / 2) * STEREO), i), min(int((b + OVERLAP / 2) * STEREO), i + len(y))
        track[start:stop] += media.fade(new[start - i: stop - i], OVERLAP * 1000, STEREO)
    progress(len(where), len(where))
    return track, shift
