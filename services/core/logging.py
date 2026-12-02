import logging
import sys


def setup_logging(level: str = "INFO") -> None:
    # Windows konsolunda Türkçe karakterler için
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8")
            except Exception:  # noqa: BLE001
                pass
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    for noisy in ("httpx", "httpx2", "httpcore", "websockets", "urllib3", "aiosqlite", "huggingface_hub", "filelock"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
