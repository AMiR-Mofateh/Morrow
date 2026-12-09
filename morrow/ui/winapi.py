"""Small Windows integrations via ctypes/winreg (all no-ops elsewhere)."""
from __future__ import annotations

import ctypes
import logging
import os
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)
IS_WINDOWS = sys.platform == "win32"

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "Morrow"
MUTEX_NAME = "Morrow.SingleInstance.Mutex"
APP_USER_MODEL_ID = "Morrow.Desktop"

_mutex_handle = None


def _colorref(hex_color: str) -> int:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return r | (g << 8) | (b << 16)


def set_app_user_model_id(app_id: str = APP_USER_MODEL_ID) -> None:
    if not IS_WINDOWS:
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
    except Exception:  # pragma: no cover - best effort
        log.debug("AppUserModelID not set", exc_info=True)


def create_instance_mutex() -> None:
    """Named mutex so the installer can detect a running Morrow (Inno Setup AppMutex)."""
    global _mutex_handle
    if not IS_WINDOWS or _mutex_handle is not None:
        return
    try:
        kernel32 = ctypes.windll.kernel32
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        _mutex_handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    except Exception:  # pragma: no cover
        log.debug("Mutex not created", exc_info=True)


def _dwm_set(hwnd: int, attribute: int, value: int) -> bool:
    try:
        v = ctypes.c_int(value)
        res = ctypes.windll.dwmapi.DwmSetWindowAttribute(ctypes.c_void_p(hwnd), ctypes.c_uint(attribute),
                                                         ctypes.byref(v), ctypes.sizeof(v))
        return res == 0
    except Exception:
        return False


def style_title_bar(hwnd: int, caption: str, border: str, text: str = "#ECEEF3") -> None:
    """Dark title bar (Win10 2004+) and matching caption colours (Win11)."""
    if not IS_WINDOWS or not hwnd:
        return
    if not _dwm_set(hwnd, 20, 1):
        _dwm_set(hwnd, 19, 1)
    _dwm_set(hwnd, 35, _colorref(caption))
    _dwm_set(hwnd, 34, _colorref(border))
    _dwm_set(hwnd, 36, _colorref(text))


def round_popup(hwnd: int, border: str) -> None:
    """Native rounded corners + border for popups on Windows 11 (ignored on Windows 10)."""
    if not IS_WINDOWS or not hwnd:
        return
    _dwm_set(hwnd, 33, 3)
    _dwm_set(hwnd, 34, _colorref(border))


# ---------------------------------------------------------------------------- autostart
def autostart_command(exe: Path) -> str:
    return f'"{exe}" --minimized'


def autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            value, _ = winreg.QueryValueEx(key, RUN_VALUE)
            return bool(value)
    except OSError:
        return False


def set_autostart(enabled: bool, exe: Path) -> None:
    if not IS_WINDOWS:
        return
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, autostart_command(exe))
        else:
            try:
                winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass


# ---------------------------------------------------------------------------- shell
def reveal_in_explorer(path: Path) -> None:
    path = Path(path)
    try:
        if IS_WINDOWS:
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                os.startfile(str(path))  # noqa: S606 - opening a folder the user asked for
    except OSError:
        log.exception("Could not open %s", path)


def play_sound(path: Path) -> None:
    if not IS_WINDOWS or not Path(path).exists():
        return
    try:
        import winsound
        winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
    except Exception:
        log.debug("Sound playback failed", exc_info=True)
