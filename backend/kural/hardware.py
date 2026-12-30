"""Chooses models that fit this computer.

NEEDS holds measured memory, in GB: the peak while a model loads and runs, and what it keeps afterwards.
Kural plans with 60% of the computer's memory and leaves the rest to the system, the window and other apps.
With an NVIDIA card the models live on the card, so its memory counts as well.
"""
import psutil

SHARE = 0.6
NEEDS = {  # model: (peak, kept)
    "nano": (4.0, 2.8), "turbo": (5.4, 3.8), "mtl": (5.3, 4.7), "vc": (2.4, 2.3), "demucs": (1.6, 1.2), "singer": (4.7, 3.6),
    "sounds": (0.9, 0.5), "tamil": (0.4, 0.3), "encoder": (0.1, 0.1),
    "whisper:small": (1.2, 1.1), "whisper:medium": (3.1, 2.9),
    "whisper:large-v3-turbo": (2.7, 2.6), "whisper:large-v3": (5.0, 4.8),
}


def total_gb() -> float:
    return psutil.virtual_memory().total / 2**30


def free_gb() -> float:
    return psutil.virtual_memory().available / 2**30


def card_gb() -> float | None:
    """Memory of the NVIDIA card, if there is one."""
    import torch
    return torch.cuda.get_device_properties(0).total_memory / 2**30 if torch.cuda.is_available() else None


def budget(ram: float | None = None) -> float:
    return SHARE * (total_gb() if ram is None else ram)


def fits(model: str, room: float) -> bool:
    return NEEDS[model][0] <= room


def english_model(room: float) -> str:
    return "turbo" if fits("turbo", room) else "nano"


def transcription_model(room: float, language: str) -> str:
    # The full model hears languages other than English clearly better; for English the turbo version is as good
    order = ["large-v3-turbo", "small"] if language == "en" else ["large-v3", "large-v3-turbo", "small"]
    return next((m for m in order if fits(f"whisper:{m}", room)), "small")


def to_unload(loaded: list[str], new: str, room: float, free: float) -> list[str]:
    """Which loaded models (oldest first) have to go before `new` is loaded."""
    kept = {m: NEEDS[m][1] for m in loaded}
    gone = []
    for m in loaded:
        if sum(kept.values()) + NEEDS[new][0] <= room and NEEDS[new][0] <= free:
            break
        free += kept.pop(m)
        gone.append(m)
    return gone


def choices() -> dict:
    room = budget()
    return {"ram_gb": round(total_gb()), "english": {"turbo": "best", "nano": "fast"}[english_model(room)],
            "transcribe_english": transcription_model(room, "en"), "transcribe_other": transcription_model(room, "ta")}
