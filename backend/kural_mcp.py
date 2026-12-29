"""Kural's MCP server.

Inside the app it answers at http://127.0.0.1:47615/mcp. For agents that can only start a local command,
such as Claude's desktop app, run this file: it speaks MCP over stdin/stdout and passes calls to the open app.

    python kural_mcp.py               reads the key from KURAL_API_KEY
    python kural_mcp.py --key KEY
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Annotated, Any, Callable

import httpx
from mcp.server.mcpserver import Audio, Context, MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

PORT_FILE = Path(__file__).resolve().parents[1] / ".tools" / "port"  # written by the app when it starts
WAIT = 40           # seconds a tool call waits before handing back a job id; many agents give up after 60
MAX_AUDIO = 3_000_000

INSTRUCTIONS = """Kural speaks text in voices its owner has cloned, transcribes recordings and dubs videos, on their computer.
Call list_voices first: it gives the voice names, the languages and the expression tags.
Work can take a while. When a result says status "running" or "queued", call check_job with its job_id until it is done.
Results give a file path on the computer Kural runs on, and a link that opens there for one day. Show the person both.
These are real people's voices. Only write what the voice's owner would want to be heard saying, never use a voice
to pass as someone in order to deceive, and ask the person first when the purpose is unclear."""

Voice = Annotated[str, Field(description="Name of a cloned voice, from list_voices")]
Language = Annotated[str, Field(description="en, fr, de, it, ko, ta or zh")]
FilePath = Annotated[str, Field(description="Full path of an audio or video file on the computer Kural runs on")]


def build(base: Callable[[], str], key: Callable[[Context], str]) -> MCPServer:
    server = MCPServer("Kural", instructions=INSTRUCTIONS, version="1.0.0", log_level="WARNING")

    async def call(ctx: Context, method: str, path: str, **kw: Any) -> dict:
        try:
            # Requests go straight to this computer, never through a proxy
            async with httpx.AsyncClient(base_url=base(), timeout=120, trust_env=False) as c:
                r = await c.request(method, f"/agent/v1{path}", headers={"Authorization": f"Bearer {key(ctx)}"}, **kw)
        except httpx.HTTPError as e:
            raise ToolError("Kural is not open. Ask the person to open the Kural app on their computer, then try again.") from e
        if r.is_success:
            return r.json()
        detail = r.json().get("detail") if "json" in r.headers.get("content-type", "") else None
        if isinstance(detail, list):  # a value did not pass validation
            detail = "; ".join(f"{'.'.join(map(str, d['loc'][1:]))}: {d['msg']}" for d in detail)
        raise ToolError(detail or f"Kural answered with status {r.status_code}.")

    async def finish(ctx: Context, job_id: str) -> dict:
        until = time.monotonic() + WAIT
        while True:
            job = await call(ctx, "GET", f"/jobs/{job_id}", params={"wait": 4})
            if job["status"] == "failed":
                raise ToolError(job.get("error") or "Kural could not finish this.")
            if job["status"] in ("done", "cancelled"):
                return job
            await ctx.report_progress(job["progress"], 1.0, job["stage"])
            if time.monotonic() >= until:
                return job | {"next": f"Still working. Call check_job with job_id {job_id} to get the result."}

    async def submit(ctx: Context, path: str, body: dict) -> dict:
        job = await call(ctx, "POST", path, json=body)
        done = await finish(ctx, job["job_id"])
        return done | ({"warnings": job["warnings"]} if job.get("warnings") else {})

    def say(result: dict) -> str:
        return json.dumps(result, ensure_ascii=False, indent=1)

    @server.tool(title="List voices", annotations={"readOnlyHint": True, "openWorldHint": False}, structured_output=False)
    async def list_voices(ctx: Context) -> str:
        """List the cloned voices you may use, the languages, and the expression tags each language understands."""
        return say(await call(ctx, "GET", "/voices"))

    @server.tool(title="Speak text", annotations={"destructiveHint": False, "openWorldHint": False}, structured_output=False)
    async def speak(
        ctx: Context,
        voice: Voice,
        text: Annotated[str, Field(description="What to say, in the chosen language, up to 20,000 characters. Tags such as [laugh], "
                                               "[happy] or [pause 1] add expression; list_voices shows which work")],
        language: Language = "en",
        auto_tags: Annotated[bool, Field(description="Let Kural add expression tags that suit the text")] = False,
        speed: Annotated[float, Field(description="0.7 to 1.4")] = 1.0,
        include_audio: Annotated[bool, Field(description="Also return the sound itself. Only for agents that can play or "
                                                         "analyse audio")] = False,
    ) -> list:
        """Read text aloud in a cloned voice and save it as an MP3."""
        r = await submit(ctx, "/speech", {"voice": voice, "text": text, "language": language, "auto_tags": auto_tags, "speed": speed})
        out: list = [say(r)]
        if include_audio and r["status"] == "done" and os.path.getsize(r["file"]) <= MAX_AUDIO:
            out.append(Audio(path=r["file"]))
        return out

    @server.tool(title="Transcribe a file", annotations={"destructiveHint": False, "openWorldHint": False}, structured_output=False)
    async def transcribe(
        ctx: Context, file_path: FilePath, language: Language = "en",
        expressions: Annotated[bool, Field(description="Mark moods, whispering and pauses with the tags that speak understands")] = False,
    ) -> str:
        """Write down what is said in an audio or video file. `language` is the language spoken in it.
        Returns the text, and lines with start and end times in seconds."""
        return say(await submit(ctx, "/transcripts", {"path": file_path, "language": language, "expressions": expressions}))

    @server.tool(title="Dub a file", annotations={"destructiveHint": False, "openWorldHint": False}, structured_output=False)
    async def dub(
        ctx: Context,
        file_path: FilePath,
        voice: Voice,
        lines: Annotated[list[dict] | None, Field(description="Leave out to keep the words, timing and emotion and change only the "
                         "voice. To change or translate the words, pass every line as {start, end, text}, with the times "
                         "from transcribe")] = None,
        language: Annotated[str, Field(description="Language of `lines`: en, fr, de, it, ko, ta or zh")] = "en",
        keep_background: Annotated[bool, Field(description="Keep music and background sound")] = True,
    ) -> str:
        """Replace the voice in an audio or video file with a cloned voice. The original is not changed.
        To dub into another language: call transcribe, translate each line, then call this with the translated lines."""
        return say(await submit(ctx, "/dubs", {"path": file_path, "voice": voice, "lines": lines, "language": language,
                                               "keep_background": keep_background}))

    @server.tool(title="Check a job", annotations={"readOnlyHint": True, "openWorldHint": False}, structured_output=False)
    async def check_job(ctx: Context, job_id: str) -> str:
        """Get the result of work that was still running. Waits up to 40 seconds for it to finish."""
        return say(await finish(ctx, job_id))

    return server


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--key", default=os.environ.get("KURAL_API_KEY", ""))
    args = ap.parse_args()
    if not args.key:
        sys.exit("Set KURAL_API_KEY, or pass --key. Keys are made in Kural, on the Agents page.")

    def base() -> str:  # looked up on every call, so Kural may be opened or restarted later
        try:
            return f"http://127.0.0.1:{int(PORT_FILE.read_text())}"
        except (OSError, ValueError):
            return "http://127.0.0.1:47615"

    build(base, lambda ctx: args.key).run("stdio")


if __name__ == "__main__":
    main()
