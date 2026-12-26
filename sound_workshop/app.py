"""The Sound Workshop window: library, listening, editing, export and quick presets.

Sounds described in words are designed by whichever AI assistant is connected
through the MCP server; they land in the shared library and show up here. The
window itself needs no AI: it plays, edits and exports recipes, and can generate
starting points from built-in presets.
"""
from __future__ import annotations

import copy
import json
import random
import subprocess
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
    QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow,
    QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea, QSlider, QSpinBox, QSplitter,
    QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import __version__, engine, freecode, i18n, inbox, mcp_setup, presets, procs, runner, theme, tts, voice
from .i18n import N_, tr
from .library import Library

SETTINGS = ("sound-workshop", "sound-workshop")
TYPE_LABEL = {"sfx": N_("Effect"), "music": N_("Music"), "voice": N_("Voice"), "code": N_("Code"),
              "import": N_("Imported")}
KIND_LABEL = {"one-shot": N_("one-shot"), "set": N_("set"), "loop": N_("loop")}
LAYER_COLS = [("wave", N_("Wave")), ("start", N_("Start")), ("duration", N_("Length")),
              ("freq", N_("Frequency")), ("freq_end", N_("End freq.")), ("volume", N_("Level")),
              ("attack", N_("Attack")), ("decay", N_("Decay")), ("sustain", N_("Sustain")),
              ("release", N_("Release")), ("filter", N_("Filter")), ("cutoff", N_("Cutoff")),
              ("material", N_("Material")), ("ring", N_("Ring")), ("hardness", N_("Hardness"))]
LAYER_CHOICES = {"wave": list(engine.WAVES), "filter": ["none", "lowpass", "highpass", "bandpass"],
                 "material": ["", *engine.MATERIALS]}
LINE_COLS = [("speaker", N_("Speaker")), ("voice", N_("Read by")), ("text", N_("Text")), ("rate", N_("Rate")),
             ("pitch", N_("Pitch")), ("emotion", N_("Emotion")), ("intensity", N_("Intensity")),
             ("effect", N_("Effect")), ("pause_after", N_("Pause (s)"))]
EMOTION_LABEL = {"neutral": N_("Neutral"), "calm": N_("Calm"), "happy": N_("Happy"), "excited": N_("Excited"),
                 "sad": N_("Sad"), "angry": N_("Angry"), "scared": N_("Scared"), "tired": N_("Tired"),
                 "whisper": N_("Whisper")}
MUSIC_STYLES = {"chiptune": N_("Chiptune (8-bit)"), "ambient": N_("Ambient pad"), "drone": N_("Drone"),
                "lofi": N_("Lo-fi")}
VOICE_LANGUAGES = {"en": N_("English"), "tr": N_("Turkish"), "de": N_("German")}
EXAMPLES = [N_("Make a coin pickup sound: two rising notes, 8-bit."),
            N_("A wooden door creaking open in a small room."),
            N_("A calm, slightly eerie loop for a night shift."),
            N_("Read my game and make the sounds it is missing.")]


def render_audios(kind_of: str, recipe: dict, takes: int = 1) -> list:
    """Render every take of a library item."""
    if kind_of == "voice":
        return [voice.render_story(recipe)[0]]
    if kind_of == "code":
        return [freecode.run_code(str(recipe.get("code", "")), str(recipe.get("kind", "one-shot")),
                                  engine._num(recipe, "gain", 0.85))]
    base = int(engine._num(recipe, "seed", 0))
    return [engine.render(recipe if i == 0 else engine.vary(recipe, base + i * 101))
            for i in range(max(1, takes))]


class Worker(QThread):
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None):
        super().__init__(parent)
        self.fn = fn

    def run(self):
        try:
            self.done.emit(self.fn())
        except (mcp_setup.SetupError, engine.RecipeError, voice.VoiceError) as e:
            self.failed.emit(str(e))
        except Exception as e:  # unexpected: details to the terminal, a summary on screen
            traceback.print_exc()
            self.failed.emit(tr("Unexpected error ({kind}): {error}", kind=type(e).__name__, error=e))


def _combo(options, current=None) -> QComboBox:
    """A combo box over {key: English label} (or a list of keys): shows the
    translated label and keeps the key as item data, so logic never depends on
    the interface language."""
    box = QComboBox()
    items = options.items() if isinstance(options, dict) else [(o, o) for o in options]
    for key, label in items:
        box.addItem(tr(label), key)
    index = box.findData(current)
    if index >= 0:
        box.setCurrentIndex(index)
    return box


def _label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    return lab


class MainWindow(QMainWindow):
    language_requested = Signal(str)

    def __init__(self, library: Library | None = None):
        super().__init__()
        self.setWindowTitle(f"{tr('Sound Workshop')} {__version__}")
        self.setWindowIcon(theme.app_icon())
        self.resize(1400, 860)
        self.lib = library or Library()
        self.inbox = inbox.Inbox(self.lib.root)
        self.request_state: dict[str, str] = {}
        self.settings = QSettings(*SETTINGS)
        self.workers: set[Worker] = set()
        self.item: dict | None = None
        self.recipe: dict | None = None
        self.audios: list = []
        self.busy = False            # a generate job is running
        self.rendering = False
        self.render_pending = False
        self.loading = False         # swallow change signals while widgets are being filled
        self.effect = QSoundEffect(self)
        try:
            self.voices = voice.list_voices()
        except voice.VoiceError:
            self.voices = []

        self.render_timer = QTimer(self, singleShot=True, interval=250)
        self.render_timer.timeout.connect(lambda: self._render_now())
        self.known: dict[str, float] = {}
        self.watch = QTimer(self, interval=2000)  # pick up sounds an assistant made through MCP
        self.watch.timeout.connect(self._check_library)
        self.watch.timeout.connect(self._check_voices)  # and voices dropped into the voices folder
        self.voices_seen = None
        self.watch.start()

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_left_panel())
        split.addWidget(self._build_library_panel())
        split.addWidget(self._build_detail_panel())
        split.setSizes([370, 280, 750])
        split.setChildrenCollapsible(False)
        split.setStretchFactor(2, 1)  # extra width goes to the detail panel
        split.widget(0).setMaximumWidth(440)
        split.widget(1).setMaximumWidth(380)
        self.setCentralWidget(split)
        self.effect.playingChanged.connect(self._playing_changed)
        self._refresh_library()

    # ================================================================ left panel
    def _request_box(self, placeholder: str) -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setPlaceholderText(placeholder)
        box.setMinimumHeight(84)
        box.setTabChangesFocus(True)
        return box

    def _primary(self, text: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("primary")
        b.clicked.connect(slot)
        return b

    def _preset_button(self, text: str, slot, tip: str) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.clicked.connect(slot)
        self.job_buttons.append(b)
        return b

    def _tab(self, intro: str, box: QPlainTextEdit, form: QFormLayout, send, preset: QPushButton | None,
             extra: QWidget | None = None) -> QWidget:
        """Every tab works the same way: describe it for the assistant, optionally narrow
        it with the options, then either send it or (where there is one) make a preset."""
        ask = self._primary(tr("Send to assistant"), send)
        ask.setToolTip(tr("Your AI assistant designs it from your description and the options. ⌘↩ also sends."))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_label(intro, "muted", True))
        lay.addWidget(box, 1)
        lay.addLayout(form)
        if extra is not None:
            lay.addWidget(extra)
        lay.addWidget(ask)
        if preset is not None:
            lay.addWidget(preset)
        return w

    def _build_left_panel(self) -> QWidget:
        self.job_buttons: list[QPushButton] = []
        tabs = self.tabs = QTabWidget()

        # ---- effect
        form = QFormLayout()
        self.sfx_category = _combo({"": N_("Any"), **presets.CATEGORIES})
        self.sfx_style = _combo({"": N_("Any"), **presets.STYLES})
        self.sfx_kind = _combo({"": N_("Automatic"), "one-shot": N_("One-shot"),
                                "set": N_("Set (takes picked at random)"), "loop": N_("Loop")})
        self.sfx_duration = QDoubleSpinBox(minimum=0, maximum=30, singleStep=0.1, decimals=1)
        self.sfx_duration.setSpecialValueText(tr("Automatic"))
        self.sfx_duration.setSuffix(" " + tr("s"))
        self.sfx_takes = QSpinBox(minimum=1, maximum=6)
        self.sfx_text = self._request_box(
            tr("Describe the sound: material + action + space.\n"
               "E.g. a metal cash drawer sliding open, small shop, short ring"))
        for label, widget in [(tr("Category"), self.sfx_category), (tr("Style"), self.sfx_style),
                              (tr("Kind"), self.sfx_kind), (tr("Length"), self.sfx_duration),
                              (tr("Takes"), self.sfx_takes)]:
            form.addRow(label, widget)
        tabs.addTab(self._tab(
            tr("Describe the effect and send it to your assistant. The options are optional hints."),
            self.sfx_text, form, self._ask_sfx,
            self._preset_button(tr("Quick preset, no AI"), self._make_sfx,
                                tr("Makes a starting point on this Mac from the options alone, different each "
                                   "time. It does not read the description."))), tr("Effect"))

        # ---- music
        form = QFormLayout()
        self.mus_mood = _combo({"": N_("Any"), **presets.MOODS})
        self.mus_style = _combo({"": N_("Any"), **MUSIC_STYLES})
        self.mus_kind = _combo({"loop": N_("Loop"), "one-shot": N_("Short jingle (one-shot)")})
        self.mus_bars = _combo(["2", "4", "8", "16"], "4")
        self.mus_bpm = QSpinBox(minimum=0, maximum=240, singleStep=5)
        self.mus_bpm.setSpecialValueText(tr("Automatic"))
        self.mus_text = self._request_box(
            tr("Describe the music.\nE.g. night shift in an empty shop, slow and slightly eerie"))
        for label, widget in [(tr("Mood"), self.mus_mood), (tr("Style"), self.mus_style),
                              (tr("Kind"), self.mus_kind), (tr("Length (bars)"), self.mus_bars),
                              (tr("Tempo (BPM)"), self.mus_bpm)]:
            form.addRow(label, widget)
        tabs.addTab(self._tab(
            tr("Describe the music and send it to your assistant. The options are optional hints."),
            self.mus_text, form, self._ask_music,
            self._preset_button(tr("Quick preset, no AI"), self._make_music,
                                tr("Makes a small procedural tune on this Mac from the options alone: chords, "
                                   "bass, a wandering lead and drums."))), tr("Music"))

        # ---- speech
        form = QFormLayout()
        self.voc_lang = _combo(VOICE_LANGUAGES, i18n.language())
        self.voc_effect = _combo({"": N_("Any"), **{e: e for e in voice.EFFECTS}})
        self.voc_voice = QComboBox()
        self.voc_voice.setToolTip(tr("Which voice reads. With several speakers, this one is the first speaker and "
                                     "the others follow from the list."))
        self.voc_emotion = _combo({"": N_("Any"), **EMOTION_LABEL})
        self.voc_emotion.setToolTip(tr("How the lines are delivered. To give one line its own emotion, write it "
                                       "after the speaker: Cashier (angry): We are closing."))
        self.voc_text = self._request_box(
            tr("Describe the scene, or write the lines as Speaker: text.\n"
               "Cashier: We are closing.\nCustomer: I wanted one more thing."))
        self.voc_voices = _label("", "muted", True)
        self.voc_more = QPushButton(tr("Add or manage voices…"))
        self.voc_more.setObjectName("link")
        self.voc_more.setCursor(Qt.PointingHandCursor)
        self.voc_more.setToolTip(tr("Add more natural voices: free voice models that run on this Mac, or the "
                                    "better voices macOS offers."))
        self.voc_more.clicked.connect(self._voices_dialog)
        voices_box = QWidget()
        vbox = QVBoxLayout(voices_box)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(2)
        vbox.addWidget(self.voc_voices)
        vbox.addWidget(self.voc_more, 0, Qt.AlignLeft)
        self.voc_lang.currentIndexChanged.connect(self._show_voices)
        form.addRow(tr("Language"), self.voc_lang)
        form.addRow(tr("Read by"), self.voc_voice)
        form.addRow(tr("Emotion"), self.voc_emotion)
        form.addRow(tr("Effect"), self.voc_effect)
        tabs.addTab(self._tab(
            tr("Describe a scene and your assistant writes and casts it, or write the lines yourself. "
               "Speech uses the Mac's built-in voices."),
            self.voc_text, form, self._ask_voice,
            self._preset_button(tr("Read my lines as written, no AI"), self._make_voice,
                                tr("Reads the lines exactly as typed. Each speaker gets their own voice or pitch.")),
            voices_box), tr("Voice"))
        self._show_voices()

        # ---- a whole game
        form = QFormLayout()
        self.game_dir = QLineEdit(self.settings.value("game_dir", ""))
        self.game_dir.setPlaceholderText(tr("Your game's project folder"))
        pick = QPushButton(tr("Choose…"))
        pick.clicked.connect(self._pick_game)
        row = QHBoxLayout()
        row.addWidget(self.game_dir, 1)
        row.addWidget(pick)
        self.game_max = QSpinBox(minimum=3, maximum=40, value=12)
        self.game_text = self._request_box(
            tr("Optional notes.\nE.g. only the customer and till interactions; no ambience"))
        form.addRow(tr("Project"), row)
        form.addRow(tr("At most"), self.game_max)
        tabs.addTab(self._tab(
            tr("Your assistant reads the game's code, lists the moments that need a sound and makes them all. "
               "It only reads the project; delete what you do not like and export the rest."),
            self.game_text, form, self._ask_game, None), tr("Game"))

        tabs.addTab(self._build_connect_tab(), tr("Connect"))
        self.connect_tab = tabs.count() - 1
        send = QShortcut(QKeySequence("Ctrl+Return"), self)
        send.activated.connect(self._send_current)

        # ---- shared by every tab: who gets the request, and what happened to it
        delivery = {"listen": N_("A listening assistant picks it up")}
        if runner.claude_command():
            delivery["claude"] = N_("Run Claude Code now")
        delivery["custom"] = N_("Run my own command now")
        self.ask_delivery = _combo(delivery, self.settings.value("delivery", "claude" if "claude" in delivery
                                                                 else "listen"))
        self.ask_delivery.currentIndexChanged.connect(self._delivery_changed)
        self.ask_command = QLineEdit(self.settings.value("command", ""))
        self.ask_command.setPlaceholderText("my-agent --prompt {prompt}")
        self.ask_command.setToolTip(tr("The command that starts your assistant. {prompt} is replaced by the "
                                       "request; the assistant must have this MCP server connected."))
        self.ask_hint = _label("", "muted", True)
        self.requests = QListWidget()
        self.requests.setFixedHeight(74)
        self.requests.setSelectionMode(QAbstractItemView.NoSelection)
        self.requests.setFocusPolicy(Qt.NoFocus)
        self.requests.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.requests.setTextElideMode(Qt.ElideRight)
        clear = QPushButton(tr("Clear finished"))
        clear.setObjectName("link")
        clear.setCursor(Qt.PointingHandCursor)
        clear.clicked.connect(self._clear_requests)

        self.language_box = QComboBox()
        for code, name in i18n.LANGUAGES.items():
            self.language_box.addItem(name, code)
        self.language_box.setCurrentIndex(self.language_box.findData(i18n.language()))
        self.language_box.currentIndexChanged.connect(self._language_changed)
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.status = _label(tr("Ready."), wrap=True)
        self.status.setMinimumHeight(34)
        self.status.setAlignment(Qt.AlignTop | Qt.AlignLeft)

        logo = QLabel()
        logo.setPixmap(theme.logo_pixmap(24))
        brand = QHBoxLayout()
        brand.setSpacing(8)
        brand.addWidget(logo)
        brand.addWidget(_label(tr("Sound Workshop"), "brand"))
        brand.addStretch(1)
        brand.addWidget(_label(__version__, "muted"))

        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.addLayout(brand)
        lay.addWidget(tabs, 1)
        arow = QHBoxLayout()
        arow.addWidget(_label(tr("Assistant"), "sub"))
        arow.addWidget(self.ask_delivery, 1)
        lay.addLayout(arow)
        lay.addWidget(self.ask_command)
        lay.addWidget(self.ask_hint)
        rrow = QHBoxLayout()
        rrow.addWidget(_label(tr("Requests"), "sub"))
        rrow.addStretch(1)
        rrow.addWidget(clear)
        lay.addLayout(rrow)
        lay.addWidget(self.requests)
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        row = QHBoxLayout()
        row.addWidget(QLabel(tr("Language")))
        row.addWidget(self.language_box, 1)
        lay.addLayout(row)
        self._delivery_changed()
        self._refresh_requests(announce=False)
        return panel

    def _language_changed(self):
        code = self.language_box.currentData()
        if code == i18n.language():
            return
        if self.busy or self.rendering or self.workers:  # rebuilding the window would cut a running job short
            self.language_box.blockSignals(True)
            self.language_box.setCurrentIndex(self.language_box.findData(i18n.language()))
            self.language_box.blockSignals(False)
            return self._status(tr("Wait for the current job to finish, then switch language."), True)
        self.language_requested.emit(code)

    def _pick_game(self):
        folder = QFileDialog.getExistingDirectory(self, tr("Your game's project folder"),
                                                  self.game_dir.text() or str(Path.home()))
        if folder:
            self.game_dir.setText(folder)
            self.settings.setValue("game_dir", folder)

    # ---- asking the connected assistant
    def _delivery_changed(self):
        mode = self.ask_delivery.currentData()
        self.settings.setValue("delivery", mode)
        self.ask_command.setVisible(mode == "custom")
        self.ask_hint.setText({
            "listen": tr("Works with any assistant. Tell it once: “listen for Sound Workshop requests”. "
                         "Requests wait here until it picks them up."),
            "claude": tr("Starts Claude Code in the background for each request. It must be connected "
                         "(see the Connect tab)."),
            "custom": tr("Starts your command for each request. Use {prompt} where the request goes."),
        }[mode])

    def _send_current(self):
        """⌘↩: send whatever the visible tab (or the change box) holds."""
        if self.refine_text.hasFocus():
            return self._refine()
        actions = [self._ask_sfx, self._ask_music, self._ask_voice, self._ask_game]
        if self.tabs.currentIndex() < len(actions):
            actions[self.tabs.currentIndex()]()

    @staticmethod
    def _chosen(**options) -> dict:
        """Only the options the user actually set, as hints for the assistant."""
        return {k: v for k, v in options.items() if v not in ("", None, 0, 0.0)}

    def _ask_sfx(self):
        self._send_request(self.sfx_text.toPlainText(), "sound effect", options=self._chosen(
            category=presets.CATEGORIES.get(self.sfx_category.currentData(), ""),
            style=presets.STYLES.get(self.sfx_style.currentData(), ""), kind=self.sfx_kind.currentData(),
            length_seconds=self.sfx_duration.value(),
            takes=self.sfx_takes.value() if self.sfx_takes.value() > 1 else 0))

    def _ask_music(self):
        self._send_request(self.mus_text.toPlainText(), "piece of music", options=self._chosen(
            mood=presets.MOODS.get(self.mus_mood.currentData(), ""),
            style=MUSIC_STYLES.get(self.mus_style.currentData(), ""), kind=self.mus_kind.currentData(),
            length_bars=int(self.mus_bars.currentData()), tempo_bpm=self.mus_bpm.value()))

    def _ask_voice(self):
        voices = [v["name"] for v in self._voices_for_language()]
        self._send_request(self.voc_text.toPlainText(), "voice scene", options=self._chosen(
            language=VOICE_LANGUAGES[self.voc_lang.currentData()], effect=self.voc_effect.currentData(),
            emotion=self.voc_emotion.currentData(), preferred_voice=self.voc_voice.currentData(),
            installed_voices=", ".join(voices[:12])))

    def _ask_game(self):
        folder = self.game_dir.text().strip()
        if not folder or not Path(folder).is_dir():
            return self._status(tr("Choose your game's project folder first."), True)
        self.settings.setValue("game_dir", folder)
        notes = self.game_text.toPlainText().strip()
        text = "Do a sound pass over this game: read its code, list the moments that should make a sound, "\
               "and make them all with one coherent palette." + (f" Notes from the user: {notes}" if notes else "")
        self._send_request(text, "", options={"at_most_sounds": self.game_max.value(),
                                              "group": Path(folder).name}, folder=folder)

    def _send_request(self, text: str, kind: str = "", sound: dict | None = None, options: dict | None = None,
                      folder: str = ""):
        """Queue a request for the assistant and, if asked to, launch one for it."""
        if not text.strip():
            return self._status(tr("Describe what you want first."), True)
        mode = self.ask_delivery.currentData()
        template = None
        if mode == "claude":
            template = runner.claude_command(read_project=bool(folder))
        elif mode == "custom":
            template = self.ask_command.text().strip()
            self.settings.setValue("command", template)
            if not template:
                return self._status(tr("Enter the command that starts your assistant."), True)
        req = self.inbox.add(text, kind, i18n.language_name(), (sound or {}).get("id", ""),
                             (sound or {}).get("name", ""), options=options, folder=folder)
        if template:
            req = self.inbox.claim(req["id"]) or req  # ours: a listening assistant must not take it too
            box = self.inbox
            w = Worker(lambda: runner.run(template, req, box), self)
            w.done.connect(lambda _: self._refresh_requests())
            w.failed.connect(lambda message: self._status(message, True))
            self._start(w)
            self._status(tr("Sent. The assistant is working on it…"))
        else:
            self._status(tr("Queued. Waiting for a listening assistant…"))
        self._refresh_requests(announce=False)

    def _refresh_requests(self, announce: bool = True):
        """Show the queue; when a request just finished, say so and open its sound."""
        reqs = self.inbox.all()
        state = {r["id"]: r["status"] for r in reqs}
        if state == self.request_state and self.requests.count() == len(reqs):
            return
        finished = [r for r in reqs if r["status"] in (inbox.DONE, inbox.FAILED)
                    and self.request_state.get(r["id"]) not in (None, inbox.DONE, inbox.FAILED)]
        self.request_state = state
        marks = {inbox.PENDING: ("○", tr("waiting")), inbox.WORKING: ("◐", tr("working")),
                 inbox.DONE: ("●", tr("done")), inbox.FAILED: ("!", tr("failed"))}
        self.requests.clear()
        for r in reversed(reqs):
            mark, word = marks[r["status"]]
            row = QListWidgetItem(f"{mark}  {word}:  {r['text']}")
            row.setToolTip(r["text"] + ("\n\n" + r["note"] if r.get("note") else ""))
            if r["status"] == inbox.FAILED:
                row.setForeground(theme.type_color("sfx"))
            self.requests.addItem(row)
        working = any(r["status"] == inbox.WORKING for r in reqs)
        if not self.busy:
            self.progress.setRange(0, 0 if working else 1)
        if announce and finished:
            last = finished[-1]
            failed = last["status"] == inbox.FAILED
            self._status(last.get("note") or (tr("The request failed.") if failed else tr("Done.")), failed)
            made = [i for i in last.get("sound_ids") or [] if self.lib.get(i)]
            if made and not failed:
                self.item = None
                self._refresh_library(made[0], made if len(made) > 1 else None)
                if self.auto_box.isChecked():
                    self._play()

    def _clear_requests(self):
        for r in self.inbox.all():
            if r["status"] in (inbox.DONE, inbox.FAILED):
                self.inbox.remove(r["id"])
        self._refresh_requests(announce=False)

    # ---- connecting an AI assistant through MCP
    def _copy_box(self, text: str, height: int) -> QWidget:
        box = QPlainTextEdit(text, readOnly=True)
        box.setObjectName("code")
        box.setFixedHeight(height)
        btn = QPushButton(tr("Copy"))
        btn.clicked.connect(lambda: (QApplication.clipboard().setText(box.toPlainText()),
                                     self._status(tr("Copied to the clipboard."))))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(box)
        lay.addWidget(btn, 0, Qt.AlignRight)
        return w

    def _build_connect_tab(self) -> QWidget:
        self.mcp_state = _label("", wrap=True)
        self.mcp_skill = _label("", wrap=True)
        self.mcp_connect = QPushButton(tr("Connect Claude Code"))
        self.mcp_connect.clicked.connect(self._mcp_connect)
        recheck = QPushButton(tr("Refresh status"))
        recheck.clicked.connect(self._mcp_refresh)
        row = QHBoxLayout()
        row.addWidget(self.mcp_connect, 1)
        row.addWidget(recheck)
        tools = QPlainTextEdit("\n".join(f"{n}\n    {tr(d)}" for n, d in mcp_setup.TOOLS), readOnly=True)
        tools.setMinimumHeight(170)

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(_label(tr("Sounds are designed by your AI assistant. Connect any assistant that speaks "
                                "MCP, then ask it in your own words: it writes the recipe, this Mac renders "
                                "it, and the sound appears in the library."), wrap=True))
        lay.addWidget(_label(tr("Any MCP client"), "sub"))
        lay.addWidget(_label(tr("Add this block to the client's MCP settings (Claude Desktop, Cursor, "
                                "Windsurf, VS Code, Gemini CLI and others use this shape)."), "muted", True))
        lay.addWidget(self._copy_box(mcp_setup.json_config(), 150))
        lay.addWidget(_label(tr("Claude Code"), "sub"))
        lay.addWidget(self.mcp_state)
        lay.addWidget(self.mcp_skill)
        lay.addLayout(row)
        lay.addWidget(_label(tr("Or paste this into a terminal:"), "muted", True))
        lay.addWidget(self._copy_box(mcp_setup.add_command(), 84))
        lay.addWidget(_label(tr("Then ask"), "sub"))
        lay.addWidget(_label("\n".join("“" + tr(e) + "”" for e in EXAMPLES), "muted", True))
        lay.addWidget(_label(tr("Tools the assistant gets"), "sub"))
        lay.addWidget(tools, 1)
        self._mcp_refresh()
        scroll = QScrollArea()  # a long tab must not stretch the window
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(w)
        return scroll

    def _mcp_refresh(self):
        has_claude = mcp_setup.find_claude() is not None
        state, text = mcp_setup.status()
        skill, skill_text = mcp_setup.skill_status()
        if not has_claude and state == "missing":
            self.mcp_state.setText(tr("Claude Code is not installed on this Mac. That is fine: "
                                      "use the settings block above with any other client."))
            self.mcp_state.setStyleSheet(f"color: {theme.MUTED};")
            self.mcp_skill.setVisible(False)
            self.mcp_connect.setVisible(False)
            return
        color = {"connected": theme.OK, "stale": theme.WARN, "missing": theme.MUTED}[state]
        self.mcp_state.setText(("● " if state == "connected" else "○ ") + text)
        self.mcp_state.setStyleSheet(f"color: {color};")
        self.mcp_skill.setVisible(state != "missing")
        self.mcp_skill.setText(("● " if skill == "installed" else "○ ") + skill_text)
        self.mcp_skill.setStyleSheet(f"color: {theme.OK if skill == 'installed' else theme.WARN};")
        self.mcp_connect.setVisible(True)
        self.mcp_connect.setObjectName("primary" if state != "connected" or skill != "installed" else "")
        self.mcp_connect.setStyleSheet("")  # re-evaluate the object-name selector
        if state == "connected" and skill != "installed":
            self.mcp_connect.setText(tr("Install the skill"))
        else:
            self.mcp_connect.setText(tr("Reconnect") if state != "missing" else tr("Connect Claude Code"))

    def _mcp_connect(self):
        self.mcp_connect.setEnabled(False)
        self._status(tr("Connecting Claude Code…"))
        skill_only = mcp_setup.status()[0] == "connected" and mcp_setup.skill_status()[0] != "installed"
        w = Worker(mcp_setup.install_skill if skill_only else mcp_setup.connect, self)
        w.done.connect(lambda msg: (self._status(msg), self._mcp_refresh(), self.mcp_connect.setEnabled(True)))
        w.failed.connect(lambda msg: (self._status(msg, True), self.mcp_connect.setEnabled(True)))
        self._start(w)

    def _voices_for_language(self) -> list[dict]:
        prefix = f"{self.voc_lang.currentData()}_"
        return [v for v in self.voices if v["locale"].startswith(prefix)]

    def _show_voices(self):
        voices = [v for v in self._voices_for_language() if v["name"] not in voice.NOVELTY]
        names = [v["name"] for v in voices]
        kinds = {"neural": tr("voice model"), "enhanced": tr("enhanced"), "standard": tr("basic")}
        keep = self.voc_voice.currentData()
        self.voc_voice.blockSignals(True)
        self.voc_voice.clear()
        self.voc_voice.addItem(tr("Automatic"), "")
        for v in voices:
            self.voc_voice.addItem(f"{v['name']}  ({kinds.get(v['quality'], v['quality'])})", v["name"])
        index = self.voc_voice.findData(keep)
        self.voc_voice.setCurrentIndex(index if index >= 0 else (1 if voices and voices[0]["quality"] != "standard"
                                                                 else 0))
        self.voc_voice.blockSignals(False)
        shown = ", ".join(names[:8]) + (" …" if len(names) > 8 else "")
        if not names:
            text = tr("No voice is installed for this language (System Settings > Accessibility > Spoken Content).")
        elif any(v["quality"] != "standard" for v in voices):
            text = tr("Installed voices: {names}", names=shown)
        else:  # the basic voices are the robotic ones; better ones are free
            text = tr("Installed voices: {names}. These are the basic ones; more natural voices can be added "
                      "for free.", names=shown)
        self.voc_voices.setText(text)

    def _check_voices(self):
        """Reload the voice lists when the voices folder or the provider settings change."""
        try:
            files = [f for f in voice.VOICES_DIR.iterdir() if f.suffix in (".onnx", ".json")] \
                if voice.VOICES_DIR.is_dir() else []
            if tts.CONFIG.is_file():
                files.append(tts.CONFIG)
            seen = sorted((f.name, f.stat().st_mtime, f.stat().st_size) for f in files)
        except OSError:
            return
        if self.voices_seen is not None and seen != self.voices_seen:
            self._reload_voices()
        self.voices_seen = seen

    def _reload_voices(self):
        voice.forget_voices()
        try:
            self.voices = voice.list_voices()
        except voice.VoiceError:
            pass
        self._show_voices()

    def _voices_dialog(self):
        """Add speech voices: the optional Piper engine and its models, your own files, or macOS voices."""
        dialog = QDialog(self)
        dialog.setWindowTitle(tr("Voices"))
        dialog.setMinimumWidth(520)
        engine_state = _label("", wrap=True)
        install = QPushButton(tr("Install the speech engine"))
        language = _combo(VOICE_LANGUAGES, self.voc_lang.currentData())
        available = QComboBox()
        download = QPushButton(tr("Download"))
        download.setObjectName("primary")
        licence = _label("", "muted", True)
        licence.setTextInteractionFlags(Qt.TextSelectableByMouse)
        installed = QListWidget()
        installed.setMaximumHeight(96)
        program_name = QLineEdit()
        program_name.setPlaceholderText(tr("Name, e.g. my-narrator"))
        program_command = QLineEdit()
        program_command.setPlaceholderText("my-tts --text {text} --out {out}")
        program_command.setToolTip(tr("How to run your speech program. {text} becomes the words and {out} the WAV "
                                      "file it must write. Optional: {rate}, {emotion}, {intensity}, {reference}.",
                                      text="{text}", out="{out}", rate="{rate}", emotion="{emotion}",
                                      intensity="{intensity}", reference="{reference}"))
        add_program = QPushButton(tr("Add"))
        remove = QPushButton(tr("Remove selected"))
        folder = QPushButton(tr("Open the voices folder"))
        folder.setToolTip(tr("Put your own voice files here: a Piper voice is name.onnx plus name.onnx.json. "
                             "Any other speech program can be added with a name.voice.json file; see the README."))
        system = QPushButton(tr("macOS voices…"))
        system.setToolTip(tr("Opens System Settings. Go to Accessibility > Spoken Content > System Voice > "
                             "Manage Voices, download a voice, then restart Sound Workshop."))
        close = QPushButton(tr("Close"))

        def refresh():
            ready = voice.piper_installed()
            engine_state.setText(
                tr("The Piper speech engine is installed.") if ready else
                tr("Voice models need the Piper speech engine: free, open source (GPL), about 135 MB, and it runs "
                   "on this Mac without slowing it down. It is not installed yet."))
            install.setVisible(not ready)
            available.clear()
            have = {m["name"] for m in voice.model_voices()}
            names = [n for n in voice.downloadable_voices(language.currentData()) if n not in have] if ready else []
            available.addItems(names)
            download.setEnabled(bool(names))
            installed.clear()
            for m in voice.model_voices():
                row = QListWidgetItem(f"{m['name']}   {m['locale']}")
                row.setData(Qt.UserRole, m["name"])
                installed.addItem(row)
            if not installed.count():
                installed.addItem(tr("No voice models yet."))
            remove.setEnabled(bool(voice.model_voices()))
            show_licence()

        def add_own():
            try:
                self._status(voice.add_program_voice(program_name.text(), f"{language.currentData()}_"
                                                     f"{language.currentData().upper()}", program_command.text()))
            except voice.VoiceError as e:
                return self._status(str(e), True)
            program_name.clear()
            program_command.clear()
            self._reload_voices()
            refresh()

        def remove_own():
            row = installed.currentItem()
            name = row.data(Qt.UserRole) if row else None
            if not name:
                return self._status(tr("Select the voice to remove in the list first."), True)
            if QMessageBox.question(dialog, tr("Remove"), tr("Remove the voice {name} from this Mac?", name=name)) \
                    != QMessageBox.Yes:
                return
            try:
                self._status(voice.remove_voice(name))
            except voice.VoiceError as e:
                self._status(str(e), True)
            self._reload_voices()
            refresh()

        def show_licence():
            name = available.currentText()
            if name:
                licence.setText(tr("Each voice has its own licence and some do not allow commercial use. Before "
                                   "using one in a game you sell, read its card: {url}",
                                   url=voice.voice_card_url(name)))
            elif voice.piper_installed():
                licence.setText(tr("Every downloadable voice for this language is already added."))
            else:
                licence.setText("")

        def run(job, message):
            for b in (install, download):
                b.setEnabled(False)
            self._status(message)
            w = Worker(job, self)
            w.done.connect(lambda text: (self._status(text), self._reload_voices(), refresh()))
            w.failed.connect(lambda text: (self._status(text, True), refresh()))
            self._start(w)

        install.clicked.connect(lambda: run(voice.install_piper, tr("Installing the speech engine…")))
        download.clicked.connect(lambda: run(lambda n=available.currentText(): voice.download_voice(n),
                                             tr("Downloading the voice…")))
        language.currentIndexChanged.connect(refresh)
        available.currentIndexChanged.connect(show_licence)
        folder.clicked.connect(lambda: (voice.VOICES_DIR.mkdir(parents=True, exist_ok=True),
                                        subprocess.Popen(["open", str(voice.VOICES_DIR)])))
        system.clicked.connect(self._open_voice_settings)
        add_program.clicked.connect(add_own)
        remove.clicked.connect(remove_own)
        close.clicked.connect(dialog.accept)

        form = QFormLayout()
        form.addRow(tr("Language"), language)
        row = QHBoxLayout()
        row.addWidget(available, 1)
        row.addWidget(download)
        form.addRow(tr("Voice model"), row)
        buttons = QHBoxLayout()
        buttons.addWidget(folder)
        buttons.addWidget(system)
        buttons.addStretch(1)
        buttons.addWidget(close)
        lay = QVBoxLayout(dialog)
        lay.addWidget(_label(tr("The built-in macOS voices sound robotic. A voice model reads far more naturally, "
                                "runs on this Mac and costs nothing."), wrap=True))
        lay.addWidget(_label(tr("Speech engine"), "sub"))
        lay.addWidget(engine_state)
        lay.addWidget(install, 0, Qt.AlignLeft)
        lay.addWidget(_label(tr("Download a voice"), "sub"))
        lay.addLayout(form)
        lay.addWidget(licence)
        lay.addWidget(_label(tr("Your voice models"), "sub"))
        lay.addWidget(_label(tr("These are ready. Choose which one reads under “Read by” in the Voice tab; your "
                                "assistant can use them too."), "muted", True))
        lay.addWidget(installed)
        lay.addWidget(remove, 0, Qt.AlignLeft)
        lay.addWidget(_label(tr("Add another speech program"), "sub"))
        lay.addWidget(_label(tr("Any text-to-speech program you have installed can be a voice, for the language "
                                "chosen above. It must write a WAV file."), "muted", True))
        prow = QHBoxLayout()
        prow.addWidget(program_name, 1)
        prow.addWidget(program_command, 3)
        prow.addWidget(add_program)
        lay.addLayout(prow)
        service = QPushButton(tr("Speech service settings…"))
        service.setObjectName("link")
        service.setCursor(Qt.PointingHandCursor)
        service.setToolTip(tr("For a speech service you run yourself and reach over HTTP. Opens "
                              "tts_providers.json; the README explains the format."))
        service.clicked.connect(self._open_provider_settings)
        lay.addWidget(service, 0, Qt.AlignLeft)
        lay.addLayout(buttons)
        refresh()
        dialog.exec()
        self._reload_voices()

    def _open_provider_settings(self):
        if not tts.CONFIG.exists():  # start from the documented example
            try:
                tts.CONFIG.write_text(tts.EXAMPLE.read_text(encoding="utf-8"), encoding="utf-8")
            except OSError as e:
                return self._status(str(e), True)
        subprocess.Popen(["open", "-t", str(tts.CONFIG)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._status(tr("Edit the file, save it, then reopen this window: {file}", file=tts.CONFIG.name))

    def _open_voice_settings(self):
        subprocess.Popen(["open", "x-apple.systempreferences:com.apple.preference.universalaccess"],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self._status(tr("In System Settings: Accessibility > Spoken Content > System Voice > Manage Voices."))

    # ============================================================ library panel
    def _build_library_panel(self) -> QWidget:
        self.list = QListWidget()
        self.list.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.list.setItemDelegate(theme.SoundDelegate(TYPE_LABEL, KIND_LABEL, self.list))
        self.list.setMouseTracking(True)
        self.list.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.list.currentItemChanged.connect(self._on_select)
        self.list.itemDoubleClicked.connect(lambda _: self._play())
        self.list.installEventFilter(self)
        self.search = QLineEdit()
        self.search.setPlaceholderText(tr("Search the library"))
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter_library)
        self.lib_empty = _label("", "muted", True)
        self.lib_empty.setAlignment(Qt.AlignCenter)
        self.lib_empty.setContentsMargins(24, 0, 24, 0)
        self.lib_stack = QStackedWidget()
        self.lib_stack.addWidget(self.list)
        self.lib_stack.addWidget(self.lib_empty)
        self.lib_count = _label("", "muted")
        self.export_fmt = _combo(["wav", "ogg", "mp3"], self.settings.value("export_fmt", "wav"))
        self.export_fmt.setToolTip(tr("wav for Unity and Unreal, ogg for Godot and the web"))
        self.export_btn = QPushButton(tr("Export to game…"))
        self.export_btn.setToolTip(tr("Copies the selected sounds into a folder of your game and writes manifest.json"))
        self.export_btn.clicked.connect(self._export)
        self.delete_btn = QPushButton(tr("Delete"))
        self.delete_btn.clicked.connect(self._delete)
        panel = QWidget()
        lay = QVBoxLayout(panel)
        hrow = QHBoxLayout()
        bring = QPushButton(tr("Import WAV…"))
        bring.setObjectName("link")
        bring.setCursor(Qt.PointingHandCursor)
        bring.setToolTip(tr("Add sound files made elsewhere, such as speech from another tool, so they can be "
                            "played here and exported with the rest."))
        bring.clicked.connect(self._import_wav)
        hrow.addWidget(_label(tr("Library"), "section"))
        hrow.addWidget(bring)
        hrow.addStretch(1)
        hrow.addWidget(self.lib_count)
        lay.addLayout(hrow)
        lay.addWidget(self.search)
        lay.addWidget(self.lib_stack, 1)
        row = QHBoxLayout()
        row.addWidget(self.export_btn, 1)
        row.addWidget(self.export_fmt)
        row.addWidget(self.delete_btn)
        lay.addLayout(row)
        return panel

    def _import_wav(self):
        start = self.settings.value("import_dir", "") or str(Path.home())
        paths, _ = QFileDialog.getOpenFileNames(self, tr("Sound files to import"), start, "WAV (*.wav)")
        if not paths:
            return
        self.settings.setValue("import_dir", str(Path(paths[0]).parent))
        added, problems = [], []
        for path in paths:
            try:
                added.append(self.lib.import_audio(path)["id"])
            except (RuntimeError, OSError) as e:
                problems.append(str(e))
        if added:
            self.item = None
            self._refresh_library(added[0], added if len(added) > 1 else None)
        if problems:
            self._status(problems[0], True)
        elif added:
            self._status(tr("Imported {n} sounds.", n=len(added)))
            if self.auto_box.isChecked():
                self._play()

    def _filter_library(self):
        words = self.search.text().lower().split()
        shown = 0
        for i in range(self.list.count()):
            row = self.list.item(i)
            it = row.data(theme.ITEM_ROLE) or {}
            hay = " ".join([str(it.get(k, "")) for k in ("name", "description", "request", "group")]
                           + [tr(TYPE_LABEL.get(it.get("type", ""), ""))]).lower()
            hide = not all(w in hay for w in words)
            row.setHidden(hide)
            shown += not hide
        total = self.list.count()
        if words:
            self.lib_count.setText(tr("{shown} of {total}", shown=shown, total=total))
        else:
            self.lib_count.setText(tr("{n} sounds", n=total) if total else "")
        if total == 0:
            self.lib_empty.setText(tr("The library is empty.\nAsk your AI assistant for a sound, "
                                      "or generate a preset on the left."))
        elif shown == 0:
            self.lib_empty.setText(tr("Nothing matches “{query}”.", query=self.search.text().strip()))
        self.lib_stack.setCurrentIndex(1 if shown == 0 else 0)
        self.export_btn.setEnabled(total > 0)
        self.delete_btn.setEnabled(total > 0)

    def eventFilter(self, obj, event):
        if obj is self.list and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space:
            self._toggle_play()
            return True
        return super().eventFilter(obj, event)

    def _snapshot(self) -> dict[str, float]:
        """{sound id: when its item.json last changed}, to notice outside edits."""
        out = {}
        for p in self.lib.root.iterdir():
            try:
                out[p.name] = (p / "item.json").stat().st_mtime
            except OSError:
                pass
        return out

    def _check_library(self):
        """Reload when an assistant added, changed or removed sounds through MCP."""
        if self.busy or self.rendering or self.render_timer.isActive():
            return
        self._refresh_requests()
        now = self._snapshot()
        if now == self.known:
            return
        added = [i for i in now if i not in self.known]
        current = self.item["id"] if self.item else None
        changed_current = current in now and now.get(current) != self.known.get(current)
        if added:  # show the newest arrival: that is what the user is waiting for
            newest = max(added, key=lambda i: now[i])
            self.item = None
            self._refresh_library(newest)
            self._status(tr("{n} new from your assistant.", n=len(added)))
            if self.auto_box.isChecked():
                self._play()
        elif current in now and not changed_current:
            self.loading = True
            self._refresh_library()
            for i in range(self.list.count()):
                if self.list.item(i).data(Qt.UserRole) == current:
                    self.list.setCurrentRow(i)
            self.loading = False
        else:  # the open sound was changed or removed from outside: show what is on disk now
            self.item = None
            self._refresh_library(current if current in now else None)
            self._enable_detail(self.item is not None)
            if self.item is not None and self.auto_box.isChecked():
                self._play()

    def _refresh_library(self, select: str | None = None, select_many: list[str] | None = None):
        self.loading = True
        self.list.clear()
        target = None
        for it in self.lib.items():
            row = QListWidgetItem(it["name"])
            row.setData(Qt.UserRole, it["id"])
            row.setData(theme.ITEM_ROLE, it)
            row.setToolTip(it.get("description", ""))
            self.list.addItem(row)
            if it["id"] == select:
                target = row
            if select_many and it["id"] in select_many:
                row.setSelected(True)
        self.known = self._snapshot()
        self.loading = False
        self._filter_library()
        if target is not None:
            self.list.setCurrentItem(target)
        elif self.item is None and self.list.count() and not select_many:
            self.list.setCurrentRow(0)

    # ============================================================= detail panel
    def _build_detail_panel(self) -> QWidget:
        self.d_title = _label("", "title")
        self.d_chip = _label("", "chip")
        self.d_desc = _label("", "muted", True)
        head = QHBoxLayout()
        head.addWidget(self.d_title)
        head.addWidget(self.d_chip, 0, Qt.AlignVCenter)
        head.addStretch(1)
        self.wave = theme.Screen()
        self.wave.clicked.connect(self._toggle_play)

        self.play_btn = QPushButton(tr("Play"))
        self.play_btn.setMinimumWidth(84)
        self.play_btn.setToolTip(tr("Space also plays and stops"))
        self.play_btn.clicked.connect(self._toggle_play)
        self.loop_box = QCheckBox(tr("Loop playback"))
        self.loop_box.toggled.connect(lambda _: self._play() if self.effect.isPlaying() else None)
        self.auto_box = QCheckBox(tr("Play on change"))
        self.auto_box.setChecked(True)
        self.take_box = QComboBox()
        self.take_box.currentIndexChanged.connect(self._on_take)
        self.take_btn = QPushButton(tr("Add a take"))
        self.take_btn.setToolTip(tr("Adds a slightly different take of the same sound, for sets such as "
                                    "footsteps and hits."))
        self.take_btn.clicked.connect(self._new_take)
        trans = QHBoxLayout()
        for wdg in (self.play_btn, self.loop_box, self.auto_box):
            trans.addWidget(wdg)
        trans.addStretch(1)
        trans.addWidget(self.take_box)
        trans.addWidget(self.take_btn)

        # ---- synth page: quick sliders + layers + JSON
        self.sliders: dict[str, tuple[QSlider, QLabel, float]] = {}
        reset = QPushButton(tr("Reset"))
        reset.setObjectName("link")
        reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(self._reset_sliders)
        quick_head = QHBoxLayout()
        quick_head.addWidget(_label(tr("Quick adjust"), "sub"))
        quick_head.addWidget(_label(tr("instant, on this Mac"), "muted"))
        quick_head.addStretch(1)
        quick_head.addWidget(reset)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for n, (key, label, lo, hi, scale) in enumerate([
                ("transpose", tr("Pitch"), -24, 24, 1), ("time_scale", tr("Length"), 25, 400, 100),
                ("gain", tr("Level"), 5, 100, 100), ("reverb", tr("Reverb"), 0, 100, 100)]):
            s = QSlider(Qt.Horizontal, minimum=lo, maximum=hi)
            s.setAccessibleName(label)
            val = _label("", "value")
            val.setMinimumWidth(96)
            s.valueChanged.connect(lambda v, k=key: self._slider_changed(k, v))
            col = (n % 2) * 3
            grid.addWidget(QLabel(label), n // 2, col)
            grid.addWidget(s, n // 2, col + 1)
            grid.addWidget(val, n // 2, col + 2)
            self.sliders[key] = (s, val, scale)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)

        self.table = QTableWidget()
        self.table.itemChanged.connect(self._table_changed)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.json_edit = QPlainTextEdit()
        self.json_edit.setObjectName("code")
        apply_json = QPushButton(tr("Apply recipe"))
        apply_json.clicked.connect(self._apply_json)
        jw = QWidget()
        jl = QVBoxLayout(jw)
        jl.setContentsMargins(0, 8, 0, 0)
        jl.addWidget(self.json_edit, 1)
        jl.addWidget(apply_json, 0, Qt.AlignRight)
        tw = QWidget()
        tl = QVBoxLayout(tw)
        tl.setContentsMargins(0, 8, 0, 0)
        tl.addWidget(self.table)
        self.edit_tabs = QTabWidget()
        self.edit_tabs.addTab(tw, tr("Layers"))
        self.edit_tabs.addTab(jw, tr("Recipe (JSON)"))
        synth = QWidget()
        sl = QVBoxLayout(synth)
        sl.setContentsMargins(0, 6, 0, 0)
        sl.addLayout(quick_head)
        sl.addLayout(grid)
        sl.addSpacing(6)
        sl.addWidget(self.edit_tabs, 1)

        # ---- speech page
        self.lines = QTableWidget()
        self.lines.verticalHeader().setDefaultSectionSize(30)
        reread = QPushButton(tr("Read again"))
        reread.clicked.connect(lambda: self._apply_lines())
        add_line = QPushButton(tr("Add a line"))
        add_line.clicked.connect(self._add_line)
        del_line = QPushButton(tr("Delete line"))
        del_line.clicked.connect(self._del_line)
        vrow = QHBoxLayout()
        vrow.addWidget(add_line)
        vrow.addWidget(del_line)
        vrow.addStretch(1)
        vrow.addWidget(reread)
        voc = QWidget()
        vl = QVBoxLayout(voc)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.addWidget(_label(tr("Pitch is in semitones (−4 deeper, +3 lighter); intensity runs from 0 to 1. Press "
                               "“Read again” after a change."),
                            "muted", True))
        vl.addWidget(self.lines, 1)
        vl.addLayout(vrow)

        # ---- code page
        self.code_edit = QPlainTextEdit()
        self.code_edit.setObjectName("code")
        rerun = QPushButton(tr("Run the code"))
        rerun.clicked.connect(self._apply_code)
        code = QWidget()
        cl = QVBoxLayout(code)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.addWidget(_label(tr("The code your assistant wrote for this sound. It runs in a sandbox with no "
                               "network and no access to your files."), "muted", True))
        cl.addWidget(self.code_edit, 1)
        cl.addWidget(rerun, 0, Qt.AlignRight)

        self.pages = QStackedWidget()
        # ---- imported page: audio made elsewhere has nothing to edit
        self.import_notes = QPlainTextEdit(readOnly=True)
        imported = QWidget()
        il = QVBoxLayout(imported)
        il.setContentsMargins(0, 0, 0, 0)
        il.addWidget(_label(tr("This sound was made outside Sound Workshop and imported as it is. It can be "
                               "played and exported; to change it, import a new version."), "muted", True))
        il.addWidget(self.import_notes, 1)

        for page in (synth, voc, code, imported):
            self.pages.addWidget(page)
        self.refine_text = QLineEdit()
        self.refine_text.setPlaceholderText(tr("Describe a change: fuller, shorter tail, higher second note…"))
        self.refine_text.returnPressed.connect(self._refine)
        refine = self.refine_btn = QPushButton(tr("Ask assistant to change it"))
        refine.setObjectName("primary")
        refine.clicked.connect(self._refine)
        rrow = QHBoxLayout()
        rrow.addWidget(self.refine_text, 1)
        rrow.addWidget(refine)

        detail = QWidget()
        lay = QVBoxLayout(detail)
        lay.addLayout(head)
        lay.addWidget(self.d_desc)
        lay.addSpacing(4)
        lay.addWidget(self.wave)
        lay.addLayout(trans)
        lay.addWidget(self.pages, 1)
        lay.addLayout(rrow)

        self.detail_stack = QStackedWidget()
        self.detail_stack.addWidget(self._build_empty_state())
        self.detail_stack.addWidget(detail)
        return self.detail_stack

    def _build_empty_state(self) -> QWidget:
        text = _label(tr("Connect your AI assistant and ask it for a sound in your own words. It opens here "
                         "with its waveform; adjust it with the sliders, or ask the assistant to change it."),
                      wrap=True)
        text.setMaximumWidth(480)
        connect = QPushButton(tr("How to connect"))
        connect.setObjectName("primary")
        connect.clicked.connect(lambda: self.tabs.setCurrentIndex(self.connect_tab))
        preset = QPushButton(tr("Or generate a quick preset"))
        preset.clicked.connect(lambda: self.tabs.setCurrentIndex(0))
        row = QHBoxLayout()
        row.addWidget(connect)
        row.addWidget(preset)
        row.addStretch(1)
        examples = _label("\n".join("“" + tr(e) + "”" for e in EXAMPLES), "muted", True)
        examples.setMaximumWidth(480)
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(40, 0, 40, 0)
        lay.addStretch(2)
        lay.addWidget(_label(tr("No sound selected yet"), "emptyTitle"))
        lay.addWidget(text)
        lay.addSpacing(14)
        lay.addLayout(row)
        lay.addSpacing(18)
        lay.addWidget(_label(tr("Things you can ask"), "sub"))
        lay.addWidget(examples)
        lay.addStretch(3)
        return w

    def _refine(self):
        if self.item is None:
            return
        text = self.refine_text.text()
        if text.strip():
            self._send_request(text, sound=self.item)
            self.refine_text.clear()

    def _reset_sliders(self):
        if self.recipe is None:
            return
        for key in ("transpose", "time_scale", "gain"):
            self.recipe.pop(key, None)
        (self.recipe.get("effects") or {}).pop("reverb", None)
        self._fill_sliders()
        self._sync_json()
        self._render_now()

    def _show_wave(self, take: int = 0):
        """Put the chosen take and its readouts (length, kind, take) on the screen."""
        if self.item is None or not self.audios:
            return self.wave.set_audio(None)
        take = max(0, min(take, len(self.audios) - 1))
        kind = tr(KIND_LABEL.get(str((self.recipe or {}).get("kind", "")), ""))
        left = f"{i18n.seconds(len(self.audios[take]) / engine.SR)}   {kind}".rstrip()
        right = tr("Take {n} of {total}", n=take + 1, total=len(self.audios)) if len(self.audios) > 1 else ""
        self.wave.set_audio(self.audios[take], self.item["type"], left, right)

    def _toggle_play(self):
        if self.effect.isPlaying():
            self.effect.stop()
        else:
            self._play()

    def _playing_changed(self):
        playing = self.effect.isPlaying()
        self.play_btn.setText(tr("Stop") if playing else tr("Play"))
        if not playing:
            self.wave.stop()

    def _enable_detail(self, on: bool):
        self.detail_stack.setCurrentIndex(1 if on else 0)

    # ====================================================== selecting / showing
    def _on_select(self, row, _prev=None):
        if self.loading or row is None:
            return
        item = self.lib.get(row.data(Qt.UserRole))
        if item is None:
            return
        self.effect.stop()
        self.item, self.recipe = item, copy.deepcopy(item.get("recipe") or {})
        self.audios = []
        for f in item.get("files") or []:
            try:
                self.audios.append(engine.read_wav(f))
            except (OSError, engine.RecipeError, EOFError):
                pass
        self._show_item()

    def _show_item(self):
        item, recipe = self.item, self.recipe
        self.loading = True
        self._enable_detail(True)
        self.d_title.setText(item["name"])
        self.d_chip.setText(tr(TYPE_LABEL.get(item["type"], item["type"])))
        self.d_chip.setStyleSheet(theme.chip_style(item["type"]))
        lines = [item.get("description") or ""]
        if item.get("request"):
            lines.append(tr("Asked for: {request}", request=item["request"]))
        if item.get("trigger"):
            lines.append(tr("Plays at: {trigger}", trigger=item["trigger"]))
        self.d_desc.setText("\n".join(l for l in lines if l))
        self._fill_takes()
        self.loop_box.setChecked(str(recipe.get("kind", "")) == "loop")
        self.take_btn.setVisible(item["type"] == "sfx")
        for w in (self.refine_text, self.refine_btn):  # an imported sound has no recipe to change
            w.setVisible(item["type"] != "import")
        if item["type"] == "voice":
            self.pages.setCurrentIndex(1)
            self._fill_lines()
        elif item["type"] == "code":
            self.pages.setCurrentIndex(2)
            self.code_edit.setPlainText(str(recipe.get("code", "")))
        elif item["type"] == "import":
            self.pages.setCurrentIndex(3)
            said = [f"{l.get('speaker', '')}: {l.get('text', '')}".strip(": ") for l in recipe.get("lines") or []
                    if isinstance(l, dict)]
            self.import_notes.setPlainText("\n".join(said))
        else:
            self.pages.setCurrentIndex(0)
            self._fill_sliders()
            self._fill_table()
            self.json_edit.setPlainText(json.dumps(recipe, ensure_ascii=False, indent=2))
        self.loading = False
        self._show_wave(0)

    def _fill_takes(self, select: int = 0):
        was = self.loading
        self.loading = True
        self.take_box.clear()
        self.take_box.addItems([tr("Take {n}", n=i + 1) for i in range(len(self.audios))])
        self.take_box.setVisible(len(self.audios) > 1)
        if 0 <= select < len(self.audios):
            self.take_box.setCurrentIndex(select)
        self.loading = was

    def _on_take(self, index: int):
        if self.loading or not (0 <= index < len(self.audios)):
            return
        self._show_wave(index)
        self._play()

    def _fill_sliders(self):
        r = self.recipe
        values = {"transpose": engine._num(r, "transpose", 0), "time_scale": engine._num(r, "time_scale", 1),
                  "gain": engine._num(r, "gain", 0.8 if engine.is_music(r) else 0.85),
                  "reverb": engine._num(r.get("effects") or {}, "reverb", 0)}
        for key, (s, _, scale) in self.sliders.items():
            s.blockSignals(True)
            s.setValue(int(round(values[key] * scale)))
            s.blockSignals(False)
            self._slider_label(key)

    def _slider_label(self, key: str):
        s, lab, scale = self.sliders[key]
        v = s.value() / scale
        if key == "transpose":
            lab.setText(tr("{n} semitones", n=f"{v:+.0f}"))
        elif key == "time_scale":
            lab.setText(f"{i18n.number(v)} ×")
        else:
            lab.setText(i18n.number(v))

    def _slider_changed(self, key: str, value: int):
        self._slider_label(key)
        if self.loading or self.recipe is None:
            return
        v = value / self.sliders[key][2]
        if key == "reverb":
            self.recipe.setdefault("effects", {})["reverb"] = v
        else:
            self.recipe[key] = v
        self._sync_json()
        self.render_timer.start()

    def _sync_json(self):
        self.json_edit.blockSignals(True)
        self.json_edit.setPlainText(json.dumps(self.recipe, ensure_ascii=False, indent=2))
        self.json_edit.blockSignals(False)

    def _fill_table(self):
        """Layers for an effect, tracks for music."""
        t, r = self.table, self.recipe
        t.blockSignals(True)
        t.setRowCount(0)
        t.clear()
        self.table_map = []  # row -> (object, path) it edits
        if engine.is_music(r):
            self.edit_tabs.setTabText(0, tr("Tracks"))
            rows = []
            for track in r.get("tracks") or []:
                if isinstance(track.get("patterns"), dict):
                    rows += [(f"{track.get('name', 'drums')} / {d}", track, ("patterns", d))
                             for d in track["patterns"]]
                else:
                    rows.append((str(track.get("name", "track")), track, ("notes",)))
            t.setColumnCount(3)
            t.setHorizontalHeaderLabels([tr("Track"), tr("Level"), tr("Notes / pattern")])
            t.setRowCount(len(rows))
            for i, (name, track, path) in enumerate(rows):
                label = QTableWidgetItem(name)
                label.setFlags(label.flags() & ~Qt.ItemIsEditable)
                t.setItem(i, 0, label)
                t.setItem(i, 1, QTableWidgetItem(f"{engine._num(track, 'volume', 0.7):g}"))
                value = track["patterns"][path[1]] if path[0] == "patterns" else track.get("notes", "")
                t.setItem(i, 2, QTableWidgetItem(str(value)))
                self.table_map.append((track, path))
            t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
            t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        else:
            self.edit_tabs.setTabText(0, tr("Layers"))
            layers = [l for l in r.get("layers") or [] if isinstance(l, dict)]
            t.setColumnCount(len(LAYER_COLS))
            t.setHorizontalHeaderLabels([tr(c[1]) for c in LAYER_COLS])
            t.setRowCount(len(layers))
            for i, layer in enumerate(layers):
                for j, (key, _) in enumerate(LAYER_COLS):
                    v = layer.get(key, "")
                    if key in LAYER_CHOICES:  # a choice, so nobody can type an invalid value
                        options = LAYER_CHOICES[key]
                        box = _combo(options, str(v or options[0]).lower())
                        box.currentIndexChanged.connect(
                            lambda _=0, o=layer, k=key, b=box: self._layer_choice(o, k, b.currentData()))
                        t.setCellWidget(i, j, box)
                        continue
                    t.setItem(i, j, QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v)))
                self.table_map.append((layer, None))
            t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.blockSignals(False)

    def _layer_choice(self, layer: dict, key: str, value: str):
        if self.loading or self.recipe is None:
            return
        if value == "":
            layer.pop(key, None)
        else:
            layer[key] = value
        self._sync_json()
        self.render_timer.start()

    def _table_changed(self, cell: QTableWidgetItem):
        if self.loading or self.recipe is None or cell.row() >= len(self.table_map):
            return
        obj, path = self.table_map[cell.row()]
        text = cell.text().strip()
        if engine.is_music(self.recipe):
            if cell.column() == 1:
                try:
                    obj["volume"] = float(text.replace(",", "."))
                except ValueError:
                    return self._status(tr("“{field}” must be a number.", field=tr("Level")), True)
            elif path[0] == "patterns":
                obj["patterns"][path[1]] = text
            else:
                obj["notes"] = text
        else:
            key, label = LAYER_COLS[cell.column()]
            if text == "":
                obj.pop(key, None)
            else:
                try:
                    obj[key] = float(text.replace(",", "."))
                except ValueError:
                    return self._status(tr("“{field}” must be a number.", field=tr(label)), True)
        self._sync_json()
        self.render_timer.start()

    def _apply_json(self):
        try:
            recipe = json.loads(self.json_edit.toPlainText())
            if not isinstance(recipe, dict):
                raise ValueError(tr("A recipe must be a JSON object."))
        except ValueError as e:
            return self._status(tr("Could not read the JSON: {error}", error=e), True)
        self.recipe = recipe
        self.loading = True
        self._fill_sliders()
        self._fill_table()
        self.loading = False
        self._render_now()

    # ---- speech table
    def _fill_lines(self):
        t = self.lines
        t.setRowCount(0)
        t.clear()
        lines = [l for l in self.recipe.get("lines") or [] if isinstance(l, dict)]
        t.setColumnCount(len(LINE_COLS))
        t.setHorizontalHeaderLabels([tr(c[1]) for c in LINE_COLS])
        t.setRowCount(len(lines))
        names = [v["name"] for v in self.voices]
        defaults = {"rate": 175, "pitch": 0, "pause_after": 0.3, "effect": "none", "emotion": "neutral",
                    "intensity": 0.6}
        for i, line in enumerate(lines):
            for j, (key, _) in enumerate(LINE_COLS):
                v = line.get(key, defaults.get(key, ""))
                if key == "voice":
                    t.setCellWidget(i, j, _combo(names if v in names else [str(v), *names], str(v)))
                elif key == "effect":
                    t.setCellWidget(i, j, _combo(list(voice.EFFECTS), str(v)))
                elif key == "emotion":
                    t.setCellWidget(i, j, _combo(EMOTION_LABEL, str(v) if str(v) in EMOTION_LABEL else "neutral"))
                else:
                    t.setItem(i, j, QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v)))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        widths = [84, 116, 0, 46, 50, 98, 66, 92, 62]
        for j, width in enumerate(widths):
            if width:
                t.setColumnWidth(j, width)
        # The text is what people read and edit: it takes the room that is left but never less
        # than a readable width, and the table scrolls sideways when the window is narrow.
        t.horizontalHeader().setMinimumSectionSize(44)
        t.setColumnWidth(2, max(240, t.viewport().width() - sum(widths)))

    def _read_lines(self) -> list[dict]:
        out = []
        for i in range(self.lines.rowCount()):
            line = {}
            for j, (key, label) in enumerate(LINE_COLS):
                w = self.lines.cellWidget(i, j)
                cell = self.lines.item(i, j)
                text = w.currentData() if w else (cell.text() if cell else "")
                if key in ("rate", "pitch", "pause_after", "intensity"):
                    try:
                        line[key] = float(str(text).replace(",", ".") or 0)
                    except ValueError:
                        raise ValueError(tr("Line {n}: “{field}” must be a number.", n=i + 1, field=tr(label)))
                else:
                    line[key] = str(text).strip()
            out.append(line)
        return out

    def _apply_lines(self):
        try:
            self.recipe["lines"] = self._read_lines()
        except ValueError as e:
            return self._status(str(e), True)
        self._render_now()

    def _add_line(self):
        try:
            lines = self._read_lines()
        except ValueError as e:
            return self._status(str(e), True)
        last = lines[-1] if lines else {"voice": self.voices[0]["name"] if self.voices else ""}
        lines.append({"speaker": last.get("speaker", ""), "voice": last.get("voice", ""), "text": "",
                      "rate": 175, "pitch": 0, "emotion": "neutral", "intensity": 0.6, "effect": "none",
                      "pause_after": 0.3})
        self.recipe["lines"] = lines
        self._fill_lines()

    def _del_line(self):
        row = self.lines.currentRow()
        if row < 0:
            return self._status(tr("Select the line to delete first."), True)
        try:
            lines = self._read_lines()
        except ValueError as e:
            return self._status(str(e), True)
        del lines[row]
        self.recipe["lines"] = lines
        self._fill_lines()

    def _apply_code(self):
        self.recipe["code"] = self.code_edit.toPlainText()
        self._render_now()

    # ================================================================ rendering
    def _render_now(self, extra_takes: int = 0):
        """Re-render the recipe being edited and update its library item."""
        if self.item is None:
            return
        if self.rendering:
            self.render_pending = True
            return
        self.rendering = True
        item, recipe = self.item, copy.deepcopy(self.recipe)
        takes = (len(item.get("files") or []) or 1) + extra_takes
        w = Worker(lambda: render_audios(item["type"], recipe, takes), self)
        w.done.connect(lambda audios: self._render_done(item, recipe, audios))
        w.failed.connect(self._render_failed)
        self._start(w)

    def _render_done(self, item, recipe, audios):
        self.rendering = False
        self.lib.update(item, recipe, audios)
        self.known = self._snapshot()
        if self.item is not None and self.item["id"] == item["id"]:
            added = len(audios) > len(self.audios)
            self.item, self.audios = item, audios
            if self.take_box.count() != len(audios):
                self._fill_takes(len(audios) - 1 if added else self.take_box.currentIndex())
            take = max(0, min(self.take_box.currentIndex(), len(audios) - 1))
            self._show_wave(take)
            notes = voice.take_warnings()
            if notes:
                self._status(notes[0], True)
            elif not self.busy:
                self._status(tr("Updated: {length}", length=i18n.seconds(len(audios[take]) / engine.SR)))
            if self.auto_box.isChecked():
                self._play()
        self._update_row(item)
        if self.render_pending:
            self.render_pending = False
            self._render_now()

    def _render_failed(self, message: str):
        self.rendering = False
        self.render_pending = False
        self._status(message, True)

    def _update_row(self, item):
        for i in range(self.list.count()):
            row = self.list.item(i)
            if row.data(Qt.UserRole) == item["id"]:
                row.setText(item["name"])
                row.setData(theme.ITEM_ROLE, dict(item))

    def _new_take(self):
        if self.item is None or self.item["type"] != "sfx":
            return
        if len(self.item.get("files") or []) >= 8:
            return self._status(tr("A sound can have at most 8 takes."), True)
        self._render_now(extra_takes=1)

    def _start(self, worker: Worker):
        self.workers.add(worker)
        worker.finished.connect(lambda: self.workers.discard(worker))
        worker.start()

    # ================================================================== playback
    def _play(self):
        if self.item is None or not self.item.get("files"):
            return
        take = max(0, min(self.take_box.currentIndex(), len(self.item["files"]) - 1))
        path = self.item["files"][take]
        if not Path(path).is_file():
            return self._status(tr("The audio file is missing."), True)
        self.effect.stop()
        self.effect.setSource(QUrl.fromLocalFile(path))
        self.effect.setLoopCount(QSoundEffect.Infinite if self.loop_box.isChecked() else 1)
        self.effect.setVolume(1.0)
        self.effect.play()
        self.wave.start(self.loop_box.isChecked())

    # ================================================================== presets
    def _status(self, text: str, error: bool = False):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {theme.BAD if error else theme.INK};")

    def _set_busy(self, on: bool, label: str = ""):
        self.busy = on
        for b in self.job_buttons:
            b.setEnabled(not on)
        self.progress.setRange(0, 0 if on else 1)
        if on:
            self._status(label)

    def _generate(self, label: str, kind_of: str, recipe: dict, request: str, takes: int = 1):
        """Render a preset recipe in the background and add it to the library."""
        if self.busy:
            return
        started = time.time()

        def job():
            count = 3 if kind_of == "sfx" and recipe.get("kind") == "set" and takes < 2 else takes
            return self.lib.add(kind_of, recipe, render_audios(kind_of, recipe, count), request=request)["id"]

        def finished(sound_id):
            self._set_busy(False)
            self.item = None
            self._refresh_library(sound_id)
            notes = voice.take_warnings()
            self._status(notes[0] if notes else tr("Ready in {length}.", length=i18n.seconds(time.time() - started, 1)),
                         bool(notes))
            if self.auto_box.isChecked():
                self._play()

        def failed(message):
            self._set_busy(False)
            self._status(message, True)

        self._set_busy(True, label)
        w = Worker(job, self)
        w.done.connect(finished)
        w.failed.connect(failed)
        self._start(w)

    def _make_sfx(self):
        category = self.sfx_category.currentData() or random.choice(list(presets.CATEGORIES))
        recipe = presets.sfx(category, self.sfx_style.currentData(), self.sfx_duration.value(),
                             self.sfx_kind.currentData(), seed=random.randrange(10**9))
        self._generate(tr("Generating…"), "sfx", recipe,
                       tr("Preset: {name}", name=tr(presets.CATEGORIES[category])), self.sfx_takes.value())

    def _make_music(self):
        mood = self.mus_mood.currentData() or random.choice(list(presets.MOODS))
        recipe = presets.music(mood, self.mus_style.currentData(),
                               int(self.mus_bars.currentData()), self.mus_bpm.value(),
                               self.mus_kind.currentData() == "loop", seed=random.randrange(10**9))
        self._generate(tr("Generating…"), "music", recipe, tr("Preset: {name}", name=tr(presets.MOODS[mood])))

    def _make_voice(self):
        names = [v["name"] for v in self._voices_for_language()]
        if not names:
            return self._status(tr("No voice is installed for this language."), True)
        chosen = self.voc_voice.currentData()
        if chosen in names:  # the chosen voice speaks first; other speakers take the rest in order
            names = [chosen] + [n for n in names if n != chosen]
        text = self.voc_text.toPlainText()
        typed = {tr(label): key for key, label in EMOTION_LABEL.items()}  # "(kızgın)" works as well as "(angry)"
        story = presets.scene(text, names[:4], self.voc_effect.currentData() or "none",
                              emotion=self.voc_emotion.currentData(), emotion_names=typed)
        if not story["lines"]:
            return self._status(tr("Write at least one line first."), True)
        self._generate(tr("Reading…"), "voice", story, text.strip()[:200])

    # ============================================================ export / delete
    def _selected_items(self) -> list[dict]:
        ids = [r.data(Qt.UserRole) for r in self.list.selectedItems()]
        return [i for i in (self.lib.get(x) for x in ids) if i]

    def _export(self):
        items = self._selected_items()
        if not items:
            return self._status(tr("Select the sounds to export in the library first."), True)
        start = self.settings.value("export_dir", "") or str(Path.home())
        dest = QFileDialog.getExistingDirectory(self, tr("Folder to copy the sounds into"), start)
        if not dest:
            return
        fmt = self.export_fmt.currentData()
        self.settings.setValue("export_dir", dest)
        self.settings.setValue("export_fmt", fmt)
        try:
            manifest = self.lib.export(items, dest, fmt)
        except (OSError, RuntimeError) as e:
            return self._status(tr("Could not export: {error}", error=e), True)
        self._status(tr("Exported {n} sounds to {folder} (manifest: {manifest})", n=len(items), folder=dest,
                        manifest=manifest.name))

    def _delete(self):
        items = self._selected_items()
        if not items:
            return
        names = ", ".join(i["name"] for i in items[:5]) + (" …" if len(items) > 5 else "")
        question = tr("Delete {n} sounds from the library?", n=len(items)) + "\n" + names
        if QMessageBox.question(self, tr("Delete"), question) != QMessageBox.Yes:
            return
        self.effect.stop()
        for it in items:
            self.lib.delete(it["id"])
        self.item = self.recipe = None
        self.audios = []
        self.wave.set_audio(None)
        self._enable_detail(False)
        self._refresh_library()

    def closeEvent(self, event):
        """Leave nothing running. A worker may be waiting on a child that takes minutes (an
        assistant handling a request); a thread still running when Qt destroys it aborts the
        whole program, so the children are stopped first and every worker is seen out."""
        self.watch.stop()
        self.render_timer.stop()
        self.effect.stop()
        if self.workers:
            procs.stop_all()
        for w in list(self.workers):
            if not w.wait(8000):
                w.terminate()  # last resort for work that will not let go
                w.wait(2000)
        self.workers.clear()
        super().closeEvent(event)


def main() -> int:
    theme.identify_process()
    app = QApplication(sys.argv)
    settings = QSettings(*SETTINGS)
    i18n.set_language(i18n.initial_language(settings.value("language", None)))
    app.setApplicationName("Sound Workshop")
    app.setApplicationDisplayName("Sound Workshop")
    theme.apply(app)
    windows: list[MainWindow] = []

    def open_window(geometry=None):
        win = MainWindow()
        win.language_requested.connect(switch_language)
        if geometry is not None:
            win.restoreGeometry(geometry)
        win.show()
        windows.append(win)

    def switch_language(code: str):
        if windows[-1].workers:
            return
        # The interface is rebuilt in the new language; sounds live in the library, so nothing is lost.
        old = windows.pop()
        settings.setValue("language", code)
        i18n.set_language(code)
        open_window(old.saveGeometry())
        old.close()
        old.deleteLater()

    open_window()
    return app.exec()
