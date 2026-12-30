# Installation

## Requirements

| | Minimum | Recommended |
|---|---|---|
| Computer | Mac with Apple silicon and macOS 14, 64-bit Windows 10 (version 1803) or 11, or 64-bit Linux | |
| Memory | 8 GB | 16 GB or more. Kural picks its models to suit, see below |
| Free disk space | 23 GB | 30 GB for every language |
| Graphics | None needed | Apple silicon, or an NVIDIA card with 6 GB or more |
| Internet | For the first start only | |

There is no software to install first. Intel Macs are not supported, because PyTorch no longer publishes the version the speech engine needs for them.

## The first start

Run `Kural.command` (Mac), `Kural.bat` (Windows) or `./kural.sh` (Linux). Before the window opens, it downloads:

| Part | Where it goes | Size |
|---|---|---|
| Node.js, npm and uv, checked against fixed checksums | `.tools` | 0.2 GB |
| Kural's own Python 3.11 | `.tools/python` | 0.1 GB |
| Speech engine, PostgreSQL and ffmpeg | `backend/.venv` | 2 to 6 GB |
| Electron and the window | `frontend/node_modules`, `frontend/dist` | 0.4 GB |
| Main speech models | `~/.cache/huggingface` | 8 to 13 GB, depending on memory |

The models for French, German, Italian, Korean and Chinese *speech*, and any you pick yourself in Settings, are downloaded when you first use them. To get those languages at once, use `--all-models`.

Your existing Node.js, Python or PostgreSQL is neither used nor changed. All of this is left out of git.

### Which models your computer gets

Kural looks at the installed memory, uses at most 60% of it, and picks the best models that fit:

| Memory | English voice | Transcribing English | Transcribing other languages | Models kept ready at once |
|---|---|---|---|---|
| Under 5 GB | Fast | Small | Small | 1 |
| 5 to 8 GB | Fast | Fast and accurate | Fast and accurate | 1, or 2 small ones |
| 9 to 15 GB | Best | Fast and accurate | Most accurate | 1 or 2 |
| 16 to 31 GB | Best | Fast and accurate | Most accurate | 2 to 4 |
| 32 GB or more | Best | Fast and accurate | Most accurate | All that you use |

Keeping more models ready means less waiting when you switch between speaking, transcribing and dubbing. If other apps are using the memory, Kural makes room by unloading models first. You can choose differently in Settings. If you add memory, Kural picks again on the next start.

**Options**, for `./kural.sh`, `Kural.command` and `Kural.bat`:

| Option | Effect |
|---|---|
| `--setup-only` | Install and download, but do not open the window |
| `--all-models` | Also download the models for every language, about 4 GB more |
| `--no-models` | Skip the models; each one is then downloaded when it is first used |

**After a `git pull`** just start Kural. It updates what changed, and only that.

**Mac:** a cloned repository opens without questions. If you downloaded a ZIP instead, macOS may refuse to open `Kural.command`: right-click it and choose Open. The first time you record, macOS asks to allow the microphone. The question may name Terminal; that is expected.

**Linux:** the window needs a few system libraries. If any are missing, Kural installs them with `apt`, `dnf` or `pacman`, and asks for your password. Ubuntu 23.10 and newer also need permission for the window's security sandbox. `curl` or `wget` must be present, which is normal.

**Company networks:** the first start needs registry.npmjs.org, github.com, pypi.org, files.pythonhosted.org, download.pytorch.org and huggingface.co. A proxy set in `HTTPS_PROXY` is used.

## Where your data is

Voices, exports, the database and the log are in the Kural data folder, outside the repository, so a new clone keeps your voices. It is `~/Library/Application Support/Kural` on a Mac, `%LOCALAPPDATA%\Kural` on Windows and `~/.local/share/Kural` on Linux. Settings in the app shows the exact path.

## Options

Copy `.env.example` to `.env` in the project folder.

**Your own PostgreSQL** (13 or newer). Create an empty database, then set:

```
DATABASE_URL=postgresql://user:password@localhost:5432/kural
```

Kural creates its tables on the next start. Voices already in the built-in database are not copied over.

**Another data folder:** `KURAL_DATA_DIR=/path/to/folder`

## Back up, move, remove

- **Back up:** close Kural, then copy the data folder. With your own PostgreSQL, also run `pg_dump`.
- **Restore or move the project folder:** the project folder can move freely, and repairs itself on the next start. The data folder must go back to the same path on the same kind of system, because the database stores file locations.
- **Remove:** delete the project folder, the data folder, and the Hugging Face cache if nothing else uses it.
