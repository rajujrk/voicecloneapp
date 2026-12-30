"""The singing model: Seed-VC, which follows a melody and copies a voice from a short recording.

Its code is GPL-3.0 and not part of this repository. Kural fetches the few files it needs from one fixed version,
checks each against the fingerprints below, and keeps them in its data folder.
"""
import hashlib
import sys
import types

import numpy as np

from . import config, media
from .config import DATA_DIR

RATE = 44100
HOP = 512            # samples per frame of the model
REFERENCE = 15.0     # seconds of the cloned voice it listens to
STEPS = 30           # refinement passes; fewer are faster and rougher

_COMMIT = "51383efd921027683c89e5348211d93ff12ac2a8"
_SOURCE = f"https://raw.githubusercontent.com/Plachtaa/seed-vc/{_COMMIT}/"
CODE = DATA_DIR / "seed-vc"
_FILES = {
    "LICENSE": "8b1ba204bb69a0ade2bfcf65ef294a920f6bb361b317dba43c7ef29d96332b9b",
    "modules/commons.py": "09d1cf334fc7cc9fa62773a184bc2125093241c25a8c1fcb45cbb90f57d8cf2c",
    "modules/diffusion_transformer.py": "9c4cefca4240aed9a4dd38919b2b925f5df1f3e21afadb77ca5b3c00b5dcc90f",
    "modules/wavenet.py": "465b201d20c95b93ccaa8f9966042a9f071d5a45362732f4326d13278e80c2ed",
    "modules/encodec.py": "83dc7d439fa150e8cc8ca1bb071b98ca91109b7fbb08a322ad34d8f4c3efd3dc",
    "modules/flow_matching.py": "a41641065ed7905117778d3093e1ab2915885e10e326cb5d328bfb965712c5c5",
    "modules/length_regulator.py": "7b27440e9b25ea6b77b88910cf45e358e8e76b264acc9108e68ccebbd1bb5dfb",
    "modules/rmvpe.py": "9bdedba5f1df2bda21c603f4e8f2999cd0ab44aeb53f6fe6fc8a3645b3c87a7a",
    "modules/audio.py": "74d065258b7a4ea94fea8469e95710664eda79ef968a49fed63942fe8f738dde",
    "modules/campplus/DTDNN.py": "a29c0629ba070f33137d37b6ab048b0315fc2595136aaf6d2f785835eda7f884",
    "modules/campplus/layers.py": "b9d9ba3c7224a08c5af6190ffbff815d715e6317601e328d19b116e12055167a",
    "modules/bigvgan/bigvgan.py": "e8d71c23f98112304c1f9a9eab6d5ae851aa786eb2cd97df0ebf9d36ce2800e1",
    "modules/bigvgan/env.py": "54ae665797fbb20ed3fc9b856be688f6b8a903b0bed8ff7edabff81dd9cdcd33",
    "modules/bigvgan/utils.py": "82217648462eda8b9a2da977eb73f904d627d66f406f9eb70694e4b66146524d",
    "modules/bigvgan/activations.py": "3ba94028aebabfc994bcd746bf9cbe92ecace528434c922c480be6ada182cad6",
    "modules/bigvgan/meldataset.py": "691e8413fb4c65ee3f603a43b19bdd69652a06a150ce82e72c43363cd268dfc6",
    "modules/bigvgan/alias_free_activation/torch/__init__.py": "2e3138e1052e377ba2e51ea59c7d5d255a519559001757af21dbec4cb9c22471",
    "modules/bigvgan/alias_free_activation/torch/act.py": "0b92766f905251989a160f265f672cf76bce1726f7e1d6df63fa7fc403970219",
    "modules/bigvgan/alias_free_activation/torch/filter.py": "acf2257276e617dd3161e53abc0a1582e586a3d2d618a43235c7f83818b4e179",
    "modules/bigvgan/alias_free_activation/torch/resample.py": "2c7d4c3e897a0b49d2028dc738145429d3e11871bb3c15e8f610c63728ef1bf2",
}
_REPOS = {  # what: (repository, version, files)
    "model": ("Plachta/Seed-VC", "257283f9f41585055e8f858fba4fd044e5caed6e",
              ["DiT_seed_v2_uvit_whisper_base_f0_44k_bigvgan_pruned_ft_ema_v2.pth", "config_dit_mel_seed_uvit_whisper_base_f0_44k.yml"]),
    "melody": ("lj1995/VoiceConversionWebUI", "e6d0c1a17da07c33557852f9dfa2bd44cc75737d", ["rmvpe.pt"]),
    "speaker": ("funasr/campplus", "4fabf087b172c8d3c2e461a824025321bfab0240", ["campplus_cn_common.bin"]),
    "sound": ("nvidia/bigvgan_v2_44khz_128band_512x", "95a9d1dcb12906c03edd938d77b9333d6ded7dfb", ["bigvgan_generator.pt", "config.json"]),
    "words": ("openai/whisper-small", "973afd24965f72e36ca33b3055d56a652f456b4d", ["model.safetensors", "config.json", "preprocessor_config.json"]),
}


def _intact(name: str) -> bool:
    path = CODE / name
    return path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == _FILES[name]


def fetch_code() -> None:
    import httpx
    for name, fingerprint in _FILES.items():
        if _intact(name):
            continue
        data = httpx.get(_SOURCE + name, timeout=30, follow_redirects=True).raise_for_status().content
        if hashlib.sha256(data).hexdigest() != fingerprint:
            raise media.MediaError("The singing model could not be verified after the download, so it was not used.")
        (CODE / name).parent.mkdir(parents=True, exist_ok=True)
        (CODE / name).write_bytes(data)


def download() -> None:
    from huggingface_hub import hf_hub_download
    fetch_code()
    for repo, version, files in _REPOS.values():
        for name in files:
            hf_hub_download(repo, name, revision=version)


def _import():
    """Import the fetched code. Two packages it only needs for training are replaced by empty stand-ins."""
    fetch_code()
    empty = {n: types.ModuleType(n) for n in ("dac", "dac.nn", "dac.nn.quantize", "matplotlib", "matplotlib.pylab")}
    empty["dac.nn.quantize"].VectorQuantize = object
    empty["matplotlib"].use = lambda *_: None
    empty["matplotlib"].pylab = empty["matplotlib.pylab"]
    added = [n for n in empty if n not in sys.modules]
    sys.modules.update({n: empty[n] for n in added})
    sys.path.insert(0, str(CODE))
    try:
        from modules import audio, commons, flow_matching, length_regulator, rmvpe  # noqa: F401 (commons needs two of them later)
        from modules.bigvgan import bigvgan
        from modules.campplus import DTDNN
        return audio, commons, rmvpe, bigvgan, DTDNN
    finally:
        sys.path.remove(str(CODE))
        for n in added:
            del sys.modules[n]


class Singer:
    """The two heavy parts run on `device`; the small ones stay on the processor."""

    def __init__(self, device: str):
        import torch
        import yaml
        from huggingface_hub import hf_hub_download
        from transformers import AutoFeatureExtractor, WhisperModel
        self.audio, commons, rmvpe, bigvgan, campplus = _import()

        def file(part: str, i: int = 0) -> str:
            repo, version, files = _REPOS[part]
            return hf_hub_download(repo, files[i], revision=version)

        def weights(path: str):
            return torch.load(path, map_location="cpu", weights_only=True)

        settings = yaml.safe_load(open(file("model", 1), encoding="utf-8"))
        self.mel_settings = settings["preprocess_params"]["spect_params"]
        shape = commons.recursive_munch(settings["model_params"])
        shape.dit_type = "DiT"
        model = commons.build_model(shape, stage="DiT")
        saved = weights(file("model"))["net"]
        for name in ("cfm", "length_regulator"):
            state = {k.removeprefix("module."): v for k, v in saved[name].items()}
            own = model[name].state_dict()
            missing = model[name].load_state_dict({k: v for k, v in state.items() if k in own and own[k].shape == v.shape}, strict=False).missing_keys
            if set(missing) - {"estimator.t_embedder.freqs", "estimator.input_pos"}:  # these two are computed, not learned
                raise RuntimeError(f"singing model is incomplete: {missing[:3]}")
        del saved
        self.device = torch.device(device)
        self.model = model["cfm"].eval().to(self.device)
        self.model.estimator.setup_caches(max_batch_size=1, max_seq_length=8192)
        self.guide = model["length_regulator"].eval()
        self.melody = rmvpe.RMVPE(file("melody"), is_half=False, device="cpu")
        self.speaker = campplus.CAMPPlus(feat_dim=80, embedding_size=192)
        self.speaker.load_state_dict(weights(file("speaker")))
        self.speaker.eval()
        self.sound = bigvgan.BigVGAN(bigvgan.load_hparams_from_json(file("sound", 1)), use_cuda_kernel=False)
        self.sound.load_state_dict(weights(file("sound"))["generator"])
        self.sound.remove_weight_norm()
        self.sound.eval().to(self.device)
        repo, version, _ = _REPOS["words"]
        self.words = WhisperModel.from_pretrained(repo, revision=version, dtype=torch.float32).encoder.eval()
        self.listen = AutoFeatureExtractor.from_pretrained(repo, revision=version)

    def notes(self, x: np.ndarray) -> np.ndarray:
        """Pitch in Hz, 100 times a second; 0 where nothing is sung. x is 44.1 kHz mono, a part of a song."""
        return self.melody.infer_from_audio(_to_16k(x), thred=0.03).astype(np.float32)

    def _hear(self, x: np.ndarray, pitch: np.ndarray):
        """What is sung, as guidance for the model, and the sound picture (mel) of x."""
        import torch
        s = self.mel_settings
        mel = self.audio.mel_spectrogram(torch.from_numpy(x)[None], s["n_fft"], s["n_mels"], RATE, s["hop_length"], s["win_length"], s["fmin"], None)
        y = _to_16k(x)
        heard = self.words(self.listen([y.numpy()], return_tensors="pt", sampling_rate=16000).input_features).last_hidden_state
        guide = self.guide(heard[:, : len(y) // 320 + 1], ylens=torch.LongTensor([mel.size(2)]), n_quantizers=3, f0=torch.from_numpy(pitch)[None])[0]
        return guide, mel

    def learn(self, ref: np.ndarray) -> dict:
        """Prepare a voice from a 44.1 kHz recording."""
        import torch
        import torchaudio
        ref = ref[: int(REFERENCE * RATE)]
        with torch.inference_mode():
            pitch = self.notes(ref)
            guide, mel = self._hear(ref, pitch)
            bank = torchaudio.compliance.kaldi.fbank(_to_16k(ref)[None], num_mel_bins=80, dither=0, sample_frequency=16000)
            style = self.speaker((bank - bank.mean(0))[None])
        spoken = pitch[pitch > 0]
        return {"guide": guide, "mel": mel, "style": style, "pitch": float(np.median(spoken)) if len(spoken) else 0.0}

    def sing(self, x: np.ndarray, pitch: np.ndarray, voice: dict, seed: int) -> np.ndarray:
        """x, sung on the notes in `pitch` by `voice`. Same length and timing."""
        import torch
        torch.manual_seed(seed)
        with torch.inference_mode():
            guide, _ = self._hear(x, pitch)
            both = torch.cat([voice["guide"], guide], 1).to(self.device)
            mel = self.model.inference(both, torch.LongTensor([both.size(1)]).to(self.device), voice["mel"].to(self.device),
                                       voice["style"].to(self.device), None, STEPS, inference_cfg_rate=0.7)[:, :, voice["mel"].size(2):]
            y = self._listenable(mel.float())
        if not np.isfinite(y).all():
            raise RuntimeError("the singing model gave no usable sound on this device")
        if self.device.type != "cpu" and not follows(pitch, self.notes(y)):
            raise RuntimeError("the singing model lost the melody on this device")
        return np.pad(y, (0, max(0, len(x) - len(y))))[: len(x)]

    def _listenable(self, mel) -> np.ndarray:
        """Mel to sound, a few seconds at a time: the same result as in one go, with far less memory."""
        size, extra, out = 200, 40, []
        for a in range(0, mel.size(2), size):
            i, j = max(0, a - extra), min(mel.size(2), a + size + extra)
            y = self.sound(mel[:, :, i:j])[0, 0].cpu().numpy()
            out.append(y[(a - i) * HOP: (min(a + size, mel.size(2)) - i) * HOP])
        return np.concatenate(out)


def follows(wanted: np.ndarray, sung: np.ndarray) -> bool:
    """False if hardly any note is right, which means that the device calculated nonsense."""
    n = min(len(wanted), len(sung))
    wanted, sung = wanted[:n], sung[:n]
    if (wanted > 0).sum() < 100:  # under a second of singing says little
        return True
    both = (wanted > 0) & (sung > 0)
    return bool((np.abs(np.log2(sung[both] / wanted[both])) < 1 / 12).sum() > 0.1 * (wanted > 0).sum())


def _to_16k(x: np.ndarray):
    import torch
    import torchaudio
    return torchaudio.functional.resample(torch.from_numpy(x), RATE, 16000)
