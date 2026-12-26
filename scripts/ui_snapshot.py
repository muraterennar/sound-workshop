"""Arayüzü ekransız açar, örnek seslerle doldurur ve her durumun görüntüsünü kaydeder.

Kullanım: .venv/bin/python scripts/ui_snapshot.py [çıktı_klasörü]
Geçici bir kütüphane kullanır. Arayüzde bir şey değiştirdikten sonra çalıştır ve
PNG'lere bak: boş durum, efekt, müzik, seslendirme, serbest mod, arama, MCP sekmesi.
"""
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from ses_atolyesi import app as A, library, theme, voice  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="ses_ui_"))
out.mkdir(parents=True, exist_ok=True)
COIN = {"name": "coin_pickup", "description": "iki yükselen kare dalga notası, kuru", "kind": "set",
        "gain": 0.8, "layers": [
            {"wave": "square", "freq": 988, "duration": 0.08, "decay": 0.05, "sustain": 0.5, "release": 0.02},
            {"wave": "square", "freq": 1319, "start": 0.07, "duration": 0.3, "decay": 0.25, "sustain": 0,
             "release": 0.03}]}
MUSIC = {"type": "music", "name": "night_loop", "description": "sakin, tekinsiz döngü", "bpm": 90,
         "kind": "loop", "tracks": [
             {"name": "lead", "volume": 0.5, "instrument": {"wave": "square", "duty": 0.25, "release": 0.2},
              "notes": "A4:1 C5:1 E5:2 G4:1 A4:1 C5:2"},
             {"name": "drums", "type": "drums", "patterns": {"kick": "x---x---x---x---", "hat": "x-x-x-x-x-x-x-x-"}}]}

qa = QApplication([])
theme.apply(qa)
win = A.MainWindow(library.Library(tempfile.mkdtemp(prefix="ses_ui_lib_")))
win.auto_box.setChecked(False)
win.show()


def shot(name):
    qa.processEvents()
    win.grab().save(str(out / f"{name}.png"))


shot("1_bos")
ids = {"sfx": win._store("sfx", [COIN], "para sesi", 3)[0][0],
       "music": win._store("music", [MUSIC], "müzik")[0][0],
       "code": win._store("code", [{"name": "beep", "description": "serbest mod örneği",
                                    "code": "def render(sr):\n    return np.sin(np.arange(sr // 4) * 0.1)\n"}], "kod")[0][0]}
names = [v["name"] for v in voice.list_voices() if v["locale"].startswith(("tr_", "en_"))]
if names:
    ids["voice"] = win._store("voice", [{"title": "Kasa", "lines": [
        {"speaker": "Kasiyer", "voice": names[0], "text": "Kapatıyoruz.", "pitch": -3},
        {"speaker": "Müşteri", "voice": names[0], "text": "Bir şey daha alacaktım.", "effect": "radio"}]}],
        "sahne")[0][0]
for n, key in enumerate(["sfx", "music", "voice", "code"], start=2):
    if key in ids:
        win._refresh_library(ids[key])
        shot(f"{n}_{key}")
win.search.setText("bulunmayan")
shot("6_arama_bos")
win.search.clear()
win.tabs.setCurrentIndex(4)
shot("7_mcp")
print(out)
QTimer.singleShot(0, qa.quit)
qa.exec()
