"""Fetch models ahead of time, so everything works offline: python -m kural.download [all]"""
import os
import shutil
import sys

from . import config, hardware, singer

os.environ.pop("TQDM_DISABLE", None)  # show progress here

_TTS = ["t3_*.safetensors", "s3gen_meanflow.safetensors", "ve.safetensors", "*.json", "*.txt", "*.pt", "*.model"]
MODELS = {  # name: (what it is for, size in GB, repository, files)
    "turbo": ("English voice, best", 3.0, "ResembleAI/chatterbox-turbo", _TTS),
    "nano": ("English voice, fast", 1.9, "ResembleAI/chatterbox-nano", _TTS),
    "large-v3": ("Transcription, most accurate", 3.1, "Systran/faster-whisper-large-v3", None),
    "large-v3-turbo": ("Transcription", 1.6, "mobiuslabsgmbh/faster-whisper-large-v3-turbo", None),
    "small": ("Transcription, small", 0.5, "Systran/faster-whisper-small", None),
    "vc": ("Dubbing and Tamil voice conversion", 1.1, "ResembleAI/chatterbox", ["s3gen.safetensors", "ve.safetensors", "conds.pt"]),
    "tags": ("English tag suggestions", 0.5, "SamLowe/roberta-base-go_emotions", ["*.safetensors", "*.json", "*.txt"]),
    "sounds": ("Laughs, sighs and coughs in recordings", 0.3, "nicofarr/panns_Cnn14", ["*.safetensors", "*.json"]),
    "demucs": ("Background sound separation", 0.1, "adefossez/HTDemucs", None),
    "singer": ("Singing in a cloned voice", 2.5, None, None),
    "tamil": ("Tamil speech", 0.1, "facebook/mms-tts-tam", ["*.safetensors", "*.json"]),
    "mtl": ("French, German, Italian, Korean and Chinese voice", 3.2, "ResembleAI/chatterbox",
            ["ve.pt", "t3_mtl23ls_v3.safetensors", "s3gen.pt", "grapheme_mtl_merged_expanded_v1.json", "conds.pt", "Cangjie5_TC.json"]),
    "tags-other": ("Tag suggestions for other languages", 1.1, "MilaNLProc/xlm-emo-t", ["*.bin", "*.json", "*.model"]),
}


def wanted(room: float, everything: bool) -> list[str]:
    """The models this computer will use when the settings are left on automatic."""
    names = [hardware.english_model(room), hardware.transcription_model(room, "en"), hardware.transcription_model(room, "ta"),
             "vc", "tags", "sounds", "demucs", "singer", "tamil", *(["mtl", "tags-other"] if everything else [])]
    return list(dict.fromkeys(names))


def main() -> None:
    from huggingface_hub import constants, snapshot_download
    cache = config.Path(constants.HF_HUB_CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    names = wanted(hardware.budget(), "all" in sys.argv[1:])
    print(f"This computer has {hardware.total_gb():.0f} GB of memory. Models that suit it, "
          f"{sum(MODELS[n][1] for n in names):.1f} GB in total:", flush=True)
    for name in names:
        label, size, repo, patterns = MODELS[name]
        print(f"- {label} ({size} GB)", flush=True)
        if shutil.disk_usage(cache).free < (size + 1) * 1e9:
            sys.exit(f"There is not enough free space for this model in {cache}.")
        if name == "singer":
            singer.download()  # comes from several places
        else:
            snapshot_download(repo, allow_patterns=patterns)
    print("Models are ready.")


if __name__ == "__main__":
    main()
