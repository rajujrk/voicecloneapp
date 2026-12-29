"""A one-at-a-time job queue. Speech models use the whole machine, so jobs never overlap."""
import logging
import queue
import threading
import time

from . import db
from .media import MediaError

log = logging.getLogger(__name__)
_queue: "queue.Queue[str]" = queue.Queue()
_handlers: dict = {}
_cancelled: set[str] = set()


class Cancelled(Exception):
    pass


class Job:
    def __init__(self, row: dict):
        self.id = str(row["id"])
        self.params = row["params"]
        self._last = 0.0

    def progress(self, fraction: float, stage: str | None = None) -> None:
        """Report progress. Also the point where a cancelled job stops."""
        if self.id in _cancelled:
            raise Cancelled
        now = time.monotonic()
        if stage is None and now - self._last < 0.3:
            return
        self._last = now
        db.query("UPDATE jobs SET progress = %s, stage = coalesce(%s, stage) WHERE id = %s",
                 min(max(fraction, 0), 1), stage, self.id)


def handler(kind: str):
    def register(fn):
        _handlers[kind] = fn
        return fn
    return register


def submit(kind: str, /, **params) -> dict:
    row = db.insert("jobs", kind=kind, params=params)
    _queue.put(str(row["id"]))
    return row


def cancel(job_id: str) -> None:
    _cancelled.add(job_id)
    db.query("UPDATE jobs SET status = 'cancelled', finished_at = now() WHERE id = %s AND status = 'queued'", job_id)


def _run(job_id: str) -> None:
    row = db.one("UPDATE jobs SET status = 'running', stage = 'Starting' "
                 "WHERE id = %s AND status = 'queued' RETURNING *", job_id)
    if not row:
        return
    status, result, error = "done", None, None
    try:
        result = _handlers[row["kind"]](Job(row))
    except Cancelled:
        status = "cancelled"
    except MediaError as e:
        status, error = "failed", str(e)
    except Exception as e:
        log.exception("job %s (%s) failed", job_id, row["kind"])
        status, error = "failed", _explain(e)
    _cancelled.discard(job_id)
    db.query("UPDATE jobs SET status = %s, result = %s, error = %s, progress = CASE WHEN %s = 'done' THEN 1 ELSE progress END, "
             "finished_at = now() WHERE id = %s", status, result, error, status, job_id)


def _explain(e: Exception) -> str:
    text = str(e)
    if any(k in type(e).__name__ for k in ("Connection", "LocalEntryNotFound", "HfHub", "ConnectError", "Timeout")):
        return "A speech model could not be downloaded. Check the internet connection and try again."
    if "out of memory" in text.lower() or isinstance(e, MemoryError):
        return "The computer ran out of memory. Close other apps, or choose the Fast English voice or a smaller transcription model in Settings."
    return f"Something went wrong: {text[:300] or type(e).__name__}. The log has the details."


def _loop() -> None:
    while True:
        try:
            _run(_queue.get())
        except Exception:
            log.exception("job loop")


def start() -> None:
    db.query("UPDATE jobs SET status = 'failed', error = 'Kural was closed before this finished.', finished_at = now() "
             "WHERE status IN ('queued', 'running')")
    threading.Thread(target=_loop, name="jobs", daemon=True).start()
