"""Open the window offscreen, fill it with sample sounds and save a PNG of each state.

Usage: .venv/bin/python scripts/ui_snapshot.py [output_folder] [language]
It uses a temporary library, so your own sounds are untouched. Run it after any
interface change and look at the PNGs: empty state, effect, music, voice, code,
empty search, each left-hand tab. `language` is en (default), tr or de.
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

from sound_workshop import app as A, i18n, library, presets, theme, voice  # noqa: E402

out = Path(sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp(prefix="sw_ui_"))
out.mkdir(parents=True, exist_ok=True)
i18n.set_language(sys.argv[2] if len(sys.argv) > 2 else "en")

qa = QApplication([])
theme.apply(qa)
lib = library.Library(tempfile.mkdtemp(prefix="sw_ui_lib_"))
win = A.MainWindow(lib)
win.auto_box.setChecked(False)
win.show()


def shot(name):
    qa.processEvents()
    win.grab().save(str(out / f"{name}.png"))


def add(kind_of, recipe, request, takes=1):
    return lib.add(kind_of, recipe, A.render_audios(kind_of, recipe, takes), request=request)["id"]


shot("1_empty")
coin = presets.sfx("pickup", "retro", seed=7)
coin.update(name="coin_pickup", description="coin pickup, two rising square notes, bright and dry", kind="set")
ids = {"sfx": add("sfx", coin, "a coin pickup sound, 8-bit", 3),
       "music": add("music", {**presets.music("tense", "chiptune", 2, seed=5), "name": "night_shift_loop"},
                    "a calm, slightly eerie loop for a night shift"),
       "code": add("code", {"name": "string_pluck", "description": "a single plucked string, dry",
                            "code": "def render(sr):\n    return np.sin(np.arange(sr // 4) * 0.1)\n"},
                   "a plucked string")}
names = [v["name"] for v in voice.list_voices() if v["locale"].startswith("en_")]
if names:
    ids["voice"] = add("voice", presets.scene("Cashier: We are closing.\nCustomer: I wanted one more thing.",
                                              names[:2], title="closing_time"), "two lines at the till")
ids["import"] = lib.import_audio(lib.get(ids["sfx"])["files"][0], "narrator_line_from_elsewhere",
                                lines=[{"speaker": "Narrator", "text": "It was a quiet night."}])["id"]
win.inbox.add("a heavy metal door slamming shut, stone corridor")
done = win.inbox.add("footsteps on gravel, four takes")
win.inbox.finish(win.inbox.claim(done["id"])["id"], [ids["sfx"]], "Made a set of four footsteps.")
for n, key in enumerate(["sfx", "music", "voice", "code", "import"], start=2):
    if key in ids:
        win._refresh_library(ids[key])
        shot(f"{n}_{key}")
win.search.setText("nothing-like-this")
shot("7_search_empty")
win.search.clear()
win._refresh_library(ids["sfx"])
win._refresh_requests(announce=False)
for index in range(win.tabs.count()):
    win.tabs.setCurrentIndex(index)
    shot(f"8_tab_{index}")
print(out)
QTimer.singleShot(0, qa.quit)
qa.exec()
