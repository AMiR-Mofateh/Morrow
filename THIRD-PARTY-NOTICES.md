# Third-party notices

Morrow is built on the following open-source components. Each is distributed under its own license.

| Component | Use in Morrow | License |
|---|---|---|
| [Qt 6](https://www.qt.io) (QtCore, QtGui, QtWidgets, QtNetwork) | User interface toolkit | GNU LGPL v3 |
| [Qt for Python / PySide6 & Shiboken6](https://doc.qt.io/qtforpython-6/) | Python bindings for Qt | GNU LGPL v3 |
| [Python](https://www.python.org) | Runtime | Python Software Foundation License |
| [SQLite](https://sqlite.org) | Local database | Public domain |
| [PyInstaller](https://pyinstaller.org) bootloader | Windows executable | GPL v2 with a special exception allowing distribution of bundled apps |
| [Inno Setup](https://jrsoftware.org/isinfo.php) | Installer | Inno Setup License (installers built with it may be distributed freely) |

## Qt and PySide6 (LGPL v3)

Morrow uses Qt and PySide6 as **unmodified, dynamically loaded libraries**. They are shipped as separate
files in the application's `_internal` folder (for example `Qt6Core.dll`, `Qt6Gui.dll`, `Qt6Widgets.dll`,
`QtCore.pyd`), so you can replace them with your own compatible builds.

The source code for Qt is available at <https://code.qt.io> and for PySide6 at
<https://code.qt.io/cgit/pyside/pyside-setup.git>. The full text of the GNU Lesser General Public License v3
is available at <https://www.gnu.org/licenses/lgpl-3.0.html>.

## Python

Python is Copyright © 2001 Python Software Foundation; All Rights Reserved. Licensed under the PSF License
Agreement: <https://docs.python.org/3/license.html>.
