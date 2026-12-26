"""Build "Sound Workshop.app" so macOS treats the window as an app of its own.

Usage: .venv/bin/python scripts/build_macos_app.py [--install]

Run from a terminal, the window belongs to "Python": that is the name in the
menu bar and the icon in the Dock, the app switcher and Mission Control. macOS
takes all of that from the bundle the running program lives in, so the fix is a
bundle of our own. This script writes one next to the project:

    Sound Workshop.app/Contents/Info.plist            name, identifier, icon
    Sound Workshop.app/Contents/Resources/icon.icns
    Sound Workshop.app/Contents/MacOS/Sound Workshop  a small launcher script
    Sound Workshop.app/Contents/MacOS/python          a copy of the interpreter binary

The launcher starts the copied interpreter with this project's virtual
environment. Because that binary sits inside the bundle, the process is "Sound
Workshop" to the system. The bundle points at this folder and this Python, so it
is built per machine and is not part of the repository; rebuild it if the
project moves or Python is upgraded. `--install` also copies it to ~/Applications.
"""
import os
import plistlib
import shutil
import stat
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import sound_workshop  # noqa: E402

NAME = "Sound Workshop"
IDENTIFIER = "io.github.muraterennar.sound-workshop"


def interpreter_binary() -> Path:
    """The real interpreter program, not a launcher that would hand over to Python.app."""
    framework = Path(sys.base_prefix) / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    return framework if framework.is_file() else Path(os.path.realpath(sys._base_executable))


def build(destination: Path) -> Path:
    if sys.platform != "darwin":
        raise SystemExit("This builds a macOS app bundle; run it on a Mac.")
    venv_python = ROOT / ".venv" / "bin" / "python"
    if not venv_python.exists():
        raise SystemExit(f"Expected the project's virtual environment at {venv_python}")
    app = destination / f"{NAME}.app"
    if app.exists():
        shutil.rmtree(app)
    macos, resources = app / "Contents" / "MacOS", app / "Contents" / "Resources"
    macos.mkdir(parents=True)
    resources.mkdir()
    shutil.copyfile(ROOT / "sound_workshop" / "assets" / "icon.icns", resources / "icon.icns")
    shutil.copy2(interpreter_binary(), macos / "python")

    # PYTHONEXECUTABLE (macOS only) makes the interpreter behave as the virtual
    # environment's python: its packages load and sys.executable points there, so
    # everything the app derives from it (the MCP command, the sandbox) is unchanged.
    launcher = macos / NAME
    launcher.write_text(f"""#!/bin/sh
ROOT={_sh(str(ROOT))}
cd "$ROOT" || exit 1
export PYTHONEXECUTABLE="$ROOT/.venv/bin/python"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin"
exec "$(dirname "$0")/python" -m sound_workshop "$@"
""", encoding="utf-8")
    launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

    with open(app / "Contents" / "Info.plist", "wb") as handle:
        plistlib.dump({
            "CFBundleName": NAME, "CFBundleDisplayName": NAME, "CFBundleIdentifier": IDENTIFIER,
            "CFBundleExecutable": NAME, "CFBundleIconFile": "icon", "CFBundlePackageType": "APPL",
            "CFBundleShortVersionString": sound_workshop.__version__, "CFBundleVersion": sound_workshop.__version__,
            "CFBundleInfoDictionaryVersion": "6.0", "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True, "LSApplicationCategoryType": "public.app-category.music",
            "NSHumanReadableCopyright": "MIT License",
        }, handle)
    # Sign the bundle as a whole (ad hoc): the copied binary's signature names Python,
    # and a bundle whose parts disagree is refused on Apple silicon.
    subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(app)], capture_output=True)
    subprocess.run(["touch", str(app)])  # nudge Finder and the Dock to re-read the icon
    return app


def _sh(text: str) -> str:
    return "'" + text.replace("'", "'\\''") + "'"


def main() -> int:
    app = build(ROOT)
    print(f"Built {app}")
    if "--install" in sys.argv:
        target = Path.home() / "Applications"
        target.mkdir(exist_ok=True)
        installed = target / app.name
        if installed.exists():
            shutil.rmtree(installed)
        shutil.copytree(app, installed, symlinks=True)
        subprocess.run(["codesign", "--force", "--deep", "--sign", "-", str(installed)], capture_output=True)
        print(f"Installed {installed}")
    print("Open it from Finder, Spotlight or Launchpad, or with:  open -a 'Sound Workshop'")
    return 0


if __name__ == "__main__":
    sys.exit(main())
