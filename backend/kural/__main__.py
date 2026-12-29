"""Start the backend: python -m kural [--port 8765] [--parent-pipe]"""
import argparse
import logging
import os
import sys
import threading

from . import config


def main() -> None:
    ap = argparse.ArgumentParser(prog="kural")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--parent-pipe", action="store_true",
                    help="stop when stdin closes, so the backend never outlives the window")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(config.DATA_DIR / "kural.log", mode="w", encoding="utf-8")])
    logging.getLogger("httpx").setLevel(logging.WARNING)

    config.port = args.port
    port_file = config.ROOT / ".tools" / "port"  # tells the MCP bridge where to find the app
    port_file.parent.mkdir(exist_ok=True)
    port_file.write_text(str(args.port))

    import uvicorn
    from .api import app
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=args.port, log_level="warning",
                                           timeout_graceful_shutdown=2))
    if args.parent_pipe:
        def watch():
            sys.stdin.buffer.read()
            server.should_exit = True
        threading.Thread(target=watch, daemon=True).start()
    server.run()
    os._exit(0)  # a model may still be busy in the job thread; the database is already closed


if __name__ == "__main__":
    main()
