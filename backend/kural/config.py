"""Paths, environment and language tables shared by the whole backend."""
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


if sys.platform == "win32":
    # Microsoft's C++ runtime comes with the Python packages (msvc-runtime), so it need not be installed
    os.add_dll_directory(str(Path(sys.prefix) / "Scripts"))


def _load_env_file() -> None:
    env = ROOT / ".env"
    if not env.exists():
        return
    for line in env.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            value = value.strip().strip("\"'")
            if value:
                os.environ.setdefault(key.strip(), value)


_load_env_file()

# These must be set before torch / huggingface_hub are imported.
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
os.environ.setdefault("TQDM_DISABLE", "1")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
os.environ.setdefault("TOKENIZERS_PARALLELISM", "false")
warnings.filterwarnings("ignore", category=FutureWarning)

from platformdirs import user_data_dir  # noqa: E402

DATA_DIR = Path(os.environ.get("KURAL_DATA_DIR") or user_data_dir("Kural", appauthor=False)).expanduser()
DATABASE_URL = os.environ.get("DATABASE_URL")
TOKEN = os.environ.get("KURAL_TOKEN")
STATIC_DIR = ROOT / "frontend" / "dist"

DIRS = {name: DATA_DIR / name for name in ("voices", "drafts", "speech", "transcripts", "dubs", "songs")}
for d in DIRS.values():
    d.mkdir(parents=True, exist_ok=True)

port = 8765  # where the backend listens; set at start

SR = 24000  # sample rate of every voice model we use

LANGUAGES = {
    "en": "English", "fr": "French", "de": "German", "it": "Italian",
    "ko": "Korean", "ta": "Tamil", "zh": "Chinese",
}

DEFAULT_SETTINGS = {
    "device": "auto",                # auto | cpu | mps | cuda
    # "auto" picks what fits this computer's memory, see hardware.py
    "stt_model": "auto",             # auto | small | medium | large-v3-turbo | large-v3
    "english_quality": "auto",       # auto | best (Turbo) | fast (Nano)
    "agents_enabled": False,         # AI agents may connect with an API key
}
