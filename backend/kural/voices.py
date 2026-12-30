"""Checks a recording and turns it into a clean reference the voice models can copy."""
from pathlib import Path

import numpy as np

from . import media
from .config import SR

MIN_SPEECH = 10.0   # seconds; the models need more than 5, and 10+ is clearly better
MAX_REFERENCE = 60.0


def analyse(path: Path) -> dict:
    x = media.read_audio(path, filters="highpass=f=70")
    regions = media.speech_regions(x)
    speech = sum(b - a for a, b in regions)

    mask = np.zeros(len(x), dtype=bool)
    for a, b in regions:
        mask[int(a * SR): int(b * SR)] = True
    voice_rms, noise_rms = media.rms(x[mask]), media.rms(x[~mask])
    snr = 20 * np.log10(voice_rms / max(noise_rms, 1e-5)) if voice_rms else 0.0
    clipped = float(np.mean(np.abs(x) > 0.985)) if len(x) else 0.0
    loudness = 20 * np.log10(max(voice_rms, 1e-6))

    issues = []
    ok = speech >= MIN_SPEECH
    if not ok:
        issues.append(f"Only {speech:.0f} seconds of speech found. Kural needs at least {MIN_SPEECH:.0f}.")
    if (~mask).sum() > SR and snr < 18:
        issues.append("There is background noise. A quieter room gives a closer match.")
    if clipped > 0.0005:
        issues.append("The recording is too loud in places. Move back from the microphone a little.")
    if ok and loudness < -38:
        issues.append("The recording is very quiet. Move closer to the microphone.")
    if ok and speech < 25:
        issues.append("30 seconds or more of speech usually sounds closer to you.")

    return {
        "ok": ok,
        "duration": round(len(x) / SR, 1),
        "speech": round(speech, 1),
        "snr": round(float(min(snr, 60)), 1),
        "clipping": round(clipped, 5),
        "rating": "poor" if not ok else ("good" if not issues else "fair"),
        "issues": issues,
        "signature": signature(x[mask] if ok else x),
    }


def signature(x: np.ndarray) -> dict:
    """A small fingerprint of how the voice sounds; the UI draws the voice's kolam from it."""
    import librosa
    y = librosa.resample(x[: SR * 20], orig_sr=SR, target_sr=16000)
    if len(y) < 2048:
        return {"pitch": 150.0, "bands": [0.5] * 12}
    mel = librosa.feature.melspectrogram(y=y, sr=16000, n_mels=12, fmin=90, fmax=6000)
    bands = librosa.power_to_db(mel.mean(axis=1) + 1e-9)
    bands = (bands - bands.min()) / (np.ptp(bands) + 1e-6)
    f0 = librosa.yin(y, fmin=70, fmax=400, sr=16000)
    return {"pitch": round(float(np.median(f0)), 1), "bands": [round(float(b), 3) for b in bands]}


def build_reference(raw: Path, out: Path) -> float:
    ref = _reference(raw, SR, MAX_REFERENCE)
    media.write_wav(out, ref)
    return len(ref) / SR


def singing_reference(voice: dict) -> np.ndarray:
    """The start of the reference at the full quality of the original recording, for the singing model."""
    raw = Path(voice["raw_path"])
    return _reference(raw if raw.exists() else Path(voice["ref_path"]), 44100, 25)


def _reference(raw: Path, sr: int, longest: float) -> np.ndarray:
    """Join the spoken parts, best stretch first, because the models weigh the opening seconds most."""
    x = media.read_audio(raw, sr=sr, filters="highpass=f=70")
    regions = media.speech_regions(x, sr, min_silence_ms=500)

    def score(i: int) -> float:
        start, spoken, clip = regions[i][0], 0.0, 0.0
        for a, b in regions[i:]:
            if a - start > 12:
                break
            spoken += min(b, start + 12) - a
            clip += float(np.mean(np.abs(x[int(a * sr): int(b * sr)]) > 0.985))
        return spoken - 50 * clip

    best = max(range(len(regions)), key=score)
    gap = np.zeros(int(0.2 * sr), dtype=np.float32)
    parts, total = [], 0.0
    for a, b in regions[best:] + regions[:best]:
        parts += [media.fade(x[int(a * sr): int(b * sr)], sr=sr), gap]
        total += b - a + 0.2
        if total >= longest:
            break
    return media.level(np.concatenate(parts)[: int(longest * sr)], -22)
