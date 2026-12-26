"""Look: a light instrument faceplate with one dark measurement screen in it.

The screen (waveform, time ruler, playhead) is the only bold element; everything
around it is flat and quiet. Colour carries meaning: each sound type has one
colour, and it is the same on the library row, the chip and the trace.
"""
from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QElapsedTimer, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QStyle, QStyledItemDelegate, QWidget

from . import engine, i18n
from .i18n import tr

ASSETS = Path(__file__).resolve().parent / "assets"

FACE = "#E3E5E0"      # faceplate
PANEL = "#F4F5F1"     # raised surfaces, inputs
LINE = "#C5C9C2"      # hairlines
INK = "#1D2326"       # text, primary button
MUTED = "#5E676A"     # secondary text
SCREEN = "#16262A"    # the screen
GRID = "#2A3F44"
OK, WARN, BAD = "#167A54", "#9A5B00", "#B3261E"

# type -> (colour on the light face, trace colour on the screen)
TYPE_COLOR = {
    "sfx": ("#D9482B", "#FF8A5C"),
    "music": ("#2F6FDE", "#7DB0FF"),
    "voice": ("#178A5E", "#57DBA6"),
    "code": ("#7B4BC9", "#C6A2FF"),
    "import": ("#55626A", "#C9D6DB"),
}
UI_FONT = "Avenir Next"
HEAD_FONT = "Avenir Next Condensed"
NUM_FONT = "DIN Alternate"
ITEM_ROLE = Qt.UserRole + 1


def type_color(kind_of: str, on_screen: bool = False) -> QColor:
    return QColor(TYPE_COLOR.get(kind_of, (INK, "#E3E5E0"))[1 if on_screen else 0])


def _style() -> str:
    a = ASSETS.as_posix()
    return f"""
* {{ font-family: "{UI_FONT}"; font-size: 13px; color: {INK}; }}
QMainWindow, QWidget {{ background: {FACE}; }}
QToolTip {{ background: {INK}; color: {PANEL}; border: none; padding: 4px 6px; }}
QSplitter::handle {{ background: {LINE}; width: 1px; }}

QLabel#title {{ font-family: "{HEAD_FONT}"; font-size: 24px; font-weight: 600; }}
QLabel#section {{ font-family: "{HEAD_FONT}"; font-size: 17px; font-weight: 600; }}
QLabel#sub {{ font-weight: 600; }}
QLabel#muted, QLabel#skill {{ color: {MUTED}; font-size: 12px; }}
QLabel#skillMissing {{ color: {WARN}; font-size: 12px; }}
QLabel#chip {{ font-size: 12px; font-weight: 600; padding: 2px 8px; border-radius: 9px; }}
QLabel#brand {{ font-family: "{HEAD_FONT}"; font-size: 17px; font-weight: 600; }}
QLabel#value {{ font-family: "{NUM_FONT}"; font-size: 13px; color: {MUTED}; }}
QLabel#emptyTitle {{ font-family: "{HEAD_FONT}"; font-size: 26px; font-weight: 600; }}

QTabWidget::pane {{ border: none; border-top: 1px solid {LINE}; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{ background: transparent; color: {MUTED}; padding: 7px 11px; margin-right: 2px;
               border: none; border-bottom: 3px solid transparent; font-weight: 500; }}
QTabBar::tab:hover {{ color: {INK}; }}
QTabBar::tab:selected {{ color: {INK}; border-bottom: 3px solid {INK}; font-weight: 600; }}

QPlainTextEdit, QLineEdit, QComboBox, QSpinBox, QDoubleSpinBox, QTableWidget, QListWidget {{
    background: {PANEL}; border: 1px solid {LINE}; border-radius: 4px; padding: 4px 6px;
    selection-background-color: {INK}; selection-color: {PANEL}; }}
QPlainTextEdit:focus, QLineEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus,
QTableWidget:focus, QListWidget:focus {{ border: 1px solid {INK}; }}
QPlainTextEdit#code {{ font-family: Menlo; font-size: 12px; }}
QListWidget {{ padding: 4px; outline: none; }}
QListWidget::item {{ border: none; }}

QComboBox {{ padding-right: 22px; }}
QComboBox::drop-down {{ border: none; width: 22px; }}
QComboBox::down-arrow {{ image: url({a}/down.svg); width: 12px; height: 12px; }}
QComboBox QAbstractItemView {{ background: {PANEL}; border: 1px solid {INK}; outline: none;
    selection-background-color: {INK}; selection-color: {PANEL}; }}
QSpinBox::up-button, QDoubleSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::down-button {{
    border: none; width: 18px; background: transparent; }}
QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {{ image: url({a}/up.svg); width: 10px; height: 10px; }}
QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {{ image: url({a}/down.svg); width: 10px; height: 10px; }}

QTableWidget {{ gridline-color: {LINE}; padding: 0; }}
QTableWidget::item {{ padding: 2px 4px; }}
QTableWidget QComboBox {{ border: none; border-radius: 0; background: transparent; }}
QHeaderView::section {{ background: {FACE}; color: {MUTED}; border: none;
    border-bottom: 1px solid {LINE}; padding: 5px 6px; font-size: 12px; }}
QTableCornerButton::section {{ background: {FACE}; border: none; }}

QPushButton {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 4px; padding: 6px 12px; }}
QPushButton:hover {{ border-color: {INK}; }}
QPushButton:pressed {{ background: {LINE}; }}
QPushButton:focus {{ border: 1px solid {INK}; }}
QPushButton:disabled {{ color: #9BA3A3; border-color: {LINE}; }}
QPushButton#primary {{ background: {INK}; color: {PANEL}; border: 1px solid {INK}; font-weight: 600;
    padding: 9px 14px; }}
QPushButton#primary:hover {{ background: #2E383C; }}
QPushButton#primary:focus {{ border: 1px solid {PANEL}; }}
QPushButton#primary:disabled {{ background: #9BA3A3; border-color: #9BA3A3; color: {PANEL}; }}
QPushButton#link {{ background: transparent; border: none; color: {MUTED}; padding: 2px 4px;
    text-decoration: underline; }}
QPushButton#link:hover {{ color: {INK}; }}
QPushButton#example {{ text-align: left; padding: 8px 12px; }}

QCheckBox {{ spacing: 7px; }}
QCheckBox::indicator {{ width: 15px; height: 15px; border: 1px solid {MUTED}; border-radius: 3px;
    background: {PANEL}; }}
QCheckBox::indicator:checked {{ background: {INK}; border-color: {INK}; image: url({a}/check.svg); }}

QSlider::groove:horizontal {{ height: 4px; background: {LINE}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {INK}; border-radius: 2px; }}
QSlider::handle:horizontal {{ background: {PANEL}; border: 2px solid {INK}; width: 12px; height: 12px;
    margin: -6px 0; border-radius: 8px; }}
QSlider::handle:horizontal:hover {{ background: {INK}; }}

QProgressBar {{ border: none; background: {LINE}; max-height: 3px; border-radius: 1px; }}
QProgressBar::chunk {{ background: {INK}; }}

QScrollBar:vertical {{ background: transparent; width: 10px; margin: 0; }}
QScrollBar::handle:vertical {{ background: {LINE}; border-radius: 4px; min-height: 28px; margin: 1px; }}
QScrollBar::handle:vertical:hover {{ background: {MUTED}; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 0; }}
QScrollBar::handle:horizontal {{ background: {LINE}; border-radius: 4px; min-width: 28px; margin: 1px; }}
QScrollBar::handle:horizontal:hover {{ background: {MUTED}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
    background: transparent; border: none; width: 0; height: 0; }}
QScrollArea {{ border: none; }}
"""


ICON_SIZES = (16, 32, 48, 64, 128, 256, 512, 1024)


def app_icon() -> QIcon:
    """The app icon at every size the OS may ask for (title bar, taskbar, dock, switcher).

    The PNGs are built from assets/logo.svg by scripts/make_icons.py.
    """
    icon = QIcon()
    for size in ICON_SIZES:
        path = ASSETS / f"icon-{size}.png"
        if path.is_file():
            icon.addFile(str(path), QSize(size, size))
    return icon


def logo_pixmap(size: int, ratio: float = 2.0) -> QPixmap:
    """The logo for use inside the window, sharp on high-density screens."""
    pixmap = app_icon().pixmap(QSize(int(size * ratio), int(size * ratio)))
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def identify_process() -> None:
    """Tell the OS this is Sound Workshop, not "Python", before any window exists.

    Windows groups taskbar buttons by an application id and shows the icon of the
    program that owns it; without our own id the window would sit under Python's
    icon. macOS takes the dock icon from QApplication.setWindowIcon, set in apply().
    """
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("sound-workshop.app")
        except (AttributeError, OSError):
            pass


def apply(app: QApplication) -> None:
    """Fusion plus our own palette, so it looks the same when the OS is in dark mode."""
    app.setStyle("Fusion")
    pal = QPalette()
    for role, color in [(QPalette.Window, FACE), (QPalette.Base, PANEL), (QPalette.AlternateBase, FACE),
                        (QPalette.Text, INK), (QPalette.WindowText, INK), (QPalette.ButtonText, INK),
                        (QPalette.Button, PANEL), (QPalette.Highlight, INK),
                        (QPalette.HighlightedText, PANEL), (QPalette.PlaceholderText, "#8A9293"),
                        (QPalette.ToolTipBase, INK), (QPalette.ToolTipText, PANEL)]:
        pal.setColor(role, QColor(color))
    app.setPalette(pal)
    app.setFont(QFont(UI_FONT, 13))
    app.setStyleSheet(_style())
    app.setWindowIcon(app_icon())  # title bar and taskbar on Windows and Linux, the dock on macOS


def chip_style(kind_of: str) -> str:
    c = type_color(kind_of)
    return f"color: {c.name()}; background: rgba({c.red()}, {c.green()}, {c.blue()}, 0.13);"


class Screen(QWidget):
    """The screen: waveform, time ruler and playhead. Clicking it plays."""
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(170)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Click to play or stop (or press Space)"))
        self.audio = None
        self.color = QColor("#E3E5E0")
        self.left = self.right = ""
        self.message = tr("No audio yet")
        self._peaks = None
        self._play_ms = 0.0
        self._loop = False
        self._clock = QElapsedTimer()
        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._advance)

    def set_audio(self, audio, kind_of: str = "", left: str = "", right: str = ""):
        self.audio, self._peaks = audio, None
        self.color = type_color(kind_of, on_screen=True)
        self.left, self.right = left, right
        self.update()

    def start(self, loop: bool):
        if self.audio is None or len(self.audio) == 0:
            return
        self._play_ms, self._loop = len(self.audio) / engine.SR * 1000.0, loop
        self._clock.start()
        self._timer.start()

    def stop(self):
        self._timer.stop()
        self.update()

    def _advance(self):
        if not self._loop and self._clock.elapsed() >= self._play_ms:
            self.stop()
        self.update()

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rect().contains(event.position().toPoint()):
            self.clicked.emit()

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_Space, Qt.Key_Return, Qt.Key_Enter):
            self.clicked.emit()
        else:
            super().keyPressEvent(event)

    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(box, 8, 8)
        p.fillPath(path, QColor(SCREEN))
        if self.hasFocus():
            p.setPen(QPen(QColor(INK), 2))
            p.drawPath(path)
        p.setClipPath(path)

        pad, top, bottom = 14, 34, 24
        w, h = self.width() - 2 * pad, self.height() - top - bottom
        mid = top + h / 2
        num = QFont(NUM_FONT, 11)
        if self.audio is None or len(self.audio) == 0 or w <= 0 or h <= 0:
            p.setPen(QColor("#6F868B"))
            p.setFont(QFont(UI_FONT, 13))
            p.drawText(self.rect(), Qt.AlignCenter, self.message)
            return

        seconds = len(self.audio) / engine.SR
        step = next((s for s in (0.05, 0.1, 0.25, 0.5, 1, 2, 5, 10, 30) if seconds / s <= 9), 60)
        p.setFont(num)
        t = 0.0
        while t <= seconds + 1e-9:  # zaman cetveli
            x = pad + t / seconds * w
            p.setPen(QPen(QColor(GRID), 1))
            p.drawLine(int(x), top, int(x), top + h)
            p.setPen(QColor("#6F868B"))
            p.drawText(QRectF(x - 30, top + h + 4, 60, 16), Qt.AlignHCenter | Qt.AlignTop,
                       f"{t:g}" if i18n.language() == "en" else f"{t:g}".replace(".", ","))
            t += step
        p.setPen(QPen(QColor(GRID), 1))
        p.drawLine(pad, int(mid), pad + w, int(mid))

        if self._peaks is None or len(self._peaks) != w:
            self._peaks = engine.peaks(self.audio, w)
        p.setPen(QPen(self.color, 1))
        half = h / 2 - 2
        for i, (lo, hi) in enumerate(self._peaks):
            p.drawLine(pad + i, int(mid - hi * half), pad + i, int(mid - lo * half) + 1)

        p.setFont(QFont(NUM_FONT, 13))
        p.setPen(QColor("#DDE6E4"))
        p.drawText(QRectF(pad, 9, w, 20), Qt.AlignLeft | Qt.AlignVCenter, self.left)
        p.setPen(QColor("#8FA4A8"))
        p.drawText(QRectF(pad, 9, w, 20), Qt.AlignRight | Qt.AlignVCenter, self.right)

        if self._timer.isActive() and self._play_ms > 0:
            frac = self._clock.elapsed() / self._play_ms
            frac = frac % 1.0 if self._loop else min(frac, 1.0)
            x = pad + frac * w
            p.setPen(QPen(QColor("#F4F5F1"), 1.5))
            p.drawLine(int(x), top - 4, int(x), top + h + 4)


class SoundDelegate(QStyledItemDelegate):
    """A library row: type colour bar, name, length; type and takes underneath."""
    HEIGHT = 54

    def __init__(self, type_label, kind_label, parent=None):
        super().__init__(parent)
        self.type_label, self.kind_label = type_label, kind_label

    def sizeHint(self, option, index):
        return QSize(120, self.HEIGHT)

    def paint(self, p, option, index):
        item = index.data(ITEM_ROLE) or {}
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(option.rect).adjusted(1, 2, -1, -2)
        selected = bool(option.state & QStyle.State_Selected)
        if selected:
            p.setBrush(QColor(INK))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 5, 5)
        elif option.state & QStyle.State_MouseOver:
            p.setBrush(QColor(FACE))
            p.setPen(Qt.NoPen)
            p.drawRoundedRect(r, 5, 5)
        kind_of = item.get("type", "")
        p.setBrush(type_color(kind_of, on_screen=selected))
        p.setPen(Qt.NoPen)
        p.drawRoundedRect(QRectF(r.left() + 7, r.top() + 9, 4, r.height() - 18), 2, 2)

        fg, soft = (QColor(PANEL), QColor("#AEB9B9")) if selected else (QColor(INK), QColor(MUTED))
        x, right = r.left() + 20, r.right() - 10
        dur = i18n.seconds(item.get("duration", 0))
        num = QFont(NUM_FONT)
        num.setPixelSize(13)
        p.setFont(num)
        dur_w = p.fontMetrics().horizontalAdvance(dur)
        p.setPen(soft)
        p.drawText(QRectF(right - dur_w, r.top() + 7, dur_w, 18), Qt.AlignRight | Qt.AlignVCenter, dur)

        name_font = QFont(UI_FONT)
        name_font.setPixelSize(14)
        name_font.setWeight(QFont.DemiBold)
        p.setFont(name_font)
        p.setPen(fg)
        space = right - dur_w - 10 - x
        p.drawText(QRectF(x, r.top() + 7, space, 18), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(str(item.get("name", "")), Qt.ElideRight, int(space)))

        bits = [tr(self.type_label.get(kind_of, kind_of))]
        kind = self.kind_label.get(str((item.get("recipe") or {}).get("kind", "")), "")
        if kind:
            bits.append(tr(kind))
        takes = len(item.get("files") or [])
        if takes > 1:
            bits.append(tr("{n} takes", n=takes))
        small = QFont(UI_FONT)
        small.setPixelSize(12)
        p.setFont(small)
        p.setPen(soft)
        group = str(item.get("group", ""))
        group_w = p.fontMetrics().horizontalAdvance(group) if group else 0
        if group:
            p.drawText(QRectF(right - group_w, r.top() + 27, group_w, 16),
                       Qt.AlignRight | Qt.AlignVCenter, group)
        space = right - group_w - 10 - x
        p.drawText(QRectF(x, r.top() + 27, space, 16), Qt.AlignLeft | Qt.AlignVCenter,
                   p.fontMetrics().elidedText(", ".join(bits), Qt.ElideRight, int(space)))
        p.restore()
