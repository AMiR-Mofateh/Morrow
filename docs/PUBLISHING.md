# Publishing checklist

Morrow 1.0.0 is built and tested. To ship it to other people:

## 1. Build

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build.ps1
```

This runs the tests, builds the app, runs the end-to-end smoke test against the built executable and produces
`dist\installer\Morrow-Setup-1.0.0.exe` plus a `.sha256` file.

To release a new version: bump `__version__` in `morrow/__init__.py` (and `pyproject.toml`), add a
`CHANGELOG.md` entry, then build. Never change the installer's `AppId` — it is what makes upgrades work.

## 2. Sign the installer (strongly recommended)

Unsigned installers trigger SmartScreen warnings ("Windows protected your PC"). Options:

- **Azure Trusted Signing** — low-cost, cloud-based signing for individuals and organisations.
- **OV/EV code-signing certificate** from a certificate authority (EV builds SmartScreen reputation fastest).

Sign `dist\Morrow\Morrow.exe` before running the installer step, and the final setup `.exe` afterwards, e.g.:

```powershell
signtool sign /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 /a dist\installer\Morrow-Setup-1.0.0.exe
```

(Inno Setup can also sign automatically with a `SignTool=` directive.)

## 3. Publish on GitHub

The repository is **private**. When you decide to make it public:

1. Settings → General → Danger zone → *Change repository visibility*.
2. Create a release: tag `v1.0.0`, title "Morrow 1.0.0", paste the changelog entry, attach
   `Morrow-Setup-1.0.0.exe` and its `.sha256`. Installers belong in Releases, not in the repository.
3. Set the social preview image to `branding/social-preview.png` (Settings → General → Social preview).

## 4. Optional: winget

After a public release, a winget manifest can be submitted to `microsoft/winget-pkgs` so users can run
`winget install Morrow`. The installer already supports silent install (`/VERYSILENT`), per-user scope and
in-place upgrades.

## 5. Licensing note

Morrow bundles Qt/PySide6 under the LGPL v3 (dynamically linked, replaceable DLLs) — keep
`THIRD-PARTY-NOTICES.txt` in the installation (the installer does this). Choose the license for Morrow's own code
before making the repository public; it is currently "all rights reserved".
