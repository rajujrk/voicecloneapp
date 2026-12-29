"""Everything that touches ffmpeg or raw audio arrays."""
import shutil
import subprocess
from pathlib import Path

import av
import numpy as np
import soundfile as sf

from .config import SR


class MediaError(ValueError):
    """The file cannot be used; the message is safe to show to the user."""


def ffmpeg_exe() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def ffmpeg(*args, stdin: bytes | None = None) -> bytes:
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin", "-y", *map(str, args)]
    if stdin is not None:
        cmd.remove("-nostdin")
    p = subprocess.run(cmd, input=stdin, capture_output=True)
    if p.returncode:
        tail = p.stderr.decode(errors="replace").strip().splitlines()[-1:]
        raise MediaError(f"ffmpeg could not process this file. {' '.join(tail)}")
    return p.stdout


def probe(path: Path) -> dict:
    """Return kind ('audio' or 'video'), duration in seconds and the video codec."""
    try:
        with av.open(str(path)) as c:
            if not c.streams.audio:
                raise MediaError("This file has no audio track.")
            # Album art shows up as a one-frame video stream, so it is not a video
            video = [s for s in c.streams.video
                     if s.codec_context and s.codec_context.name not in ("mjpeg", "png", "bmp", "gif", "webp")]
            duration = c.duration / av.time_base if c.duration else 0.0
    except MediaError:
        raise
    except Exception as e:
        raise MediaError("This file is not audio or video that Kural can read.") from e
    return {"kind": "video" if video else "audio", "duration": float(duration),
            "vcodec": video[0].codec_context.name if video else None}


def read_audio(path: Path, sr: int = SR, channels: int = 1, filters: str | None = None) -> np.ndarray:
    """Decode any media file to float32. Mono gives shape (n,), stereo gives (2, n)."""
    args = ["-i", path, "-vn"]
    if filters:
        args += ["-af", filters]
    raw = ffmpeg(*args, "-ac", channels, "-ar", sr, "-f", "f32le", "-")
    x = np.frombuffer(raw, dtype=np.float32)
    if x.size == 0:
        raise MediaError("This file has no audio in it.")
    return x.copy() if channels == 1 else x.reshape(-1, channels).T.copy()


def write_wav(path: Path, x: np.ndarray, sr: int = SR) -> None:
    sf.write(str(path), x if x.ndim == 1 else x.T, sr, subtype="PCM_16")


def write_mp3(path: Path, x: np.ndarray, sr: int = SR) -> None:
    channels = 1 if x.ndim == 1 else x.shape[0]
    data = (x if x.ndim == 1 else x.T).astype(np.float32).tobytes()
    ffmpeg("-f", "f32le", "-ar", sr, "-ac", channels, "-i", "-",
           "-ar", 44100, "-codec:a", "libmp3lame", "-b:a", "192k", path, stdin=data)


def tempo(x: np.ndarray, factor: float, sr: int = SR) -> np.ndarray:
    """Change speed without changing pitch."""
    if abs(factor - 1) < 0.01 or len(x) == 0:
        return x
    raw = ffmpeg("-f", "f32le", "-ar", sr, "-ac", 1, "-i", "-", "-af", f"atempo={factor:.4f}",
                 "-f", "f32le", "-", stdin=x.astype(np.float32).tobytes())
    return np.frombuffer(raw, dtype=np.float32).copy()


def mux(video: Path, audio: Path, vcodec: str | None, out: Path) -> None:
    """Put a new soundtrack on a video. H.264 is copied untouched, anything else is converted."""
    codec = ["-c:v", "copy"] if vcodec == "h264" else ["-c:v", "libx264", "-crf", "18", "-preset", "fast", "-pix_fmt", "yuv420p"]
    ffmpeg("-i", video, "-i", audio, "-map", "0:v:0", "-map", "1:a:0", *codec,
           "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out)


def rms(x: np.ndarray) -> float:
    return float(np.sqrt(np.mean(np.square(x, dtype=np.float64)))) if len(x) else 0.0


def level(x: np.ndarray, target_db: float = -20.0, ceiling: float = 0.95) -> np.ndarray:
    """Bring speech to a steady loudness (measured on the loud parts) without clipping."""
    voiced = np.abs(x) > 0.01
    r = rms(x[voiced]) if voiced.any() else 0
    if r == 0:
        return x
    x = x * (10 ** (target_db / 20) / r)
    peak = np.abs(x).max()
    return x * (ceiling / peak) if peak > ceiling else x


def fade(x: np.ndarray, ms: float = 8, sr: int = SR) -> np.ndarray:
    n = min(int(sr * ms / 1000), len(x) // 2)
    if n:
        x = x.copy()
        ramp = np.linspace(0, 1, n, dtype=np.float32)
        x[:n] *= ramp
        x[-n:] *= ramp[::-1]
    return x


def trim(x: np.ndarray, sr: int = SR, floor: float = 0.006, keep_ms: float = 60) -> np.ndarray:
    """Cut silence off both ends."""
    loud = np.flatnonzero(np.abs(x) > floor)
    if not len(loud):
        return x
    k = int(sr * keep_ms / 1000)
    return x[max(0, loud[0] - k): loud[-1] + k]


def speech_regions(x: np.ndarray, sr: int = SR, min_silence_ms: int = 300) -> list[tuple[float, float]]:
    """Start and end, in seconds, of every stretch of speech (Silero voice activity detection)."""
    import librosa
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    y = librosa.resample(x, orig_sr=sr, target_sr=16000) if sr != 16000 else x
    opts = VadOptions(min_silence_duration_ms=min_silence_ms, speech_pad_ms=80)
    return [(t["start"] / 16000, t["end"] / 16000) for t in get_speech_timestamps(y, opts)]
