"""What AI agents may do. Every request needs an API key made on the Agents page.

An agent can speak, transcribe and dub, as far as its key allows. It can not add, change or delete voices,
and it only sees jobs it started itself. The MCP server (kural_mcp.py) is a thin layer over these routes.
"""
import hashlib
import hmac
import re
import secrets
import shutil
import time
import uuid
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field

from . import config, db, jobs, media, synth, tags
from .config import DIRS, LANGUAGES

router = APIRouter()
Lang = Literal["en", "fr", "de", "it", "ko", "ta", "zh"]
Permission = Literal["speak", "transcribe", "dub"]
MAX_WAITING = 5              # unfinished jobs one key may have
LINK_HOURS = 24
_link_secret = secrets.token_bytes(32)


# --- keys, managed by the person in the app -----------------------------------------------------

class KeyIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    permissions: list[Permission] = Field(min_length=1)
    voice_ids: list[uuid.UUID] | None = None


@router.get("/api/agents")
def overview(request: Request):
    python = config.ROOT / "backend" / ".venv" / ("Scripts/python.exe" if config.sys.platform == "win32" else "bin/python")
    return {
        "enabled": db.settings()["agents_enabled"],
        "url": f"http://127.0.0.1:{request.url.port}/mcp",
        "usual_port": request.url.port in (47615, 8765),
        "command": str(python), "script": str(config.ROOT / "backend" / "kural_mcp.py"),
        "keys": db.query("SELECT id, name, prefix, permissions, voice_ids, uses, created_at, last_used_at "
                         "FROM api_keys ORDER BY created_at DESC"),
    }


@router.put("/api/agents/enabled")
def set_enabled(body: dict):
    db.save_settings({"agents_enabled": body.get("enabled") is True})
    return {"ok": True}


@router.post("/api/agents/keys")
def create_key(body: KeyIn):
    if body.voice_ids is not None and not body.voice_ids and body.permissions != ["transcribe"]:
        raise HTTPException(422, "Choose at least one voice, or allow all of them.")
    key = "kural_" + secrets.token_urlsafe(32)
    row = db.insert("api_keys", name=body.name.strip() or "Agent", prefix=key[:12], key_hash=_hash(key),
                    permissions=sorted(set(body.permissions)),
                    voice_ids=None if body.voice_ids is None else [str(v) for v in body.voice_ids])
    return {"id": row["id"], "key": key}


@router.delete("/api/agents/keys/{id}")
def delete_key(id: uuid.UUID):
    db.query("DELETE FROM api_keys WHERE id = %s", id)
    return {"ok": True}


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode()).hexdigest()  # keys are long and random, so a fast hash is enough


def authenticate(request: Request) -> dict:
    """The key row for this request, or an error an agent can pass on to the person."""
    if not db.settings()["agents_enabled"]:
        raise HTTPException(403, "Agent access is turned off. Turn it on in Kural, on the Agents page.")
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    row = db.one("UPDATE api_keys SET last_used_at = now() WHERE key_hash = %s RETURNING *", _hash(key.strip())) \
        if scheme.lower() == "bearer" and key else None
    if not row:
        raise HTTPException(401, "This Kural API key is missing, wrong or deleted. Make one in Kural, on the Agents page.")
    return row


Key = Depends(authenticate)


def _need(key: dict, permission: str) -> None:
    if permission not in key["permissions"]:
        raise HTTPException(403, f"This key is not allowed to {permission}. Make a key that is, in Kural, on the Agents page.")
    _need_room(key)


# --- what agents call ----------------------------------------------------------------------------

def _voices(key: dict) -> list[dict]:
    rows = db.query("SELECT * FROM voices ORDER BY created_at")
    return [v for v in rows if key["voice_ids"] is None or str(v["id"]) in key["voice_ids"]]


def _voice(key: dict, wanted: str) -> dict:
    allowed = _voices(key)
    for v in allowed:
        if wanted.strip().lower() in (str(v["id"]), v["name"].lower()):
            return v
    names = ", ".join(v["name"] for v in allowed) or "none"
    raise HTTPException(404, f"There is no voice called {wanted} for this key. Available voices: {names}.")


@router.get("/agent/v1/voices")
def agent_voices(key: dict = Key):
    return {
        "voices": [{"name": v["name"], "id": v["id"], "recorded_in": LANGUAGES[v["language"]]} for v in _voices(key)],
        "languages": {code: {"name": name, "sound_tags": tags.tags_for(code)["sounds"], "mood_tags": tags.tags_for(code)["moods"]}
                      for code, name in LANGUAGES.items()},
        "allowed": key["permissions"],
    }


def _need_room(key: dict) -> None:
    waiting = db.one("SELECT count(*) AS n FROM jobs WHERE status IN ('queued', 'running') AND params->>'key_id' = %s",
                     str(key["id"]))["n"]
    if waiting >= MAX_WAITING:
        raise HTTPException(429, f"{waiting} jobs from this key are still waiting. Let them finish first.")


def _submit(key: dict, kind: str, /, **params) -> dict:
    db.query("UPDATE api_keys SET uses = uses + 1 WHERE id = %s", key["id"])
    job = jobs.submit(kind, key_id=str(key["id"]), agent=key["name"], **params)
    return {"job_id": str(job["id"]), "status": "queued"}


class SpeechIn(BaseModel):
    voice: str
    text: str = Field(min_length=1, max_length=20_000)
    language: Lang = "en"
    auto_tags: bool = False
    quality: Literal["auto", "best", "fast"] = "auto"
    speed: float = Field(1.0, ge=0.7, le=1.4)


@router.post("/agent/v1/speech")
def agent_speech(body: SpeechIn, key: dict = Key):
    _need(key, "speak")
    voice = _voice(key, body.voice)
    text = tags.suggest(body.text, body.language) if body.auto_tags else body.text
    if not re.search(r"\w", tags.strip_tags(text)):
        raise HTTPException(422, "The text has no words to say.")
    return _submit(key, "speech", voice_id=str(voice["id"]), text=text, language=body.language, quality=body.quality,
                   speed=body.speed) | {"warnings": synth.warnings_for(text, body.language)}


def _take_file(path: str, folder: Path) -> tuple[Path, dict]:
    """Copy a file from this computer into Kural, if it is really audio or video."""
    source = Path(path).expanduser()
    if not source.is_absolute():
        raise HTTPException(422, "Give the full path of the file, starting from the top of the disk.")
    if not source.is_file():
        raise HTTPException(404, f"There is no file at {path} on the computer Kural runs on.")
    info = media.probe(source)
    folder.mkdir(parents=True)
    suffix = source.suffix.lower()
    copy = folder / f"source{suffix if re.fullmatch(r'[.][a-z0-9]{1,5}', suffix) else ''}"
    shutil.copyfile(source, copy)
    if not info["duration"]:
        info["duration"] = len(media.read_audio(copy, sr=8000)) / 8000
    return copy, info | {"filename": source.name}


class TranscriptIn(BaseModel):
    path: str
    language: Lang = "en"
    expressions: bool = False


@router.post("/agent/v1/transcripts")
def agent_transcript(body: TranscriptIn, key: dict = Key):
    _need(key, "transcribe")
    path, info = _take_file(body.path, DIRS["transcripts"] / uuid.uuid4().hex)
    return _submit(key, "transcript", path=str(path), filename=info["filename"], language=body.language,
                   kind=info["kind"], duration=info["duration"], expressions=body.expressions)


class Line(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str = Field(max_length=5000)


class DubIn(BaseModel):
    path: str
    voice: str
    lines: list[Line] | None = None
    language: Lang = "en"
    keep_background: bool = True


@router.post("/agent/v1/dubs")
def agent_dub(body: DubIn, key: dict = Key):
    _need(key, "dub")
    voice = _voice(key, body.voice)
    did = str(uuid.uuid4())
    path, info = _take_file(body.path, DIRS["dubs"] / did)
    lines = [line.model_dump() for line in body.lines] if body.lines else None
    db.insert("dubs", id=did, filename=info["filename"], media_path=str(path), kind=info["kind"],
              duration=info["duration"], language=body.language, segments=lines)
    return _submit(key, "dub", dub_id=did, voice_id=str(voice["id"]), mode="script" if lines else "performance",
                   keep_background=body.keep_background, language=body.language, quality="auto", segments=lines)


@router.get("/agent/v1/jobs/{id}")
def agent_job(id: uuid.UUID, request: Request, wait: float = 0, key: dict = Key):
    """The state of a job. With `wait`, answer as soon as it ends or after that many seconds (at most 25)."""
    until = time.monotonic() + min(max(wait, 0), 25)
    while True:
        job = db.one("SELECT * FROM jobs WHERE id = %s AND params->>'key_id' = %s", id, str(key["id"]))
        if not job:
            raise HTTPException(404, "This key has no job with that id.")
        if job["status"] not in ("queued", "running") or time.monotonic() >= until:
            break
        time.sleep(0.4)
    out = {"job_id": str(id), "status": job["status"], "progress": round(job["progress"], 2), "stage": job["stage"]}
    if job["error"]:
        out["error"] = job["error"]
    if job["status"] == "done":
        out |= _result(job, f"http://127.0.0.1:{request.url.port}")
    return out


def _result(job: dict, base: str) -> dict:
    r = job["result"]
    if job["kind"] == "speech":
        g = db.one("SELECT * FROM generations WHERE id = %s", r["generation_id"])
        if g:
            return {"voice": g["voice_name"], "seconds": round(g["duration"], 1), "text": g["text"],
                    "file": g["audio_path"], "link": base + link("speech", str(g["id"]))}
    elif job["kind"] == "transcript":
        t = db.one("SELECT * FROM transcripts WHERE id = %s", r["transcript_id"])
        if t:
            return {"text": "\n".join(s["text"] for s in t["segments"]), "lines": t["segments"]}
    elif job["kind"] == "dub":
        t = db.one("SELECT * FROM dub_takes WHERE id = %s", r["take_id"])
        if t:
            return {"voice": t["voice_name"], "file": t["output_path"], "mp3": t["audio_path"],
                    "link": base + link("take", str(t["id"]))}
    return {"note": "The result has been deleted in Kural."}


# --- links that open a result in a browser, for one day ---------------------------------------------

def _sign(kind: str, id_: str, until: int) -> str:
    return hmac.new(_link_secret, f"{kind}/{id_}/{until}".encode(), "sha256").hexdigest()[:32]


def link(kind: str, id_: str) -> str:
    until = int(time.time()) + LINK_HOURS * 3600
    return f"/agent/files/{kind}/{id_}?until={until}&sign={_sign(kind, id_, until)}"


@router.get("/agent/files/{kind}/{id}")
def linked_file(kind: Literal["speech", "take"], id: uuid.UUID, until: int, sign: str):
    from fastapi.responses import FileResponse
    if until < time.time() or not hmac.compare_digest(sign, _sign(kind, str(id), until)):
        raise HTTPException(403, "This link has expired. Ask for the result again.")
    row = db.one("SELECT audio_path AS p FROM generations WHERE id = %s" if kind == "speech"
                 else "SELECT output_path AS p FROM dub_takes WHERE id = %s", id)
    if not row or not Path(row["p"]).exists():
        raise HTTPException(404, "This result has been deleted in Kural.")
    return FileResponse(row["p"])
