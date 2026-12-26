"""Build every app-icon file from sound_workshop/assets/logo.svg.

Usage: .venv/bin/python scripts/make_icons.py
Writes, next to the SVG: icon-<size>.png for the window and dock, icon.ico for
Windows and, on macOS, icon.icns. Run it again whenever logo.svg changes; the
SVG is the only file to edit. Rendering uses Qt, so nothing extra is needed.
"""
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QByteArray, QBuffer, Qt  # noqa: E402
from PySide6.QtGui import QGuiApplication, QImage, QPainter  # noqa: E402
from PySide6.QtSvg import QSvgRenderer  # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent / "sound_workshop" / "assets"
SIZES = [16, 32, 48, 64, 128, 256, 512, 1024]
ICO_SIZES = [16, 32, 48, 64, 128, 256]


def render(svg: Path, size: int) -> bytes:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(Qt.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.Antialiasing)
    painter.setRenderHint(QPainter.SmoothPixmapTransform)
    QSvgRenderer(str(svg)).render(painter)
    painter.end()
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QBuffer.WriteOnly)
    image.save(buffer, "PNG")
    return bytes(data)


def write_ico(path: Path, pngs: dict[int, bytes]) -> None:
    """An .ico is a small directory followed by the images; PNG entries are allowed."""
    entries, blobs, offset = [], [], 6 + 16 * len(pngs)
    for size, data in sorted(pngs.items()):
        side = 0 if size >= 256 else size  # 0 means 256 in the ICO directory
        entries.append(struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(data), offset))
        blobs.append(data)
        offset += len(data)
    path.write_bytes(struct.pack("<HHH", 0, 1, len(pngs)) + b"".join(entries) + b"".join(blobs))


def write_icns(path: Path, pngs: dict[int, bytes]) -> bool:
    if not shutil.which("iconutil"):
        return False
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "icon.iconset"
        iconset.mkdir()
        for points in (16, 32, 128, 256, 512):
            (iconset / f"icon_{points}x{points}.png").write_bytes(pngs[points])
            (iconset / f"icon_{points}x{points}@2x.png").write_bytes(pngs[points * 2])
        done = subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(path)], capture_output=True)
    return done.returncode == 0


def main() -> int:
    app = QGuiApplication(sys.argv)  # noqa: F841 - Qt needs an application object to render
    svg = ASSETS / "logo.svg"
    pngs = {size: render(svg, size) for size in SIZES}
    for size, data in pngs.items():
        (ASSETS / f"icon-{size}.png").write_bytes(data)
    write_ico(ASSETS / "icon.ico", {s: pngs[s] for s in ICO_SIZES})
    icns = write_icns(ASSETS / "icon.icns", pngs)
    print(f"wrote {len(pngs)} PNGs, icon.ico" + (", icon.icns" if icns else " (icon.icns skipped: needs macOS iconutil)"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
