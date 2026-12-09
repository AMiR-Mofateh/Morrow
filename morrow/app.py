"""Application entry point."""
from __future__ import annotations

import argparse
import getpass
import hashlib
import logging
import sys
import time

from . import APP_NAME, __version__, log as logsetup, paths

log = logging.getLogger("morrow")


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="Morrow", description="Morrow — focus, tasks, habits and goals.")
    parser.add_argument("--data-dir", help="Use a different folder for Morrow's data.")
    parser.add_argument("--minimized", action="store_true", help="Start in the system tray.")
    parser.add_argument("--debug", action="store_true", help="Verbose logging.")
    parser.add_argument("--quit", action="store_true",
                        help="Ask a running Morrow to save its state and quit (used by the installer).")
    parser.add_argument("--smoke-test", metavar="REPORT.json",
                        help="Run an automated end-to-end check of the UI and write a JSON report.")
    parser.add_argument("--version", action="version", version=f"Morrow {__version__}")
    args, _unknown = parser.parse_known_args(argv)
    return args


def _instance_key() -> str:
    seed = f"{getpass.getuser()}|{paths.data_dir()}".lower()
    return "Morrow-" + hashlib.sha1(seed.encode("utf-8")).hexdigest()[:16]


class SingleInstance:
    """One Morrow per user and data folder; a second launch focuses the first window."""

    def __init__(self, key: str):
        from PySide6.QtNetwork import QLocalServer, QLocalSocket
        self._server_cls, self._socket_cls = QLocalServer, QLocalSocket
        self.key = key
        self.server = None

    def notify_existing(self, message: bytes = b"activate") -> bool:
        sock = self._socket_cls()
        sock.connectToServer(self.key)
        if not sock.waitForConnected(400):
            return False
        sock.write(message)
        sock.flush()
        sock.waitForBytesWritten(400)
        if message == b"quit":
            sock.waitForDisconnected(8000)  # the running app closes the socket as it exits
        sock.disconnectFromServer()
        return True

    def listen(self, on_activate, on_quit=None) -> None:
        server = self._server_cls()
        server.setSocketOptions(self._server_cls.SocketOption.UserAccessOption)
        if not server.listen(self.key):
            self._server_cls.removeServer(self.key)
            server.listen(self.key)

        def on_message(conn):
            data = bytes(conn.readAll())
            if data.strip() == b"quit" and on_quit is not None:
                on_quit()
            else:
                on_activate()

        def on_conn():
            while server.hasPendingConnections():
                conn = server.nextPendingConnection()
                conn.readyRead.connect(lambda c=conn: on_message(c))
                conn.disconnected.connect(conn.deleteLater)

        server.newConnection.connect(on_conn)
        self.server = server


def main(argv: list[str] | None = None, t0: float | None = None) -> int:
    t0 = t0 if t0 is not None else time.perf_counter()
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    paths.init_data_dir(args.data_dir)
    logsetup.setup(paths.logs_dir(), args.debug)
    log.info("Starting %s %s (Python %s)", APP_NAME, __version__, sys.version.split()[0])

    from PySide6.QtCore import Qt, QTimer
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtWidgets import QApplication, QMessageBox

    from .ui import winapi
    winapi.set_app_user_model_id()
    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv[:1])
    app.setApplicationName(APP_NAME)
    app.setApplicationDisplayName(APP_NAME)
    app.setOrganizationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setQuitOnLastWindowClosed(False)

    instance = SingleInstance(_instance_key())
    if args.quit:
        found = instance.notify_existing(b"quit")
        log.info("Quit requested; running instance %s", "closed" if found else "not found")
        return 0
    if instance.notify_existing():
        log.info("Another instance is running; asked it to come to the front.")
        return 0
    winapi.create_instance_mutex()

    from .core.db import DatabaseError, open_with_recovery
    from .core.settings import Settings
    from .core.store import Store
    from .ui import icons, theme
    from .ui.context import AppContext
    from .ui.main_window import MainWindow

    qss_dir = paths.cache_dir() / "qss"
    if not (qss_dir / "check-white@2x.png").exists():
        icons.write_stylesheet_assets(qss_dir)

    try:
        db, recovery_message = open_with_recovery(paths.db_path(), paths.backups_dir())
    except (DatabaseError, OSError) as exc:
        log.critical("Cannot open data file: %s", exc)
        QMessageBox.critical(None, "Morrow can't start", f"Morrow couldn't open its data.\n\n{exc}\n\n"
                             f"Data folder: {paths.data_dir()}")
        return 2

    store = Store(db)
    settings = Settings(store)
    theme.set_reduce_motion(settings["reduce_motion"])
    theme.apply(app, settings["accent"], str(qss_dir))
    ctx = AppContext(db, store, settings)
    window = MainWindow(ctx, recovery_message, t0)
    instance.listen(window.bring_to_front, window.quit_app)

    def on_error(exc):
        ctx.toast("Something went wrong — the details were saved to the log.")

    logsetup.install_excepthook(on_error)

    if not args.minimized:
        window.show()
    if args.smoke_test:
        from .ui import smoke
        QTimer.singleShot(300, lambda: smoke.run(window, args.smoke_test))

    code = app.exec()
    try:
        db.close()
    except Exception:
        log.exception("Error closing database")
    log.info("Exited with code %s", code)
    return code
