# AI agents

Kural has a built-in MCP server. AI agents such as Claude, ChatGPT and Antigravity can use it to speak in your cloned voices, transcribe files and dub videos.

## Connect one

1. Open **Agents** in Kural and turn on **Allow agents to connect**. It is off until you do.
2. Make a key. Name it after the agent, and choose what it may do and which voices it may use.
3. Copy the key. It is shown only once.
4. Pick your agent under **Connect an agent** and follow the steps. They already contain your key and the right paths.
5. Keep Kural open, and ask the agent something like *"Use Kural to say good morning in my voice."*

The Agents page shows when each key was last used, so you can see that it worked.

| Agent | How it connects |
|---|---|
| Claude desktop app | Starts Kural's bridge (`backend/kural_mcp.py`) as a local server |
| Claude Code, Antigravity, Codex, Cursor, VS Code | The address `http://127.0.0.1:47615/mcp`, with the key as a bearer token |
| ChatGPT | OpenAI's [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels), which runs the bridge. It needs an OpenAI Platform account and a ChatGPT plan that allows custom MCP servers |
| Any other MCP agent | The address or the bridge |

Agents that run only on the internet, such as claude.ai in a browser or on a phone, cannot reach Kural, because it does not open your computer to the internet.

## What an agent can do

| Tool | Needs | Does |
|---|---|---|
| `list_voices` | Any key | Lists the voices the key may use, the languages and the expression tags |
| `speak` | Speak | Turns text into an MP3 in a cloned voice |
| `transcribe` | Transcribe | Writes down an audio or video file, with times, and with expression tags if asked |
| `dub` | Dub | Replaces the voice in a file. With `lines`, it speaks new or translated words |
| `check_job` | Any key | Gets the result of work that took longer than 40 seconds |

Agents can translate, which Kural alone does not do. Try: *"Transcribe /Users/me/talk.mp4 with Kural, translate it into Tamil, and dub it in my voice."*

Everything an agent makes also appears in Kural, marked with the name of its key.

## Staying in control

- Agents can not add, rename or delete voices, change settings, or see work they did not start themselves.
- With *Transcribe* or *Dub*, an agent can open any audio or video file you can open on this computer. It cannot read other kinds of file.
- What an agent writes and reads, including transcripts, goes to the company that runs it. The audio stays on this computer unless the agent asks for the sound itself.
- Delete a key to stop one agent at once. Turn off *Allow agents to connect* to stop all of them.
- Kural stores only a fingerprint of each key. The agent keeps the key itself in its settings file, so do not share that file or put it in git.
- One key can have at most five jobs waiting.

## Without MCP

Your own scripts can use the same keys.

```
curl http://127.0.0.1:47615/agent/v1/speech \
  -H "Authorization: Bearer YOUR_KURAL_KEY" -H "Content-Type: application/json" \
  -d '{"voice": "Name of a voice", "text": "Hello", "language": "en"}'
```

This returns a `job_id`. Ask `GET /agent/v1/jobs/{job_id}?wait=25` until `status` is `done`; the answer has the file and a link. The other routes are `GET /agent/v1/voices`, `POST /agent/v1/transcripts` (`path`, `language`) and `POST /agent/v1/dubs` (`path`, `voice`, and optionally `lines`, `language`, `keep_background`).
