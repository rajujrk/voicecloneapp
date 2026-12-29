"""Fetch models ahead of time, so everything works offline: python -m kural.download [all]"""
import os
import shutil
import sys

from . import config  # noqa: F401 (sets the environment)

os.environ.pop("TQDM_DISABLE", None)  # show progress here

CORE = [
    ("English voice, best (3.0 GB)", "ResembleAI/chatterbox-turbo", ["*.safetensors", "*.json", "*.txt", "*.pt", "*.model"]),
    ("Dubbing and Tamil voice conversion (1.1 GB)", "ResembleAI/chatterbox", ["s3gen.safetensors", "ve.safetensors", "conds.pt"]),
    ("Transcription (1.6 GB)", "mobiuslabsgmbh/faster-whisper-large-v3-turbo", None),
    ("English tag suggestions (0.5 GB)", "SamLowe/roberta-base-go_emotions", ["*.safetensors", "*.json", "*.txt"]),
    ("Background sound separation (0.1 GB)", "adefossez/HTDemucs", None),
    ("Tamil speech (0.1 GB)", "facebook/mms-tts-tam", ["*.safetensors", "*.json"]),
]
EXTRA = [
    ("English voice, fast (2.0 GB)", "ResembleAI/chatterbox-nano", ["*.safetensors", "*.json", "*.txt", "*.pt", "*.model"]),
    ("French, German, Italian, Korean and Chinese voice (3.2 GB)", "ResembleAI/chatterbox",
     ["ve.pt", "t3_mtl23ls_v3.safetensors", "s3gen.pt", "grapheme_mtl_merged_expanded_v1.json", "conds.pt", "Cangjie5_TC.json"]),
    ("Tag suggestions for other languages (1.1 GB)", "MilaNLProc/xlm-emo-t", ["*.bin", "*.json", "*.model"]),
]


def main() -> None:
    from huggingface_hub import constants, snapshot_download
    cache = config.Path(constants.HF_HUB_CACHE)
    cache.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(cache).free < 3e9:
        sys.exit(f"There is not enough free space for the models in {cache}.")
    for label, repo, patterns in CORE + (EXTRA if "all" in sys.argv[1:] else []):
        print(f"- {label}", flush=True)
        snapshot_download(repo, allow_patterns=patterns)
    print("Models are ready.")


if __name__ == "__main__":
    main()
