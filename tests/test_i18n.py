import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from sound_workshop import i18n

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import i18n_keys  # noqa: E402

CODES = [c for c in i18n.LANGUAGES if c != "en"]


@pytest.fixture(autouse=True)
def english_afterwards():
    yield
    i18n.set_language("en")


@pytest.mark.parametrize("code", CODES)
def test_every_string_is_translated_and_none_is_stale(code):
    data = json.loads((i18n.LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    keys = i18n_keys.keys()
    assert [k for k in keys if not data.get(k)] == [], "run scripts/i18n_keys.py --update and translate"
    assert [k for k in data if k not in keys] == []


@pytest.mark.parametrize("code", CODES)
def test_translations_keep_the_placeholders(code):
    data = json.loads((i18n.LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    fields = lambda s: sorted(re.findall(r"\{(\w+)\}", s))
    assert {k: v for k, v in data.items() if fields(k) != fields(v)} == {}


def test_tr_translates_formats_and_falls_back():
    assert i18n.tr("Delete") == "Delete"
    i18n.set_language("tr")
    assert i18n.tr("Delete") == "Sil" and i18n.tr("{n} sounds", n=3) == "3 ses"
    assert i18n.tr("not in any catalogue {x}", x=1) == "not in any catalogue 1"
    assert i18n.number(0.5) == "0,50" and i18n.seconds(1.25) == "1,25 sn"
    i18n.set_language("de")
    assert i18n.tr("Delete") == "Löschen"
    assert i18n.set_language("xx") == "en" and i18n.number(0.5) == "0.50"


def test_initial_language_prefers_env_then_saved_then_system(monkeypatch):
    monkeypatch.setenv(i18n.ENV, "de")
    assert i18n.initial_language("tr") == "de"
    monkeypatch.delenv(i18n.ENV)
    assert i18n.initial_language("tr") == "tr"
    monkeypatch.setenv("LC_ALL", "tr_TR.UTF-8")
    assert i18n.initial_language(None) == "tr"
    monkeypatch.setenv("LC_ALL", "fr_FR.UTF-8")
    monkeypatch.setenv("LANG", "fr_FR.UTF-8")
    assert i18n.initial_language("nonsense") in ("en", i18n.system_language())


def test_key_report_script_passes():
    assert subprocess.run([sys.executable, str(ROOT / "scripts" / "i18n_keys.py")],
                          capture_output=True).returncode == 0
