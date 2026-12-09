"""Launcher used for development (`python run_morrow.py`) and as the PyInstaller entry point."""
import time

_T0 = time.perf_counter()

import sys  # noqa: E402

from morrow.app import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main(t0=_T0))
