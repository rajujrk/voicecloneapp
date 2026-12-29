# Kural

Clone your voice, make it speak, transcribe recordings and dub videos. Everything runs on your own computer. There is no account, and nothing is uploaded unless you connect an AI agent.

*Kural (குரல்) is Tamil for "voice".* Each voice you clone is drawn as a kolam made from how it sounds.

![The home screen](docs/images/home.png)

## Start it

Nothing needs to be installed first. Clone the repository and run it:

```
git clone <repository address> kural
cd kural
```

| Computer | Double-click | Or in a terminal |
|---|---|---|
| Mac (M1 or newer, macOS 14 or newer) | `Kural.command` | `./kural.sh` |
| Windows 10 or 11, 64-bit | `Kural.bat` | `Kural.bat` |
| Linux, 64-bit | | `./kural.sh` |

The first start downloads everything Kural needs, then opens the app by itself. It picks speech models that suit your computer's memory. Allow about 20 GB of free space. If it is interrupted, start it again and it continues. After that it opens straight away and works without the internet.

## What it does

| Feature | Details |
|---|---|
| Voices | Read a text aloud for 30 to 60 seconds, or upload a recording. Listen, retake, then save under a name. |
| Speak | Type text, pick a cloned voice, add expression tags by hand or with AI, export MP3. |
| Speech to text | Speak, or use audio or video, and get text in English, French, German, Italian, Korean, Tamil and Chinese. Expressions are marked with tags. Copy it, hear it in a cloned voice, or export text, SRT or VTT. |
| Music | Split a song into vocal and music, sing the vocal in a cloned voice, mix them again, and export the song or either part. |
| Agents | Let Claude, ChatGPT, Antigravity, Codex, Cursor and others use your voices through MCP, with API keys you control. |
| Dub | Replace the voice in a video or audio file. Compare takes, retake one line or all of it, export MP4 or MP3. |

## Documents

- [Installation](docs/INSTALL.md): requirements, setup, using your own PostgreSQL, backup, removal
- [User guide](docs/USER_GUIDE.md): every screen, the expression tags, tips for a closer match
- [AI agents](docs/AGENTS.md): connect Claude, ChatGPT, Antigravity and others
- [Architecture](docs/ARCHITECTURE.md): how it is built, the models, the database, the API
- [Troubleshooting](docs/TROUBLESHOOTING.md)

## Please note

Only clone your own voice, or one whose owner has agreed. Kural asks you to confirm this for every voice. All generated speech carries an inaudible watermark, added by the speech engine, that identifies it as synthetic.

## Credits

Developed and crafted by **Rajkumar Jeyakumar**. Copyright © 2026 [rajutechie.com](https://rajutechie.com)

Learn more about AI and technology: [youtube.com/@rajutechietalks](https://www.youtube.com/@rajutechietalks)
