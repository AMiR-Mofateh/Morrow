"""Logging and crash reporting."""
from __future__ import annotations

import faulthandler
import logging
import logging.handlers
import sys
import threading
from pathlib import Path

_fault_file = None


def setup(logs_dir: Path, debug: bool = False) -> None:
    logs_dir.mkdir(parents=True, exist_ok=True)
    root = logging.getLogger()
    root.setLevel(logging.DEBUG if debug else logging.INFO)
    for h in list(root.handlers):
        root.removeHandler(h)
    handler = logging.handlers.RotatingFileHandler(logs_dir / "morrow.log", maxBytes=1_000_000, backupCount=3,
                                                   encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)-7s %(name)s: %(message)s"))
    root.addHandler(handler)
    if sys.stderr is not None and not getattr(sys, "frozen", False):
        console = logging.StreamHandler(sys.stderr)
        console.setLevel(logging.WARNING)
        console.setFormatter(logging.Formatter("%(levelname)s %(name)s: %(message)s"))
        root.addHandler(console)

    global _fault_file
    try:
        _fault_file = open(logs_dir / "crash.log", "a", encoding="utf-8")
        faulthandler.enable(_fault_file)
    except OSError:
        pass


def install_excepthook(on_error) -> None:
    """Route uncaught exceptions (including in Qt slots and threads) to the log and ``on_error``."""
    log = logging.getLogger("morrow")

    def hook(exc_type, exc, tb):
        if issubclass(exc_type, KeyboardInterrupt):
            sys.__excepthook__(exc_type, exc, tb)
            return
        log.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
        try:
            on_error(exc)
        except Exception:
            log.exception("Error handler failed")

    sys.excepthook = hook

    def thread_hook(args):
        log.critical("Unhandled exception in thread %s", args.thread.name if args.thread else "?",
                     exc_info=(args.exc_type, args.exc_value, args.exc_traceback))

    threading.excepthook = thread_hook
