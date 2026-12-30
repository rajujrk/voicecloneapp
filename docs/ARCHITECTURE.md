# Architecture

```
Electron window (React, Vite)
      |  HTTP on 127.0.0.1, random port, secret key per launch
Python backend (FastAPI) ---- one-at-a-time job queue ---- speech models (PyTorch, CTranslate2)
      |                                                          |
PostgreSQL (built in, or yours)                       files in the Kural data folder
```

Electron starts the backend, waits for `/api/health`, then loads the UI from it. Closing the window closes the backend's stdin, which stops the database and exits. The same happens if Electron crashes, so nothing is left running.

## Folders

| Path | Purpose |
|---|---|
| `frontend/electron/main.cjs` | Starts and stops the backend, permissions, window |
| `frontend/src/pages` | One file per screen |
| `frontend/src/lib/store.tsx` | Shared state and job tracking |
| `frontend/src/components/Kolam.tsx` | Draws a voice from its pitch and frequency balance |
| `backend/kural/api.py` | HTTP API and input checks |
| `backend/kural/jobs.py`, `tasks.py` | Queue, and the work behind each screen |
| `backend/kural/hardware.py` | Chooses models that fit the computer's memory |
| `backend/kural/engine.py` | Loads and unloads models, voice cloning and conversion |
| `backend/kural/synth.py`, `tags.py`, `tamil.py` | Long text, expression tags, Tamil numbers |
| `backend/kural/stt.py`, `dub.py`, `voices.py`, `media.py` | Transcription, dubbing, recording checks, ffmpeg |
| `backend/kural/expressions.py`, `sounds.py` | Finds pauses, sounds, whispering and moods for transcripts |
| `backend/kural/sing.py` | Splits and mixes songs, cuts the vocal into parts and joins them again |
| `backend/kural/singer.py` | The singing model, and the download of its code |
| `backend/kural/agents.py`, `backend/kural_mcp.py` | API keys and what agents may do; the MCP server and its bridge |
| `backend/kural/migrations` | Database schema, applied in name order at start |
| `kural.sh`, `Kural.command`, `Kural.bat`, `scripts/bootstrap.ps1` | Fetch Node.js, then hand over to `start.mjs` |
| `scripts/start.mjs`, `setup.mjs`, `lib.mjs` | Install what is missing or changed, download models, open the window |
| `scripts/dev.mjs` | Development servers |

## Models

| Job | Model | Licence |
|---|---|---|
| English speech | Chatterbox Turbo, or Chatterbox Nano for *Fast* | MIT |
| French, German, Italian, Korean, Chinese | Chatterbox Multilingual V3 | MIT |
| Tamil | MMS-TTS Tamil, then Chatterbox voice conversion | **CC BY-NC 4.0: not for commercial use** |
| Dubbing, keep the performance | Chatterbox voice conversion | MIT |
| Singing | Seed-VC, with RMVPE, CAMPPlus, BigVGAN and Whisper Small | **GPL-3.0** (Seed-VC), MIT, Apache 2.0 |
| Transcription | Whisper large-v3, large-v3-turbo or small, through faster-whisper | MIT |
| Background separation | HTDemucs | MIT |
| Laughs, sighs and coughs in recordings | PANNs CNN14 | Apache 2.0 |
| Tag suggestions | RoBERTa GoEmotions for English, XLM-EMO for others | See the model pages |

Cloning is zero-shot: the backend cuts the recording down to its cleanest speech (`voices.build_reference`) and the models take the speaker's character from that. No model weights are changed.

`hardware.py` holds the measured memory need of every model. From the installed memory it picks which models to use when Settings says *Automatic*, and how many can stay loaded together. Before loading one it also checks the memory that is free at that moment. With an NVIDIA card, the card's memory counts too. If the GPU cannot run an operation, the backend switches to the CPU and repeats the step.

Singing has its own model, [Seed-VC](https://github.com/Plachtaa/seed-vc), which takes the melody as an input and works at 44.1 kHz. `sing.py` first moves the melody by whole octaves to the one nearest the pitch of the cloned voice. In tests this brought the voice closer than any other setting.

The code of Seed-VC is licensed under GPL-3.0. It is not in this repository: `singer.py` fetches the files it needs from one fixed version, checks their SHA-256 fingerprints and keeps them in the data folder. If you ever distribute Kural together with that code, the GPL applies to the whole.

Chatterbox is installed from one fixed commit, listed in `requirements-engine.txt`, so an update there cannot break Kural. Treat moving to a newer commit as a change to test.

## Database

`voices`, `generations`, `transcripts`, `dubs`, `dub_takes`, `songs`, `song_takes`, `jobs`, `settings`, `api_keys`. Audio and video stay in files; the database holds their paths. Deleting a voice keeps the speech and dubs made with it. To change the schema, add `002_something.sql` to `migrations`.

## API

While Kural runs from `scripts/dev.mjs`, interactive documentation is at `http://127.0.0.1:8765/api/docs` (that page loads its viewer from the internet).

| Request | Purpose |
|---|---|
| `POST /api/voices/check` | Upload a recording, get the quality report and a draft id |
| `POST /api/voices` | Save a draft as a voice |
| `PATCH`, `DELETE /api/voices/{id}` | Rename, delete |
| `POST /api/tags/suggest` | Add tags to a text |
| `POST /api/speech` | Start speech |
| `GET /api/speech/{id}/audio?download=true` | The MP3 |
| `POST /api/transcripts` | Start a transcription |
| `PUT /api/transcripts/{id}`, `GET .../export?format=srt` | Edit, export |
| `POST /api/dubs`, `POST /api/dubs/{id}/script` | New project, write its script |
| `POST /api/dubs/{id}/takes` | Make a take; `base_take_id` and `redo` limit it to some lines |
| `GET /api/takes/{id}/media` or `/mp3` | The result |
| `POST /api/songs`, `POST /api/songs/{id}/takes` | Split a song, sing its vocal |
| `GET /api/songs/{id}/export?part=song` | The song, or `vocals` or `music`, with levels |
| `GET /api/jobs`, `POST /api/jobs/{id}/cancel` | Progress, cancel |

## Security

The backend listens on 127.0.0.1 only. It rejects foreign `Host` and `Origin` headers, and when started by Electron it needs a key that is new for every launch, so web pages and other programs cannot use it. The exceptions are `/mcp` and `/agent`, which are off until you turn them on and need an API key, see [AI agents](AGENTS.md). The window is sandboxed, may use the microphone but not the camera, and cannot leave the app.

## Installing itself

1. The launcher downloads Node.js and npm from the npm registry and checks their SHA-512.
2. `start.mjs` compares a fingerprint of the dependency lists and the folder's location with `.tools/installed.json`. If they differ, it runs `setup.mjs`.
3. `setup.mjs` fetches uv (SHA-256 checked), which installs a private Python 3.11 and the packages at the versions in `requirements.lock`. npm installs from `package-lock.json`.
4. The main models are downloaded, and Electron opens.

To move to a newer Node.js, npm or uv, change the version and checksum together: in `kural.sh` and `scripts/bootstrap.ps1` for the first two, in `scripts/setup.mjs` for uv.

## Development

Start Kural once first, or run it with `--setup-only`. The commands below use your own Node.js; without one, put `.tools/node/bin` on your PATH.

```
node scripts/dev.mjs                        # UI with live reload on http://127.0.0.1:5173
cd backend && .venv/bin/python -m pytest    # on Windows: .venv\Scripts\python -m pytest
cd frontend && npm run build                # type-check and build
```
