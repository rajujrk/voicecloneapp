"""Hears laughs, sighs, coughs and throat clearing in a recording.

The model is PANNs CNN14 (Kong et al., 2020), trained on AudioSet. Only its scores for a few human sounds are used.
"""
import numpy as np
import torch
import torch.nn.functional as F
from torch import nn

SR = 32000
WINDOW, HOP = 1.5, 0.25  # seconds
SAME = 3.0  # the same sound again within this many seconds is not tagged twice
REPO = "nicofarr/panns_Cnn14"

# tag -> (AudioSet classes, score at which it counts). Cut-offs were set on half of 360 clips of the VocalSound
# dataset and checked on the other half: 50 to 70% of each sound is found, with next to no false tags in speech. A sigh and a gasp sound alike to the model, so breaths of
# both kinds become a sigh. Sniffs and groans are not told apart from other sounds well enough to be used.
SOUNDS = {
    "laugh": ([16, 17, 18, 19, 20, 21], 0.02),
    "sigh": ([26, 44], 0.28),
    "cough": ([47], 0.15),
    "clear throat": ([48], 0.20),
}
SNEEZE = [49]  # there is no tag for a sneeze, but it must not be taken for something else


class _Block(nn.Module):
    def __init__(self, i: int, o: int):
        super().__init__()
        self.conv1, self.conv2 = nn.Conv2d(i, o, 3, 1, 1, bias=False), nn.Conv2d(o, o, 3, 1, 1, bias=False)
        self.bn1, self.bn2 = nn.BatchNorm2d(o), nn.BatchNorm2d(o)

    def forward(self, x, pool: int):
        return F.avg_pool2d(F.relu(self.bn2(self.conv2(F.relu(self.bn1(self.conv1(x)))))), pool)


class Listener(nn.Module):
    def __init__(self):
        super().__init__()
        import librosa
        self.bn0 = nn.BatchNorm2d(64)
        sizes = [1, 64, 128, 256, 512, 1024, 2048]
        for i in range(6):
            setattr(self, f"conv_block{i + 1}", _Block(sizes[i], sizes[i + 1]))
        self.fc1, self.fc_audioset = nn.Linear(2048, 2048), nn.Linear(2048, 527)
        self.register_buffer("mel", torch.tensor(librosa.filters.mel(sr=SR, n_fft=1024, n_mels=64, fmin=50, fmax=14000)), persistent=False)
        self.register_buffer("window", torch.hann_window(1024), persistent=False)

    def forward(self, x):
        power = torch.stft(x, 1024, 320, window=self.window, return_complex=True).abs() ** 2
        x = 10 * torch.log10((self.mel @ power).clamp(min=1e-10)).transpose(1, 2)[:, None]
        x = self.bn0(x.transpose(1, 3)).transpose(1, 3)
        for i in range(6):
            x = getattr(self, f"conv_block{i + 1}")(x, 2 if i < 5 else 1)
        x = x.mean(3)
        return torch.sigmoid(self.fc_audioset(F.relu(self.fc1(x.max(2).values + x.mean(2)))))


def load() -> Listener:
    from huggingface_hub import hf_hub_download
    from safetensors.torch import load_file
    weights = {k.removeprefix("backbone."): v for k, v in load_file(hf_hub_download(REPO, "model.safetensors")).items()}
    model = Listener()
    missing = model.load_state_dict(weights, strict=False).missing_keys
    if missing:
        raise RuntimeError(f"The sound model is incomplete: {missing[:3]}")
    return model.eval()


@torch.inference_mode()
def scores(model: Listener, windows: np.ndarray) -> np.ndarray:
    return np.concatenate([model(torch.from_numpy(windows[i: i + 16])).numpy() for i in range(0, len(windows), 16)])


def pick(row: np.ndarray) -> tuple[str | None, float]:
    """The tag for one window, and how far it is over its cut-off (1 is just enough)."""
    over = {tag: float(row[ids].max()) / cut for tag, (ids, cut) in SOUNDS.items()}
    tag = max(over, key=over.get)
    if over[tag] < 1 or row[SNEEZE].max() > max(row[SOUNDS[tag][0]].max(), 0.3):
        return None, 0.0
    return tag, over[tag]


def find(model: Listener, x: np.ndarray, progress=lambda f: None) -> list[tuple[float, str]]:
    """Middle, in seconds, and tag of every sound in `x` (mono, 32 kHz)."""
    size, hop = int(WINDOW * SR), int(HOP * SR)
    x = np.pad(x, (size // 2, size))
    heard = []
    starts = range(0, len(x) - size, hop)
    for i in range(0, len(starts), 16):
        batch = np.stack([x[s: s + size] for s in starts[i: i + 16]]).astype(np.float32)
        for s, row in zip(starts[i: i + 16], scores(model, batch)):
            tag, strength = pick(row)
            if tag:
                heard.append((s / SR, tag, strength))
        progress((i + 16) / len(starts))
    out: list[tuple[float, str]] = []
    group: list = []
    for h in [*heard, (float("inf"), "", 0.0)]:  # neighbouring windows hear the same sound; keep one tag for them
        if group and h[0] - group[-1][0] > 2 * HOP + 0.01:
            totals: dict[str, float] = {}
            for _, tag, strength in group:
                totals[tag] = totals.get(tag, 0) + strength
            tag = max(totals, key=totals.get)
            same = [(t, s) for t, g, s in group if g == tag]
            at = sum(t * s for t, s in same) / sum(s for _, s in same)
            if not (out and out[-1][1] == tag and at - out[-1][0] < SAME):  # one long laugh is one tag
                out.append((at, tag))
            group = []
        group.append(h)
    return out
