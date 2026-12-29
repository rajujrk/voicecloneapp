"""HTTP API used by the desktop window. Listens on this computer only."""
import json
import re
import shutil
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from pydantic import BaseModel, Field

import kural_mcp

from . import agents, config, db, hardware, jobs, media, sing, stt, synth, tags, tasks, voices  # noqa: F401 (tasks registers jobs)
from .config import DIRS, LANGUAGES
from .scripts import SCRIPTS

Lang = Literal["en", "fr", "de", "it", "ko", "ta", "zh"]
Quality = Literal["auto", "best", "fast"] | None


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.start()
    shutil.rmtree(DIRS["drafts"], ignore_errors=True)
    DIRS["drafts"].mkdir()
    jobs.start()
    async with mcp.session_manager.run():
        yield
    db.stop()


# Tools call back into this same backend, with the key the agent sent
mcp = kural_mcp.build(lambda: f"http://127.0.0.1:{config.port}",
                      lambda ctx: (ctx.headers or {}).get("authorization", "").partition(" ")[2])
mcp_app = mcp.streamable_http_app(stateless_http=True)

app = FastAPI(title="Kural", version="1.0.0", lifespan=lifespan, docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def only_this_computer(request: Request, call_next):
    """Refuse web pages that try to reach the app: wrong host, wrong origin, or missing app key."""
    local = re.compile(r"^(https?://)?(127\.0\.0\.1|localhost)(:\d+)?$")
    if not local.match(request.headers.get("host", "")):
        return JSONResponse({"detail": "Not allowed"}, 403)
    origin = request.headers.get("origin")
    if origin and not local.match(origin):
        return JSONResponse({"detail": "Not allowed"}, 403)
    if config.TOKEN and request.url.path.startswith("/api") and request.headers.get("x-kural-token") != config.TOKEN:
        return JSONResponse({"detail": "Not allowed"}, 401)
    if request.url.path.rstrip("/") == "/mcp":
        try:
            await run_in_threadpool(agents.authenticate, request)
        except HTTPException as e:
            return JSONResponse({"detail": e.detail}, e.status_code)
    return await call_next(request)


@app.exception_handler(media.MediaError)
async def media_error(_: Request, e: media.MediaError):
    return JSONResponse({"detail": str(e)}, 422)


# --- helpers -----------------------------------------------------------------------------------

def find(table: str, id_: uuid.UUID) -> dict:
    row = db.one(f"SELECT * FROM {table} WHERE id = %s", id_)
    if not row:
        raise HTTPException(404, "It no longer exists. It may have been deleted.")
    return row


def public(row: dict | None) -> dict | None:
    """File locations stay on the server; the UI asks for files by id."""
    if row is None:
        return None
    return {k: v for k, v in row.items() if not k.endswith("_path")} | (
        {"has_sample": bool(row["sample_path"])} if "sample_path" in row else {})


def save_upload(file: UploadFile, folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "").suffix.lower()
    path = folder / f"source{suffix if re.fullmatch(r'[.][a-z0-9]{1,5}', suffix) else ''}"
    with path.open("wb") as out:
        shutil.copyfileobj(file.file, out, 1024 * 1024)
    return path


def accept_media(file: UploadFile, folder: Path) -> tuple[Path, dict]:
    path = save_upload(file, folder)
    try:
        info = media.probe(path)
        if not info["duration"]:
            info["duration"] = len(media.read_audio(path, sr=8000)) / 8000
        return path, info
    except media.MediaError:
        shutil.rmtree(folder, ignore_errors=True)
        raise


def send(path: str, name: str | None = None) -> FileResponse:
    """Stream for playback, or as a download when a name is given."""
    if not Path(path).exists():
        raise HTTPException(404, "The file is missing from the Kural data folder.")
    return FileResponse(path, filename=name)


def safe_name(text: str, fallback: str) -> str:
    return re.sub(r"[^\w\- ]+", "", text).strip()[:60].strip() or fallback


# --- general -----------------------------------------------------------------------------------

@app.get("/api/health")
def health():
    return {"app": "kural", "ok": True}


@app.get("/api/info")
def info():
    from . import engine
    return {
        "languages": LANGUAGES,
        "tags": {k: tags.tags_for(k) for k in LANGUAGES},
        "scripts": SCRIPTS,
        "settings": db.settings(),
        "device": engine.device(),
        "chosen": hardware.choices(),
        "data_dir": str(config.DATA_DIR),
        "database": "Your own server (DATABASE_URL)" if config.DATABASE_URL else "Built-in PostgreSQL",
    }


class SettingsIn(BaseModel):
    device: Literal["auto", "cpu", "mps", "cuda"] | None = None
    stt_model: Literal["auto", "small", "medium", "large-v3-turbo", "large-v3"] | None = None
    english_quality: Literal["auto", "best", "fast"] | None = None


@app.put("/api/settings")
def put_settings(body: SettingsIn):
    before = db.settings()
    after = db.save_settings(body.model_dump(exclude_none=True))
    if before["device"] != after["device"]:
        jobs.submit("unload")
    return after


@app.get("/api/recent")
def recent():
    rows = db.query("""
        SELECT 'speech' AS kind, id, left(text, 140) AS title, voice_name, language, duration, created_at FROM generations
        UNION ALL SELECT 'transcript', id, filename, NULL, language, duration, created_at FROM transcripts
        UNION ALL SELECT 'dub', d.id, d.filename,
            (SELECT voice_name FROM dub_takes t WHERE t.dub_id = d.id ORDER BY number DESC LIMIT 1),
            d.language, d.duration, d.created_at FROM dubs d
        UNION ALL SELECT 'song', s.id, s.filename,
            (SELECT voice_name FROM song_takes t WHERE t.song_id = s.id ORDER BY number DESC LIMIT 1),
            NULL, s.duration, s.created_at FROM songs s
        ORDER BY created_at DESC LIMIT 12""")
    for r in rows:
        if r["kind"] == "speech":
            r["title"] = tags.strip_tags(r["title"])
    return rows


@app.get("/api/jobs")
def list_jobs():
    """Active jobs, plus those that ended in the last few minutes so the UI can react to them."""
    return db.query("SELECT id, kind, status, progress, stage, params, result, error, created_at FROM jobs "
                    "WHERE kind <> 'unload' AND (status IN ('queued', 'running') "
                    "OR finished_at > now() - interval '2 minutes') ORDER BY created_at")


@app.post("/api/jobs/{id}/cancel")
def cancel_job(id: uuid.UUID):
    jobs.cancel(str(id))
    return {"ok": True}


# --- voices ------------------------------------------------------------------------------------

@app.get("/api/voices")
def list_voices():
    return [public(v) for v in db.query("SELECT * FROM voices ORDER BY created_at")]


@app.post("/api/voices/check")
def check_voice(file: UploadFile = File(...)):
    """Step one: look at a recording or upload and say whether it is good enough."""
    draft = uuid.uuid4().hex
    path, _ = accept_media(file, DIRS["drafts"] / draft)
    return {"draft_id": draft} | voices.analyse(path)


@app.get("/api/drafts/{draft}/audio")
def draft_audio(draft: str):
    return send(str(_draft(draft)))


def _draft(draft: str) -> Path:
    if not re.fullmatch(r"[0-9a-f]{32}", draft):
        raise HTTPException(404, "Unknown recording")
    found = list((DIRS["drafts"] / draft).glob("source*"))
    if not found:
        raise HTTPException(404, "This recording is no longer available. Record or upload it again.")
    return found[0]


class VoiceIn(BaseModel):
    draft_id: str
    name: str = Field(min_length=1, max_length=60)
    language: Lang = "en"
    source: Literal["recorded", "uploaded"]
    consent: bool


def _check_name(name: str, own_id: uuid.UUID | None = None) -> str:
    name = name.strip()
    if not name:
        raise HTTPException(422, "Give the voice a name.")
    if db.one("SELECT id FROM voices WHERE lower(name) = lower(%s) AND id IS DISTINCT FROM %s", name, own_id):
        raise HTTPException(409, f"You already have a voice called {name}. Choose another name.")
    return name


@app.post("/api/voices")
def create_voice(body: VoiceIn):
    if not body.consent:
        raise HTTPException(422, "Confirm that this is your voice, or that you have the speaker's permission.")
    name = _check_name(body.name)
    raw = _draft(body.draft_id)
    check = voices.analyse(raw)
    if not check["ok"]:
        raise HTTPException(422, check["issues"][0])
    vid = str(uuid.uuid4())
    folder = DIRS["voices"] / vid
    folder.mkdir()
    kept = Path(shutil.copy2(raw, folder / raw.name))
    ref = folder / "reference.wav"
    voices.build_reference(kept, ref)
    signature = check.pop("signature")
    row = db.insert("voices", id=vid, name=name, source=body.source, language=body.language, ref_path=str(ref),
                    raw_path=str(kept), duration=check["speech"], quality=check, signature=signature)
    shutil.rmtree(raw.parent, ignore_errors=True)
    jobs.submit("voice", voice_id=vid)
    return public(row)


class RenameIn(BaseModel):
    name: str = Field(min_length=1, max_length=60)


@app.patch("/api/voices/{id}")
def rename_voice(id: uuid.UUID, body: RenameIn):
    find("voices", id)
    return public(db.one("UPDATE voices SET name = %s WHERE id = %s RETURNING *", _check_name(body.name, id), id))


@app.delete("/api/voices/{id}")
def delete_voice(id: uuid.UUID):
    from . import engine
    find("voices", id)
    db.query("DELETE FROM voices WHERE id = %s", id)
    engine.forget_voice(str(id))
    shutil.rmtree(DIRS["voices"] / str(id), ignore_errors=True)
    return {"ok": True}


@app.get("/api/voices/{id}/{which}")
def voice_audio(id: uuid.UUID, which: Literal["sample", "original"]):
    v = find("voices", id)
    path = v["sample_path"] if which == "sample" else v["raw_path"]
    if not path:
        raise HTTPException(404, "The sample is not ready yet.")
    return send(path)


# --- text to speech ----------------------------------------------------------------------------

class SpeechIn(BaseModel):
    voice_id: uuid.UUID
    text: str = Field(min_length=1, max_length=50_000)
    language: Lang = "en"
    quality: Quality = None
    speed: float = Field(1.0, ge=0.7, le=1.4)
    auto_tags: bool = False
    tag_amount: float = Field(0.5, ge=0, le=1)


class TagsIn(BaseModel):
    text: str = Field(min_length=1, max_length=50_000)
    language: Lang = "en"
    amount: float = Field(0.5, ge=0, le=1)


@app.post("/api/tags/suggest")
def suggest_tags(body: TagsIn):
    return {"text": tags.suggest(body.text, body.language, body.amount)}


@app.post("/api/speech")
def create_speech(body: SpeechIn):
    find("voices", body.voice_id)
    text = tags.suggest(body.text, body.language, body.tag_amount) if body.auto_tags else body.text
    if not re.search(r"\w", tags.strip_tags(text)):
        raise HTTPException(422, "Write something for the voice to say.")
    job = jobs.submit("speech", voice_id=str(body.voice_id), text=text, language=body.language,
                      quality=body.quality, speed=body.speed)
    return {"job": job, "text": text, "warnings": synth.warnings_for(text, body.language)}


@app.get("/api/speech")
def list_speech():
    return [public(r) for r in db.query("SELECT * FROM generations ORDER BY created_at DESC LIMIT 100")]


@app.get("/api/speech/{id}/audio")
def speech_audio(id: uuid.UUID, download: bool = False):
    g = find("generations", id)
    title = safe_name(" ".join(tags.strip_tags(g["text"]).split()[:6]), "speech")
    return send(g["audio_path"], f"{g['voice_name']} - {title}.mp3" if download else None)


@app.delete("/api/speech/{id}")
def delete_speech(id: uuid.UUID):
    g = find("generations", id)
    db.query("DELETE FROM generations WHERE id = %s", id)
    Path(g["audio_path"]).unlink(missing_ok=True)
    return {"ok": True}


# --- speech to text ----------------------------------------------------------------------------

@app.post("/api/transcripts")
def create_transcript(file: UploadFile = File(...), language: Lang = Form("en"), expressions: bool = Form(True)):
    path, meta = accept_media(file, DIRS["transcripts"] / uuid.uuid4().hex)
    return jobs.submit("transcript", path=str(path), filename=file.filename or "recording",
                       language=language, kind=meta["kind"], duration=meta["duration"], expressions=expressions)


@app.get("/api/transcripts")
def list_transcripts():
    return db.query("SELECT id, filename, kind, language, duration, created_at FROM transcripts "
                    "ORDER BY created_at DESC LIMIT 100")


@app.get("/api/transcripts/{id}")
def get_transcript(id: uuid.UUID):
    return public(find("transcripts", id))


class Segment(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(ge=0)
    text: str = Field(max_length=5000)


class SegmentsIn(BaseModel):
    segments: list[Segment]


@app.put("/api/transcripts/{id}")
def edit_transcript(id: uuid.UUID, body: SegmentsIn):
    find("transcripts", id)
    db.query("UPDATE transcripts SET segments = %s WHERE id = %s", [s.model_dump() for s in body.segments], id)
    return {"ok": True}


@app.get("/api/transcripts/{id}/media")
def transcript_media(id: uuid.UUID):
    return send(find("transcripts", id)["media_path"])


@app.get("/api/transcripts/{id}/export")
def export_transcript(id: uuid.UUID, format: Literal["txt", "srt", "vtt"] = "txt", with_tags: bool = False):
    from urllib.parse import quote
    t = find("transcripts", id)
    name = f"{Path(t['filename']).stem}.{format}"
    return Response(stt.export(t["segments"], format, with_tags), media_type="text/plain; charset=utf-8",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name)}"})


@app.delete("/api/transcripts/{id}")
def delete_transcript(id: uuid.UUID):
    t = find("transcripts", id)
    db.query("DELETE FROM transcripts WHERE id = %s", id)
    shutil.rmtree(Path(t["media_path"]).parent, ignore_errors=True)
    return {"ok": True}


# --- dubbing -----------------------------------------------------------------------------------

@app.post("/api/dubs")
def create_dub(file: UploadFile = File(...)):
    did = str(uuid.uuid4())
    path, meta = accept_media(file, DIRS["dubs"] / did)
    row = db.insert("dubs", id=did, filename=file.filename or "recording", media_path=str(path),
                    kind=meta["kind"], duration=meta["duration"])
    return public(row) | {"takes": []}


@app.get("/api/dubs")
def list_dubs():
    return db.query("SELECT id, filename, kind, duration, created_at, "
                    "(SELECT count(*) FROM dub_takes t WHERE t.dub_id = dubs.id) AS takes "
                    "FROM dubs ORDER BY created_at DESC LIMIT 100")


@app.get("/api/dubs/{id}")
def get_dub(id: uuid.UUID):
    takes = db.query("SELECT * FROM dub_takes WHERE dub_id = %s ORDER BY number DESC", id)
    return public(find("dubs", id)) | {"takes": [public(t) for t in takes]}


@app.get("/api/dubs/{id}/media")
def dub_media(id: uuid.UUID):
    return send(find("dubs", id)["media_path"])


class ScriptIn(BaseModel):
    language: Lang = "en"


@app.post("/api/dubs/{id}/script")
def make_script(id: uuid.UUID, body: ScriptIn):
    find("dubs", id)
    return jobs.submit("dub_script", dub_id=str(id), language=body.language)


@app.put("/api/dubs/{id}/script")
def edit_script(id: uuid.UUID, body: SegmentsIn):
    find("dubs", id)
    db.query("UPDATE dubs SET segments = %s WHERE id = %s", [s.model_dump() for s in body.segments], id)
    return {"ok": True}


class TakeIn(BaseModel):
    voice_id: uuid.UUID
    mode: Literal["performance", "script"] = "performance"
    keep_background: bool = True
    language: Lang = "en"
    quality: Quality = None
    segments: list[Segment] | None = None
    base_take_id: uuid.UUID | None = None
    redo: list[int] | None = None


@app.post("/api/dubs/{id}/takes")
def create_take(id: uuid.UUID, body: TakeIn):
    find("dubs", id)
    find("voices", body.voice_id)
    if body.mode == "script" and not body.segments:
        raise HTTPException(422, "Create the script first, then dub it.")
    if body.segments:
        db.query("UPDATE dubs SET segments = %s WHERE id = %s", [s.model_dump() for s in body.segments], id)
    return jobs.submit("dub", dub_id=str(id), **json.loads(body.model_dump_json()))


@app.get("/api/takes/{id}/{which}")
def take_file(id: uuid.UUID, which: Literal["media", "mp3"], download: bool = False):
    t = find("dub_takes", id)
    d = find("dubs", t["dub_id"])
    path = Path(t["output_path"] if which == "media" else t["audio_path"])
    name = f"{Path(d['filename']).stem} - {t['voice_name']} take {t['number']}{path.suffix}"
    return send(str(path), name if download else None)


@app.delete("/api/takes/{id}")
def delete_take(id: uuid.UUID):
    t = find("dub_takes", id)
    db.query("DELETE FROM dub_takes WHERE id = %s", id)
    shutil.rmtree(Path(t["audio_path"]).parent, ignore_errors=True)
    return {"ok": True}


@app.delete("/api/dubs/{id}")
def delete_dub(id: uuid.UUID):
    find("dubs", id)
    db.query("DELETE FROM dubs WHERE id = %s", id)
    shutil.rmtree(DIRS["dubs"] / str(id), ignore_errors=True)
    return {"ok": True}


# --- songs -------------------------------------------------------------------------------------

@app.post("/api/songs")
def create_song(file: UploadFile = File(...)):
    sid = str(uuid.uuid4())
    path, meta = accept_media(file, DIRS["songs"] / sid)
    if meta["duration"] > 20 * 60:
        shutil.rmtree(path.parent, ignore_errors=True)
        raise HTTPException(422, "This is longer than 20 minutes. Upload one song at a time.")
    db.insert("songs", id=sid, filename=file.filename or "song", media_path=str(path), duration=meta["duration"])
    return {"id": sid, "job": jobs.submit("split", song_id=sid)}


@app.get("/api/songs")
def list_songs():
    return db.query("SELECT id, filename, duration, created_at, vocals_path IS NOT NULL AS ready, "
                    "(SELECT count(*) FROM song_takes t WHERE t.song_id = songs.id) AS takes "
                    "FROM songs ORDER BY created_at DESC LIMIT 100")


@app.get("/api/songs/{id}")
def get_song(id: uuid.UUID):
    s = find("songs", id)
    takes = db.query("SELECT * FROM song_takes WHERE song_id = %s ORDER BY number DESC", id)
    return public(s) | {"ready": bool(s["vocals_path"]), "takes": [public(t) for t in takes]}


@app.post("/api/songs/{id}/split")
def split_again(id: uuid.UUID):
    find("songs", id)
    return jobs.submit("split", song_id=str(id))


def _song_parts(id: uuid.UUID, take: uuid.UUID | None) -> tuple[dict, Path, Path, str]:
    """The song, its vocal (original, or of a take), its music, and a name for whoever sings."""
    s = find("songs", id)
    if not s["vocals_path"]:
        raise HTTPException(409, "Wait until the song has been split.")
    if take is None:
        return s, Path(s["vocals_path"]), Path(s["music_path"]), "original"
    t = find("song_takes", take)
    if t["song_id"] != id:
        raise HTTPException(404, "That take belongs to another song.")
    return s, Path(t["vocals_path"]), Path(s["music_path"]), f"{t['voice_name']} take {t['number']}"


@app.get("/api/songs/{id}/part/{part}")
def song_part(id: uuid.UUID, part: Literal["vocals", "music"], take: uuid.UUID | None = None):
    _, vocals, music, _ = _song_parts(id, take)
    return send(str(vocals if part == "vocals" else music))


@app.get("/api/songs/{id}/export")
def export_song(id: uuid.UUID, part: Literal["song", "vocals", "music"], take: uuid.UUID | None = None,
                vocal_level: float = Query(1, ge=0, le=2), music_level: float = Query(1, ge=0, le=2),
                format: Literal["mp3", "wav"] = "mp3"):
    s, vocals, music, who = _song_parts(id, take)
    if part == "song":
        x = sing.mix(vocals, music, vocal_level, music_level)
    else:
        x = sing.mix(vocals if part == "vocals" else None, music if part == "music" else None, 1, 1)
    path = Path(s["media_path"]).parent / f"export-{uuid.uuid4().hex}.{format}"
    (media.write_mp3 if format == "mp3" else media.write_wav)(path, x, sing.STEREO)
    label = {"song": who, "vocals": f"vocals {who}", "music": "music"}[part]
    return FileResponse(path, filename=f"{Path(s['filename']).stem} - {label}.{format}",
                        background=BackgroundTask(path.unlink, missing_ok=True))


class SingIn(BaseModel):
    voice_id: uuid.UUID
    shift: int | None = Field(None, ge=-2, le=2)  # octaves; None chooses


@app.post("/api/songs/{id}/takes")
def create_song_take(id: uuid.UUID, body: SingIn):
    _song_parts(id, None)
    find("voices", body.voice_id)
    return jobs.submit("sing", song_id=str(id), voice_id=str(body.voice_id), shift=body.shift)


@app.delete("/api/song-takes/{id}")
def delete_song_take(id: uuid.UUID):
    t = find("song_takes", id)
    db.query("DELETE FROM song_takes WHERE id = %s", id)
    Path(t["vocals_path"]).unlink(missing_ok=True)
    return {"ok": True}


@app.delete("/api/songs/{id}")
def delete_song(id: uuid.UUID):
    find("songs", id)
    db.query("DELETE FROM songs WHERE id = %s", id)
    shutil.rmtree(DIRS["songs"] / str(id), ignore_errors=True)
    return {"ok": True}


app.include_router(agents.router)
app.router.routes.extend(mcp_app.routes)


@app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
def unknown(path: str):
    raise HTTPException(404, "Unknown address")


if config.STATIC_DIR.exists():
    app.mount("/", StaticFiles(directory=config.STATIC_DIR, html=True), name="ui")
