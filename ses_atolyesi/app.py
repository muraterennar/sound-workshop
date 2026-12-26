"""Ses Atölyesi: oyun sesi isteğini Claude'a gönderir, sonucu çalar ve düzenletir."""
from __future__ import annotations

import copy
import json
import sys
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QEvent, QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtMultimedia import QSoundEffect
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QCheckBox, QComboBox, QDoubleSpinBox, QFileDialog,
    QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QListWidget,
    QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton,
    QScrollArea, QSlider, QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem, QTabWidget,
    QVBoxLayout, QWidget,
)

from . import __version__, claude_bridge, engine, freecode, mcp_setup, prompts, theme, voice
from .library import Library

TYPE_LABEL = {"sfx": "Efekt", "music": "Müzik", "voice": "Seslendirme", "code": "Serbest"}
KIND_LABEL = {"one-shot": "tek seferlik", "set": "set", "loop": "döngü"}
LAYER_COLS = [("wave", "Dalga"), ("start", "Başlangıç"), ("duration", "Süre"), ("freq", "Frekans"),
              ("freq_end", "Bitiş frek."), ("volume", "Seviye"), ("attack", "Atak"), ("decay", "Sönüm"),
              ("sustain", "Tutma"), ("release", "Bırakma"), ("filter", "Filtre"), ("cutoff", "Kesim")]
LINE_COLS = [("speaker", "Konuşan"), ("voice", "Ses"), ("text", "Metin"), ("rate", "Hız"),
             ("pitch", "Perde"), ("effect", "Efekt"), ("pause_after", "Ara (sn)")]


def render_audios(kind_of: str, recipe: dict, takes: int = 1) -> list:
    """Bir kütüphane öğesinin bütün çekimlerini üretir."""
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
        except (claude_bridge.ClaudeError, engine.RecipeError, voice.VoiceError) as e:
            self.failed.emit(str(e))
        except Exception as e:  # beklenmeyen hata: ayrıntı terminale, özeti ekrana
            traceback.print_exc()
            self.failed.emit(f"Beklenmeyen hata ({type(e).__name__}): {e}")


def _combo(options, current=None):
    c = QComboBox()
    c.addItems(options)
    if current in options:
        c.setCurrentText(current)
    return c


class MainWindow(QMainWindow):
    def __init__(self, library: Library | None = None):
        super().__init__()
        self.setWindowTitle(f"Ses Atölyesi {__version__}")
        self.resize(1400, 860)
        self.lib = library or Library()
        self.settings = QSettings("ses-atolyesi", "ses-atolyesi")
        self.workers: set[Worker] = set()
        self.item: dict | None = None
        self.recipe: dict | None = None
        self.audios: list = []
        self.busy = False            # Claude isteği sürüyor
        self.rendering = False
        self.render_pending = False
        self.loading = False         # arayüz doldurulurken değişiklik sinyallerini yut
        self.started = 0.0
        self.effect = QSoundEffect(self)
        try:
            self.voices = voice.list_voices()
        except voice.VoiceError:
            self.voices = []

        self.render_timer = QTimer(self, singleShot=True, interval=250)
        self.render_timer.timeout.connect(lambda: self._render_now())
        self.clock = QTimer(self, interval=500)
        self.clock.timeout.connect(self._tick)
        self.known_ids: set[str] = set()
        self.watch = QTimer(self, interval=3000)  # başka oturumdan (MCP) eklenen sesleri yakala
        self.watch.timeout.connect(self._check_library)
        self.watch.start()

        split = QSplitter(Qt.Horizontal)
        split.addWidget(self._build_request_panel())
        split.addWidget(self._build_library_panel())
        split.addWidget(self._build_detail_panel())
        split.setSizes([370, 280, 750])
        split.setChildrenCollapsible(False)
        split.setStretchFactor(2, 1)  # pencere büyüyünce yer ayrıntı paneline gitsin
        split.widget(0).setMaximumWidth(440)
        split.widget(1).setMaximumWidth(380)
        self.setCentralWidget(split)
        self.effect.playingChanged.connect(self._playing_changed)
        QShortcut(QKeySequence("Ctrl+Return"), self, activated=self._send_current)
        self._refresh_library()
        if not claude_bridge.find_claude():
            self._status("`claude` komutu bulunamadı: istek gönderilemez. Claude Code kurulu olmalı.", True)

    # ================================================================ sol panel
    def _skill_badge(self, mode: str) -> QLabel:
        names = prompts.MODE_SKILLS[mode]
        ok = all(prompts.skill_status(n) for n in names)
        dot = f'<span style="color:{theme.OK if ok else theme.WARN}">●</span> '
        lab = QLabel(dot + ("Kurallar: " if ok else "Skill bulunamadı: ") + " + ".join(names))
        lab.setObjectName("skill" if ok else "skillMissing")
        lab.setToolTip(f"Kurallar her istekte {prompts.SKILLS_DIR} klasöründen okunur.\n"
                       "Ses Mirli ile değil, bu uygulamanın motoruyla üretilir.")
        return lab

    def _request_box(self, placeholder: str) -> QPlainTextEdit:
        box = QPlainTextEdit()
        box.setPlaceholderText(placeholder)
        box.setMinimumHeight(120)
        return box

    def _send_button(self, text: str, slot) -> QPushButton:
        b = QPushButton(text)
        b.setObjectName("primary")
        b.clicked.connect(slot)
        b.setToolTip("⌘↩ ile de gönderilir")
        self.send_buttons.append(b)
        return b

    def _build_request_panel(self) -> QWidget:
        self.send_buttons: list[QPushButton] = []
        tabs = self.tabs = QTabWidget()

        # ---- Efekt
        w, form = QWidget(), QFormLayout()
        self.sfx_category = _combo(["Otomatik", "Arayüz (tık, onay, hata)", "Toplama / ödül", "Zıplama / hareket",
                                    "Darbe / vuruş", "Atış / lazer", "Patlama", "Adım", "Kapı / mekanik",
                                    "Makine / cihaz", "Alarm / uyarı", "Ambiyans"])
        self.sfx_style = _combo(["Otomatik", "8-bit retro", "Yumuşak / modern", "Karanlık / korku",
                                 "Bilim kurgu", "Çizgi film"])
        self.sfx_kind = _combo(["Otomatik", "Tek seferlik", "Set (rastgele seçilen çekimler)", "Döngü"])
        self.sfx_duration = QDoubleSpinBox(minimum=0, maximum=30, singleStep=0.1, decimals=1)
        self.sfx_duration.setSpecialValueText("Otomatik")
        self.sfx_duration.setSuffix(" sn")
        self.sfx_takes = QSpinBox(minimum=1, maximum=6)
        self.sfx_free = QCheckBox("Serbest mod (Claude her ses için özel kod yazar; daha yavaş)")
        self.sfx_text = self._request_box(
            "Sesi anlat: malzeme + eylem + mekân.\nÖrn: metal kasa çekmecesi açılıyor, küçük dükkân, kısa çınlama")
        for label, widget in [("Kategori", self.sfx_category), ("Stil", self.sfx_style),
                              ("Tür", self.sfx_kind), ("Süre", self.sfx_duration),
                              ("Çekim sayısı", self.sfx_takes)]:
            form.addRow(label, widget)
        lay = QVBoxLayout(w)
        lay.addWidget(self._skill_badge("sfx"))
        lay.addLayout(form)
        lay.addWidget(self.sfx_free)
        lay.addWidget(self.sfx_text, 1)
        lay.addWidget(self._send_button("Claude'a gönder", self._send_sfx))
        tabs.addTab(w, "Efekt")

        # ---- Müzik
        w, form = QWidget(), QFormLayout()
        self.mus_mood = _combo(["Otomatik", "Sakin", "Gergin / tekinsiz", "Neşeli", "Hüzünlü", "Aksiyon",
                                "Gizemli", "Zafer"])
        self.mus_style = _combo(["Otomatik", "Chiptune (8-bit)", "Ambient pad", "Korku drone", "Lo-fi",
                                 "Synthwave"])
        self.mus_kind = _combo(["Döngü", "Kısa jingle (tek seferlik)"])
        self.mus_bars = _combo(["Otomatik", "4", "8", "16"])
        self.mus_bpm = QSpinBox(minimum=0, maximum=240, singleStep=5)
        self.mus_bpm.setSpecialValueText("Otomatik")
        self.mus_text = self._request_box("Müziği anlat.\nÖrn: gece vardiyası, boş dükkân, yavaş ve biraz tekinsiz")
        for label, widget in [("Ruh hali", self.mus_mood), ("Stil", self.mus_style), ("Tür", self.mus_kind),
                              ("Uzunluk (bar)", self.mus_bars), ("Tempo (BPM)", self.mus_bpm)]:
            form.addRow(label, widget)
        lay = QVBoxLayout(w)
        lay.addWidget(self._skill_badge("music"))
        note = QLabel("Müzik için ayrı bir skill yok; soundbox-sfx kuralları uygulanır.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addLayout(form)
        lay.addWidget(self.mus_text, 1)
        lay.addWidget(self._send_button("Claude'a gönder", self._send_music))
        tabs.addTab(w, "Müzik")

        # ---- Seslendirme
        w, form = QWidget(), QFormLayout()
        self.voc_lang = _combo(["Türkçe", "English"])
        self.voc_mode = _combo(["Repliklerimi aynen oku", "Sahneyi Claude yazsın"])
        self.voc_effect = _combo(["Otomatik", *voice.EFFECTS])
        self.voc_text = self._request_box(
            "Replikleri yaz (Konuşan: metin) ya da sahneyi anlat.\nÖrn:\nKasiyer: Kapatıyoruz.\nMüşteri: Bir şey daha alacaktım.")
        self.voc_voices = QLabel()
        self.voc_voices.setObjectName("muted")
        self.voc_voices.setWordWrap(True)
        self.voc_lang.currentTextChanged.connect(self._show_voices)
        for label, widget in [("Dil", self.voc_lang), ("Kip", self.voc_mode), ("Efekt", self.voc_effect)]:
            form.addRow(label, widget)
        lay = QVBoxLayout(w)
        lay.addWidget(self._skill_badge("voice"))
        lay.addLayout(form)
        lay.addWidget(self.voc_voices)
        lay.addWidget(self.voc_text, 1)
        lay.addWidget(self._send_button("Claude'a gönder", self._send_voice))
        tabs.addTab(w, "Seslendirme")
        self._show_voices()

        # ---- Proje ses geçişi
        w, form = QWidget(), QFormLayout()
        self.pass_dir = QLineEdit(self.settings.value("pass_dir", ""))
        self.pass_dir.setPlaceholderText("Oyun projesinin klasörü")
        pick = QPushButton("Seç…")
        pick.clicked.connect(self._pick_project)
        row = QHBoxLayout()
        row.addWidget(self.pass_dir, 1)
        row.addWidget(pick)
        self.pass_max = QSpinBox(minimum=3, maximum=30, value=12)
        self.pass_text = self._request_box(
            "İsteğe bağlı not.\nÖrn: yalnızca müşteri ve kasa etkileşimleri; ambiyans istemiyorum")
        form.addRow("Proje", row)
        form.addRow("En çok ses", self.pass_max)
        lay = QVBoxLayout(w)
        lay.addWidget(self._skill_badge("pass"))
        note = QLabel("Claude projeyi yalnızca okur (dosya değiştirmez), ses gereken anları listeler ve "
                      "hepsini üretir. Beğenmediklerini silip kalanları oyuna aktarırsın.")
        note.setObjectName("muted")
        note.setWordWrap(True)
        lay.addWidget(note)
        lay.addLayout(form)
        lay.addWidget(self.pass_text, 1)
        lay.addWidget(self._send_button("Projeyi tara ve sesleri üret", self._send_pass))
        tabs.addTab(w, "Proje geçişi")
        tabs.addTab(self._build_mcp_tab(), "MCP")

        self.model = _combo(list(claude_bridge.MODELS), self.settings.value("model", ""))
        self.model.currentTextChanged.connect(lambda t: self.settings.setValue("model", t))
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1)
        self.status = QLabel("Hazır.")
        self.status.setWordWrap(True)
        self.notes = QPlainTextEdit(readOnly=True)
        self.notes.setPlaceholderText("Claude'un notları burada görünür.")
        self.notes.setMaximumHeight(130)

        panel = QWidget()
        lay = QVBoxLayout(panel)
        lay.addWidget(tabs, 1)
        mrow = QHBoxLayout()
        mrow.addWidget(QLabel("Model"))
        mrow.addWidget(self.model, 1)
        lay.addLayout(mrow)
        lay.addWidget(self.progress)
        lay.addWidget(self.status)
        lay.addWidget(self.notes)
        return panel

    # ---- MCP sekmesi: başka Claude oturumlarına bağlama bilgileri
    def _copy_box(self, text: str, height: int) -> QWidget:
        box = QPlainTextEdit(text, readOnly=True)
        box.setObjectName("code")
        box.setFixedHeight(height)
        btn = QPushButton("Kopyala")
        btn.clicked.connect(lambda: (QApplication.clipboard().setText(box.toPlainText()),
                                     self._status("Panoya kopyalandı.")))
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(box)
        lay.addWidget(btn, 0, Qt.AlignRight)
        return w

    def _build_mcp_tab(self) -> QWidget:
        def heading(text):
            lab = QLabel(text)
            lab.setObjectName("sub")
            return lab

        def note(text):
            lab = QLabel(text)
            lab.setObjectName("muted")
            lab.setWordWrap(True)
            return lab

        self.mcp_state = QLabel()
        self.mcp_state.setWordWrap(True)
        self.mcp_skill = QLabel()
        self.mcp_skill.setWordWrap(True)
        self.mcp_connect = QPushButton("Claude Code'a bağla")
        self.mcp_connect.setObjectName("primary")
        self.mcp_connect.clicked.connect(self._mcp_connect)
        recheck = QPushButton("Durumu yenile")
        recheck.clicked.connect(self._mcp_refresh)
        row = QHBoxLayout()
        row.addWidget(self.mcp_connect, 1)
        row.addWidget(recheck)

        tools = QPlainTextEdit("\n".join(f"{n}\n    {d}" for n, d in mcp_setup.TOOLS), readOnly=True)

        w = QWidget()
        lay = QVBoxLayout(w)
        lay.addWidget(note("MCP, bu aracı başka Claude oturumlarına açar: herhangi bir projede "
                           "Claude'a “zıplama sesi yap” dersin, ses burada üretilir ve kütüphaneye düşer."))
        lay.addWidget(heading("Durum"))
        lay.addWidget(self.mcp_state)
        lay.addWidget(self.mcp_skill)
        lay.addLayout(row)
        lay.addWidget(heading("Elle bağlamak için (Terminal)"))
        lay.addWidget(self._copy_box(mcp_setup.add_command(), 84))
        lay.addWidget(heading("Başka istemciler (Claude Desktop, Cursor…)"))
        lay.addWidget(note("Bu bölümü istemcinin MCP ayar dosyasına ekle. Claude Desktop'ta: "
                           "Ayarlar > Geliştirici > Yapılandırmayı Düzenle."))
        lay.addWidget(self._copy_box(mcp_setup.json_config(), 150))
        lay.addWidget(heading("Bağlandıktan sonra"))
        lay.addWidget(note("Yeni bir Claude Code oturumu aç ve ne istediğini yaz; /ses-atolyesi ile de "
                           "çağırabilirsin. Bağlantıyı kontrol etmek için oturumda /mcp yaz."))
        lay.addWidget(heading("Araçlar"))
        tools.setMinimumHeight(170)
        lay.addWidget(tools, 1)
        self._mcp_refresh()
        scroll = QScrollArea()  # uzun sekme pencereyi büyütmesin
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setWidget(w)
        return scroll

    def _mcp_refresh(self):
        state, text = mcp_setup.status()
        color = {"connected": theme.OK, "stale": theme.WARN, "missing": theme.BAD}[state]
        self.mcp_state.setText(("● " if state == "connected" else "○ ") + text)
        self.mcp_state.setStyleSheet(f"color: {color};")
        self.mcp_connect.setText("Yeniden bağla" if state != "missing" else "Claude Code'a bağla")
        skill, text = mcp_setup.skill_status()
        self.mcp_skill.setText(("● " if skill == "installed" else "○ ") + text)
        self.mcp_skill.setStyleSheet(f"color: {theme.OK if skill == 'installed' else theme.WARN};")
        if state == "connected" and skill != "installed":
            self.mcp_connect.setText("Skill'i kur")

    def _mcp_connect(self):
        self.mcp_connect.setEnabled(False)
        self._status("Claude Code'a bağlanıyor…")
        skill_only = mcp_setup.status()[0] == "connected" and mcp_setup.skill_status()[0] != "installed"
        w = Worker(mcp_setup.install_skill if skill_only else mcp_setup.connect, self)
        w.done.connect(lambda msg: (self._status(msg), self._mcp_refresh(), self.mcp_connect.setEnabled(True)))
        w.failed.connect(lambda msg: (self._status(msg, True), self.mcp_connect.setEnabled(True)))
        self._start(w)

    def _show_voices(self):
        names = [v["name"] for v in self._voices_for_language()]
        shown = ", ".join(names[:8]) + (" …" if len(names) > 8 else "")
        self.voc_voices.setText(f"Kurulu sesler: {shown}" if names else
                                "Bu dil için kurulu ses yok (Sistem Ayarları > Erişilebilirlik > Sesli İçerik).")

    def _voices_for_language(self) -> list[dict]:
        prefix = "tr_" if self.voc_lang.currentText() == "Türkçe" else "en_"
        return [v for v in self.voices if v["locale"].startswith(prefix)]

    def _pick_project(self):
        d = QFileDialog.getExistingDirectory(self, "Oyun projesi", self.pass_dir.text() or str(Path.home()))
        if d:
            self.pass_dir.setText(d)
            self.settings.setValue("pass_dir", d)

    # ============================================================= orta panel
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
        self.search.setPlaceholderText("Kütüphanede ara")
        self.search.setClearButtonEnabled(True)
        self.search.textChanged.connect(self._filter_library)
        self.lib_empty = QLabel()
        self.lib_empty.setObjectName("muted")
        self.lib_empty.setWordWrap(True)
        self.lib_empty.setAlignment(Qt.AlignCenter)
        self.lib_empty.setContentsMargins(24, 0, 24, 0)
        self.lib_stack = QStackedWidget()
        self.lib_stack.addWidget(self.list)
        self.lib_stack.addWidget(self.lib_empty)
        self.lib_count = QLabel()
        self.lib_count.setObjectName("muted")
        self.export_fmt = _combo(["wav", "ogg", "mp3"], self.settings.value("export_fmt", "wav"))
        self.export_fmt.setToolTip("Unity ve Unreal için wav, Godot ve web için ogg")
        self.export_btn = QPushButton("Seçilenleri oyuna aktar…")
        self.export_btn.clicked.connect(self._export)
        self.delete_btn = QPushButton("Sil")
        self.delete_btn.clicked.connect(self._delete)
        panel = QWidget()
        lay = QVBoxLayout(panel)
        head = QLabel("Kütüphane")
        head.setObjectName("section")
        hrow = QHBoxLayout()
        hrow.addWidget(head)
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

    def _filter_library(self):
        words = self.search.text().lower().split()
        shown = 0
        for i in range(self.list.count()):
            row = self.list.item(i)
            it = row.data(theme.ITEM_ROLE) or {}
            hay = " ".join([str(it.get(k, "")) for k in ("name", "description", "request", "group")]
                           + [TYPE_LABEL.get(it.get("type", ""), "")]).lower()
            hide = not all(w in hay for w in words)
            row.setHidden(hide)
            shown += not hide
        total = self.list.count()
        self.lib_count.setText(f"{shown} / {total} ses" if words else (f"{total} ses" if total else ""))
        if total == 0:
            self.lib_empty.setText("Kütüphane boş.\nSoldan ilk sesini iste; ürettiklerin burada birikir.")
        elif shown == 0:
            self.lib_empty.setText(f"“{self.search.text().strip()}” ile eşleşen ses yok.")
        self.lib_stack.setCurrentIndex(1 if shown == 0 else 0)
        has = total > 0
        self.export_btn.setEnabled(has)
        self.delete_btn.setEnabled(has)

    def eventFilter(self, obj, event):
        if obj is self.list and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Space:
            self._toggle_play()
            return True
        return super().eventFilter(obj, event)

    def _check_library(self):
        if self.busy or self.rendering:
            return
        ids = {p.name for p in self.lib.root.iterdir() if (p / "item.json").is_file()}
        if ids != self.known_ids:
            current = self.item["id"] if self.item else None
            if current in ids:  # seçili ses duruyor: listeyi yenile, düzenlemeyi bozma
                self.loading = True
                self._refresh_library()
                for i in range(self.list.count()):
                    if self.list.item(i).data(Qt.UserRole) == current:
                        self.list.setCurrentRow(i)
                self.loading = False
            else:
                self.item = None
                self._refresh_library()

    def _refresh_library(self, select: str | None = None, select_many: list[str] | None = None):
        self.loading = True
        self.list.clear()
        target = None
        items = self.lib.items()
        self.known_ids = {it["id"] for it in items}
        for it in items:
            row = QListWidgetItem(it["name"])
            row.setData(Qt.UserRole, it["id"])
            row.setData(theme.ITEM_ROLE, it)
            row.setToolTip(it.get("description", ""))
            self.list.addItem(row)
            if it["id"] == select:
                target = row
            if select_many and it["id"] in select_many:
                row.setSelected(True)
        self.loading = False
        self._filter_library()
        if target is not None:
            self.list.setCurrentItem(target)
        elif self.item is None and self.list.count() and not select_many:
            self.list.setCurrentRow(0)

    # =============================================================== sağ panel
    def _build_detail_panel(self) -> QWidget:
        self.d_title = QLabel()
        self.d_title.setObjectName("title")
        self.d_chip = QLabel()
        self.d_chip.setObjectName("chip")
        self.d_desc = QLabel("")
        self.d_desc.setObjectName("muted")
        self.d_desc.setWordWrap(True)
        head = QHBoxLayout()
        head.addWidget(self.d_title)
        head.addWidget(self.d_chip, 0, Qt.AlignVCenter)
        head.addStretch(1)
        self.wave = theme.Screen()
        self.wave.clicked.connect(self._toggle_play)

        self.play_btn = QPushButton("Çal")
        self.play_btn.setMinimumWidth(84)
        self.play_btn.setToolTip("Boşluk tuşu da çalar ve durdurur")
        self.play_btn.clicked.connect(self._toggle_play)
        self.loop_box = QCheckBox("Döngüde çal")
        self.loop_box.toggled.connect(lambda _: self._play() if self.effect.isPlaying() else None)
        self.auto_box = QCheckBox("Değişince çal")
        self.auto_box.setChecked(True)
        self.take_box = QComboBox()
        self.take_box.currentIndexChanged.connect(self._on_take)
        self.take_btn = QPushButton("Yeni çekim ekle")
        self.take_btn.setToolTip("Aynı sesin biraz farklı bir çekimini ekler; adım, vuruş gibi setler için.")
        self.take_btn.clicked.connect(self._new_take)
        trans = QHBoxLayout()
        for wdg in (self.play_btn, self.loop_box, self.auto_box):
            trans.addWidget(wdg)
        trans.addStretch(1)
        trans.addWidget(self.take_box)
        trans.addWidget(self.take_btn)

        # ---- sentez sayfası: hızlı ayarlar + katmanlar + JSON
        self.sliders: dict[str, tuple[QSlider, QLabel, float, str]] = {}
        quick_head = QHBoxLayout()
        quick_label = QLabel("Hızlı ayar")
        quick_label.setObjectName("sub")
        quick_note = QLabel("Claude'a sormadan, anında")
        quick_note.setObjectName("muted")
        reset = QPushButton("Sıfırla")
        reset.setObjectName("link")
        reset.setCursor(Qt.PointingHandCursor)
        reset.clicked.connect(self._reset_sliders)
        quick_head.addWidget(quick_label)
        quick_head.addWidget(quick_note)
        quick_head.addStretch(1)
        quick_head.addWidget(reset)
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        for n, (key, label, lo, hi, scale, unit) in enumerate([
                ("transpose", "Perde", -24, 24, 1, "yarım ton"), ("time_scale", "Uzunluk", 25, 400, 100, "×"),
                ("gain", "Seviye", 5, 100, 100, ""), ("reverb", "Yankı", 0, 100, 100, "")]):
            s = QSlider(Qt.Horizontal, minimum=lo, maximum=hi)
            s.setAccessibleName(label)
            val = QLabel()
            val.setObjectName("value")
            val.setMinimumWidth(86)
            s.valueChanged.connect(lambda v, k=key: self._slider_changed(k, v))
            col = (n % 2) * 3
            grid.addWidget(QLabel(label), n // 2, col)
            grid.addWidget(s, n // 2, col + 1)
            grid.addWidget(val, n // 2, col + 2)
            self.sliders[key] = (s, val, scale, unit)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(4, 1)

        self.table = QTableWidget()
        self.table.itemChanged.connect(self._table_changed)
        self.table.verticalHeader().setDefaultSectionSize(30)
        self.json_edit = QPlainTextEdit()
        self.json_edit.setObjectName("code")
        apply_json = QPushButton("Tarifi uygula")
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
        self.edit_tabs.addTab(tw, "Katmanlar")
        self.edit_tabs.addTab(jw, "Tarif (JSON)")
        synth = QWidget()
        sl = QVBoxLayout(synth)
        sl.setContentsMargins(0, 6, 0, 0)
        sl.addLayout(quick_head)
        sl.addLayout(grid)
        sl.addSpacing(6)
        sl.addWidget(self.edit_tabs, 1)

        # ---- seslendirme sayfası
        # ---- seslendirme sayfası
        self.lines = QTableWidget()
        self.lines.verticalHeader().setDefaultSectionSize(30)
        reread = QPushButton("Yeniden oku")
        reread.clicked.connect(lambda: self._apply_lines())
        add_line = QPushButton("Replik ekle")
        add_line.clicked.connect(self._add_line)
        del_line = QPushButton("Repliği sil")
        del_line.clicked.connect(self._del_line)
        vrow = QHBoxLayout()
        vrow.addWidget(add_line)
        vrow.addWidget(del_line)
        vrow.addStretch(1)
        vrow.addWidget(reread)
        voc = QWidget()
        vl = QVBoxLayout(voc)
        vl.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("Perde yarım ton cinsindendir (−4 daha kalın, +3 daha ince). Değişiklikten sonra “Yeniden oku”.")
        hint.setObjectName("muted")
        hint.setWordWrap(True)
        vl.addWidget(hint)
        vl.addWidget(self.lines, 1)
        vl.addLayout(vrow)

        # ---- serbest mod sayfası
        self.code_edit = QPlainTextEdit()
        self.code_edit.setObjectName("code")
        rerun = QPushButton("Kodu çalıştır")
        rerun.clicked.connect(self._apply_code)
        code = QWidget()
        cl = QVBoxLayout(code)
        cl.setContentsMargins(0, 0, 0, 0)
        hint = QLabel("Claude'un bu ses için yazdığı kod. Ağ erişimi olmayan bir kum havuzunda çalışır.")
        hint.setObjectName("muted")
        cl.addWidget(hint)
        cl.addWidget(self.code_edit, 1)
        cl.addWidget(rerun, 0, Qt.AlignRight)

        self.pages = QStackedWidget()
        for page in (synth, voc, code):
            self.pages.addWidget(page)

        self.refine_text = QLineEdit()
        self.refine_text.setPlaceholderText("Claude'a düzeltme yaz: daha tok olsun, sonu daha kısa, ikinci nota daha ince…")
        self.refine_text.returnPressed.connect(self._refine)
        self.refine_btn = self._send_button("Claude düzeltsin", self._refine)
        self.refine_btn.setToolTip("Düzeltilmiş sürüm yeni bir ses olarak eklenir; bu sürüm de kalır.")
        rrow = QHBoxLayout()
        rrow.addWidget(self.refine_text, 1)
        rrow.addWidget(self.refine_btn)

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
        title = QLabel("Henüz seçili ses yok")
        title.setObjectName("emptyTitle")
        text = QLabel("Soldan türü seç, sesi anlat ve Claude'a gönder. Ses burada dalga formuyla açılır; "
                      "kaydırıcılarla anında değiştirir, olmadıysa Claude'a düzelttirirsin.")
        text.setWordWrap(True)
        text.setMaximumWidth(460)
        start = QLabel("Bir örnekle başla")
        start.setObjectName("sub")
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(40, 0, 40, 0)
        lay.addStretch(2)
        lay.addWidget(title)
        lay.addWidget(text)
        lay.addSpacing(18)
        lay.addWidget(start)
        for tab, example in [(0, "Bozuk para toplama, iki yükselen nota, 8-bit"),
                             (0, "Ahşap kapı gıcırdayarak açılıyor, küçük oda"),
                             (0, "Menüde gezinme tıkı, yumuşak ve kısa"),
                             (1, "Gece vardiyası için sakin, biraz tekinsiz bir döngü")]:
            b = QPushButton(example)
            b.setObjectName("example")
            b.setMaximumWidth(460)
            b.setToolTip("İsteği sol tarafa yazar; göndermeden önce değiştirebilirsin.")
            b.clicked.connect(lambda _=False, t=tab, e=example: self._use_example(t, e))
            lay.addWidget(b)
        lay.addStretch(3)
        return w

    def _use_example(self, tab: int, text: str):
        box = self.sfx_text if tab == 0 else self.mus_text
        self.tabs.setCurrentIndex(tab)
        box.setPlainText(text)
        box.setFocus()

    def _send_current(self):
        actions = [self._send_sfx, self._send_music, self._send_voice, self._send_pass]
        if self.refine_text.hasFocus():
            self._refine()
        elif self.tabs.currentIndex() < len(actions):
            actions[self.tabs.currentIndex()]()

    def _reset_sliders(self):
        if self.recipe is None:
            return
        for key in ("transpose", "time_scale"):
            self.recipe.pop(key, None)
        (self.recipe.get("effects") or {}).pop("reverb", None)
        self.recipe.pop("gain", None)
        self._fill_sliders()
        self._sync_json()
        self._render_now()

    def _show_wave(self, take: int = 0):
        """Ekrana seçili çekimi ve okumalarını (süre, tür, çekim) koyar."""
        if self.item is None or not self.audios:
            return self.wave.set_audio(None)
        take = max(0, min(take, len(self.audios) - 1))
        seconds = f"{len(self.audios[take]) / engine.SR:.2f}".replace(".", ",") + " sn"
        kind = KIND_LABEL.get(str((self.recipe or {}).get("kind", "")), "")
        right = f"Çekim {take + 1} / {len(self.audios)}" if len(self.audios) > 1 else ""
        self.wave.set_audio(self.audios[take], self.item["type"], f"{seconds}   {kind}".rstrip(), right)

    def _toggle_play(self):
        if self.effect.isPlaying():
            self.effect.stop()
        else:
            self._play()

    def _playing_changed(self):
        playing = self.effect.isPlaying()
        self.play_btn.setText("Durdur" if playing else "Çal")
        if not playing:
            self.wave.stop()

    def _enable_detail(self, on: bool):
        self.detail_stack.setCurrentIndex(1 if on else 0)
        self.refine_btn.setEnabled(on and not self.busy)

    # ============================================================ seçim / gösterim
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
        self.d_chip.setText(TYPE_LABEL.get(item["type"], item["type"]))
        self.d_chip.setStyleSheet(theme.chip_style(item["type"]))
        extra = f"\nTetikleyici: {item['trigger']}" if item.get("trigger") else ""
        self.d_desc.setText((item.get("description") or "") + extra)
        self.take_box.clear()
        self.take_box.addItems([f"Çekim {i + 1}" for i in range(len(self.audios))])
        self.take_box.setVisible(len(self.audios) > 1)
        self.loop_box.setChecked(str(recipe.get("kind", "")) == "loop")
        self.take_btn.setVisible(item["type"] in ("sfx", "music"))
        if item["type"] == "voice":
            self.pages.setCurrentIndex(1)
            self._fill_lines()
        elif item["type"] == "code":
            self.pages.setCurrentIndex(2)
            self.code_edit.setPlainText(str(recipe.get("code", "")))
        else:
            self.pages.setCurrentIndex(0)
            self._fill_sliders()
            self._fill_table()
            self.json_edit.setPlainText(json.dumps(recipe, ensure_ascii=False, indent=2))
        self.loading = False
        self._show_wave(0)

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
        for key, (s, _, scale, _unit) in self.sliders.items():
            s.blockSignals(True)
            s.setValue(int(round(values[key] * scale)))
            s.blockSignals(False)
            self._slider_label(key)

    def _slider_label(self, key: str):
        s, lab, scale, unit = self.sliders[key]
        v = s.value() / scale
        lab.setText(f"{v:+.0f} {unit}" if key == "transpose" else f"{v:.2f} {unit}".strip().replace(".", ","))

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
        """Efektte katmanlar, müzikte kanallar düzenlenir."""
        t, r = self.table, self.recipe
        t.blockSignals(True)
        t.setRowCount(0)
        t.clear()
        self.table_map = []  # satır -> (nesne, anahtarlar) eşlemesi
        if engine.is_music(r):
            self.edit_tabs.setTabText(0, "Kanallar")
            rows = []
            for tr in r.get("tracks") or []:
                if isinstance(tr.get("patterns"), dict):
                    rows += [(f"{tr.get('name', 'davul')} / {d}", tr, ("patterns", d)) for d in tr["patterns"]]
                else:
                    rows.append((str(tr.get("name", "kanal")), tr, ("notes",)))
            t.setColumnCount(3)
            t.setHorizontalHeaderLabels(["Kanal", "Seviye", "Notalar / desen"])
            t.setRowCount(len(rows))
            for i, (name, tr, path) in enumerate(rows):
                label = QTableWidgetItem(name)
                label.setFlags(label.flags() & ~Qt.ItemIsEditable)
                t.setItem(i, 0, label)
                t.setItem(i, 1, QTableWidgetItem(f"{engine._num(tr, 'volume', 0.7):g}"))
                value = tr["patterns"][path[1]] if path[0] == "patterns" else tr.get("notes", "")
                t.setItem(i, 2, QTableWidgetItem(str(value)))
                self.table_map.append((tr, path))
            t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        else:
            self.edit_tabs.setTabText(0, "Katmanlar")
            layers = [l for l in r.get("layers") or [] if isinstance(l, dict)]
            t.setColumnCount(len(LAYER_COLS))
            t.setHorizontalHeaderLabels([c[1] for c in LAYER_COLS])
            t.setRowCount(len(layers))
            for i, layer in enumerate(layers):
                for j, (key, _) in enumerate(LAYER_COLS):
                    v = layer.get(key, "")
                    if key in ("wave", "filter"):  # yazım hatası olmasın diye seçmeli
                        options = list(engine.WAVES) if key == "wave" else ["none", "lowpass", "highpass", "bandpass"]
                        box = _combo(options, str(v or options[0]).lower())
                        box.currentTextChanged.connect(lambda text, o=layer, k=key: self._layer_choice(o, k, text))
                        t.setCellWidget(i, j, box)
                        continue
                    t.setItem(i, j, QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v)))
                self.table_map.append((layer, None))
            t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        t.blockSignals(False)

    def _layer_choice(self, layer: dict, key: str, text: str):
        if self.loading or self.recipe is None:
            return
        layer[key] = text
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
                    return self._status("Seviye sayı olmalı.", True)
            elif path[0] == "patterns":
                obj["patterns"][path[1]] = text
            else:
                obj["notes"] = text
        else:
            key = LAYER_COLS[cell.column()][0]
            if key in ("wave", "filter"):
                obj[key] = text.lower()
            elif text == "":
                obj.pop(key, None)
            else:
                try:
                    obj[key] = float(text.replace(",", "."))
                except ValueError:
                    return self._status(f"“{LAYER_COLS[cell.column()][1]}” sayı olmalı.", True)
        self._sync_json()
        self.render_timer.start()

    def _apply_json(self):
        try:
            recipe = json.loads(self.json_edit.toPlainText())
            if not isinstance(recipe, dict):
                raise ValueError("Tarif bir nesne olmalı")
        except ValueError as e:
            return self._status(f"JSON okunamadı: {e}", True)
        self.recipe = recipe
        self.loading = True
        self._fill_sliders()
        self._fill_table()
        self.loading = False
        self._render_now()

    # ---- seslendirme tablosu
    def _fill_lines(self):
        t = self.lines
        t.clear()
        lines = [l for l in self.recipe.get("lines") or [] if isinstance(l, dict)]
        t.setColumnCount(len(LINE_COLS))
        t.setHorizontalHeaderLabels([c[1] for c in LINE_COLS])
        t.setRowCount(len(lines))
        names = [v["name"] for v in self.voices]
        defaults = {"rate": 175, "pitch": 0, "pause_after": 0.3, "effect": "none"}
        for i, line in enumerate(lines):
            for j, (key, _) in enumerate(LINE_COLS):
                v = line.get(key, defaults.get(key, ""))
                if key == "voice":
                    t.setCellWidget(i, j, _combo(names if v in names else [str(v), *names], str(v)))
                elif key == "effect":
                    t.setCellWidget(i, j, _combo(list(voice.EFFECTS), str(v)))
                else:
                    t.setItem(i, j, QTableWidgetItem(f"{v:g}" if isinstance(v, float) else str(v)))
        t.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        for j, width in enumerate([92, 104, 0, 52, 56, 108, 64]):
            if width:
                t.setColumnWidth(j, width)
        t.horizontalHeader().setSectionResizeMode(2, QHeaderView.Stretch)
        t.horizontalHeader().setMinimumSectionSize(48)

    def _read_lines(self) -> list[dict]:
        out = []
        for i in range(self.lines.rowCount()):
            line = {}
            for j, (key, label) in enumerate(LINE_COLS):
                w = self.lines.cellWidget(i, j)
                text = w.currentText() if w else (self.lines.item(i, j).text() if self.lines.item(i, j) else "")
                if key in ("rate", "pitch", "pause_after"):
                    try:
                        line[key] = float(text.replace(",", ".") or 0)
                    except ValueError:
                        raise ValueError(f"{i + 1}. replikte “{label}” sayı olmalı.")
                else:
                    line[key] = text.strip()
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
                      "rate": 175, "pitch": 0, "effect": "none", "pause_after": 0.3})
        self.recipe["lines"] = lines
        self._fill_lines()

    def _del_line(self):
        row = self.lines.currentRow()
        if row < 0:
            return self._status("Önce silinecek repliği seç.", True)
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

    # ================================================================== üretim
    def _render_now(self, extra_takes: int = 0):
        """Düzenlenen tarifi yeniden üretip kütüphanedeki öğeyi günceller."""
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
        if self.item is not None and self.item["id"] == item["id"]:
            added = len(audios) > len(self.audios)
            self.item, self.audios = item, audios
            if self.take_box.count() != len(audios):
                self.loading = True
                self.take_box.clear()
                self.take_box.addItems([f"Çekim {i + 1}" for i in range(len(audios))])
                self.take_box.setVisible(len(audios) > 1)
                if added:
                    self.take_box.setCurrentIndex(len(audios) - 1)
                self.loading = False
            take = max(0, min(self.take_box.currentIndex(), len(audios) - 1))
            self._show_wave(take)
            if not self.busy:
                self._status(f"Güncellendi: {len(audios[take]) / engine.SR:.2f} sn".replace(".", ","))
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
        if self.item is None or self.item["type"] not in ("sfx", "music"):
            return
        if len(self.item.get("files") or []) >= 8:
            return self._status("Bir seste en çok 8 çekim olur.", True)
        self._render_now(extra_takes=1)

    def _start(self, worker: Worker):
        self.workers.add(worker)
        worker.finished.connect(lambda: self.workers.discard(worker))
        worker.start()

    # ================================================================== çalma
    def _play(self):
        if self.item is None or not self.item.get("files"):
            return
        take = max(0, min(self.take_box.currentIndex(), len(self.item["files"]) - 1))
        path = self.item["files"][take]
        if not Path(path).is_file():
            return self._status("Ses dosyası bulunamadı.", True)
        self.effect.stop()
        self.effect.setSource(QUrl.fromLocalFile(path))
        self.effect.setLoopCount(QSoundEffect.Infinite if self.loop_box.isChecked() else 1)
        self.effect.setVolume(1.0)
        self.effect.play()
        self.wave.start(self.loop_box.isChecked())

    # ============================================================ Claude istekleri
    def _status(self, text: str, error: bool = False):
        self.status.setText(text)
        self.status.setStyleSheet(f"color: {theme.BAD if error else theme.INK};")

    def _tick(self):
        self._status(f"{self.job_label} ({int(time.time() - self.started)} sn)")

    def _set_busy(self, on: bool, label: str = ""):
        self.busy, self.job_label = on, label
        for b in self.send_buttons:
            b.setEnabled(not on)
        self.refine_btn.setEnabled(not on and self.item is not None)
        self.progress.setRange(0, 0 if on else 1)
        if on:
            self.started = time.time()
            self.clock.start()
            self._status(label)
        else:
            self.clock.stop()

    def _ask(self, label: str, mode: str, request: str, options: dict, on_result, *, current=None,
             tools: str = "", cwd: str | None = None, timeout: float = 300):
        """Claude'a isteği gönderir; yanıtı `on_result` ile sese çevirir (ikisi de arka planda)."""
        if self.busy:
            return
        if not request.strip() and mode != "pass":
            return self._status("Önce ne istediğini yaz.", True)
        model = claude_bridge.MODELS.get(self.model.currentText(), "sonnet")
        system = prompts.system_prompt(mode)
        prompt = prompts.user_prompt(request or "Projeye ses geçişi yap.", options, current)
        schema = prompts.SCHEMAS[mode]

        def job():
            reply = claude_bridge.ask(system, prompt, schema, model=model, tools=tools, cwd=cwd,
                                      timeout=timeout)
            return reply, on_result(reply)

        self._set_busy(True, label)
        w = Worker(job, self)
        w.done.connect(self._ask_done)
        w.failed.connect(self._ask_failed)
        self._start(w)

    def _ask_done(self, result):
        reply, (ids, problems) = result
        took = int(time.time() - self.started)
        self._set_busy(False)
        notes = [str(reply.get("notes") or "").strip()]
        notes += [f"Atlandı — {s.get('what')}: {s.get('why')}" for s in reply.get("skipped") or []]
        notes += [f"Üretilemedi — {p}" for p in problems]
        self.notes.setPlainText("\n".join(n for n in notes if n))
        if not ids:
            return self._status("Claude yanıt verdi ama çalınabilir bir ses çıkmadı. Notlara bak.", True)
        self.item = None
        self._refresh_library(ids[0], ids if len(ids) > 1 else None)
        self._status(f"{len(ids)} ses hazır ({took} sn)." + (" Bazıları üretilemedi." if problems else ""),
                     bool(problems))
        if self.auto_box.isChecked():
            self._play()

    def _ask_failed(self, message: str):
        self._set_busy(False)
        self._status(message, True)

    def _store(self, kind_of: str, recipes: list[dict], request: str, takes: int = 1, group: str = "",
               extras: list[dict] | None = None):
        """Tarifleri üretip kütüphaneye yazar. (kimlikler, üretilemeyenler) döner."""
        ids, problems = [], []
        for n, recipe in enumerate(recipes):
            extra = (extras or [{}] * len(recipes))[n]
            count = extra.pop("takes", takes)
            if kind_of == "sfx" and recipe.get("kind") == "set" and count < 2:
                count = 3
            try:
                audios = render_audios(kind_of, recipe, count)
            except (engine.RecipeError, voice.VoiceError) as e:
                problems.append(f"{recipe.get('name') or recipe.get('title') or kind_of}: {e}")
                continue
            ids.append(self.lib.add(kind_of, recipe, audios, request=request, group=group, extra=extra)["id"])
        return ids, problems

    def _send_sfx(self):
        text = self.sfx_text.toPlainText()
        dur = self.sfx_duration.value()
        options = {"Kategori": self.sfx_category.currentText(), "Stil": self.sfx_style.currentText(),
                   "Tür": self.sfx_kind.currentText(), "Süre (sn)": dur if dur > 0 else None}
        takes = self.sfx_takes.value()
        if self.sfx_free.isChecked():
            self._ask("Claude sesin kodunu yazıyor…", "code", text, options,
                      lambda r: self._store("code", [r], text))
        else:
            self._ask("Claude sesi tasarlıyor…", "sfx", text, options,
                      lambda r: self._store("sfx", r.get("sounds") or [], text, takes))

    def _send_music(self):
        text = self.mus_text.toPlainText()
        options = {"Ruh hali": self.mus_mood.currentText(), "Stil": self.mus_style.currentText(),
                   "Tür": self.mus_kind.currentText(), "Uzunluk (bar)": self.mus_bars.currentText(),
                   "Tempo (BPM)": self.mus_bpm.value() or None}
        self._ask("Claude müziği yazıyor…", "music", text, options,
                  lambda r: self._store("music", [r["music"]], text))

    def _allowed_voices(self) -> list[str]:
        return [v["name"] for v in self._voices_for_language()] or [v["name"] for v in self.voices]

    @staticmethod
    def _fix_voices(story: dict, allowed: list[str]) -> dict:
        """Kurulu olmayan bir ses seçildiyse o dilin ilk sesine çevirir."""
        for line in story.get("lines") or []:
            if allowed and line.get("voice") not in allowed:
                line["voice"] = allowed[0]
        return story

    def _send_voice(self):
        text = self.voc_text.toPlainText()
        voices = self._voices_for_language()
        if not voices:
            return self._status("Bu dil için kurulu ses yok.", True)
        options = {"Dil": self.voc_lang.currentText(), "Kip": self.voc_mode.currentText(),
                   "Efekt": self.voc_effect.currentText(), "Kurulu sesler": voices[:40]}
        allowed = self._allowed_voices()
        self._ask("Claude sahneyi hazırlıyor…", "voice", text, options,
                  lambda r: self._store("voice", [self._fix_voices({k: v for k, v in r.items() if k != "notes"}, allowed)], text))

    def _send_pass(self):
        folder = self.pass_dir.text().strip()
        if not folder or not Path(folder).is_dir():
            return self._status("Önce oyun projesinin klasörünü seç.", True)
        self.settings.setValue("pass_dir", folder)
        group = Path(folder).name
        options = {"En çok ses": self.pass_max.value(), "Proje": group}

        def build(reply):
            items = [i for i in reply.get("items") or [] if isinstance(i.get("recipe"), dict)]
            recipes, extras = [], []
            for it in items:
                recipe = it["recipe"]
                recipe["name"], recipe["kind"] = it["id"], it.get("kind", recipe.get("kind", "one-shot"))
                recipes.append(recipe)
                extras.append({"trigger": it.get("trigger", ""),
                               "takes": max(1, min(6, int(it.get("variations") or 1)))})
            return self._store("sfx", recipes, self.pass_text.toPlainText(), group=group, extras=extras)

        self._ask("Claude projeyi okuyor ve sesleri tasarlıyor… (birkaç dakika sürebilir)", "pass",
                  self.pass_text.toPlainText(), options, build, tools="Read,Glob,Grep", cwd=folder,
                  timeout=900)

    def _refine(self):
        if self.item is None or self.busy:
            return
        text = self.refine_text.text()
        item, kind_of = self.item, self.item["type"]
        mode = "sfx" if kind_of == "sfx" else kind_of
        takes = len(item.get("files") or []) or 1
        extra = {"trigger": item["trigger"]} if item.get("trigger") else {}
        # Seslendirmede dil, sekmedeki seçime değil sahnenin kendi seslerine göre belirlenir.
        used = {l.get("voice") for l in (self.recipe.get("lines") or []) if isinstance(l, dict)}
        locales = {v["locale"] for v in self.voices if v["name"] in used}
        scene_voices = [v for v in self.voices if v["locale"] in locales] or self.voices
        allowed = [v["name"] for v in scene_voices]

        def build(reply):
            if kind_of == "sfx":
                recipes = (reply.get("sounds") or [])[:1]
            elif kind_of == "music":
                recipes = [reply["music"]]
            else:
                recipes = [{k: v for k, v in reply.items() if k != "notes"}]
                if kind_of == "voice":
                    recipes = [self._fix_voices(recipes[0], allowed)]
            return self._store(kind_of, recipes, text, takes, item.get("group", ""), [dict(extra)])

        options = {"Kurulu sesler": scene_voices[:40]} if kind_of == "voice" else {}
        self._ask("Claude düzeltiyor…", mode, text, options, build, current=self.recipe)
        if self.busy:
            self.refine_text.clear()

    # ============================================================ aktar / sil
    def _selected_items(self) -> list[dict]:
        ids = [r.data(Qt.UserRole) for r in self.list.selectedItems()]
        return [i for i in (self.lib.get(x) for x in ids) if i]

    def _export(self):
        items = self._selected_items()
        if not items:
            return self._status("Önce kütüphaneden aktarılacak sesleri seç.", True)
        start = self.settings.value("export_dir", "") or str(Path.home())
        dest = QFileDialog.getExistingDirectory(self, "Seslerin kopyalanacağı klasör", start)
        if not dest:
            return
        fmt = self.export_fmt.currentText()
        self.settings.setValue("export_dir", dest)
        self.settings.setValue("export_fmt", fmt)
        try:
            manifest = self.lib.export(items, dest, fmt)
        except (OSError, RuntimeError) as e:
            return self._status(f"Aktarılamadı: {e}", True)
        self._status(f"{len(items)} ses aktarıldı: {dest} (manifest: {manifest.name})")

    def _delete(self):
        items = self._selected_items()
        if not items:
            return
        names = ", ".join(i["name"] for i in items[:5]) + (" …" if len(items) > 5 else "")
        if QMessageBox.question(self, "Sil", f"{len(items)} ses kütüphaneden silinsin mi?\n{names}") \
                != QMessageBox.Yes:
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
        self.effect.stop()
        for w in list(self.workers):
            w.wait(3000)
        super().closeEvent(event)


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Ses Atölyesi")
    theme.apply(app)
    win = MainWindow()
    win.show()
    return app.exec()
