"""Interface languages.

English is the source language: call ``tr("English text")`` and the active
catalogue (``locales/<code>.json``, a flat ``{english: translation}`` map) supplies
the translation, falling back to the English text itself. Placeholders use
``str.format`` names: ``tr("{n} sounds", n=3)``.

Strings that are defined at import time (table headers, option lists) are stored
in English and passed through ``tr`` where they are displayed, so switching
language does not require re-importing anything.
"""
from __future__ import annotations

import json
import locale
import os
from pathlib import Path

LANGUAGES = {"en": "English", "tr": "Türkçe", "de": "Deutsch"}
LOCALES = Path(__file__).resolve().parent / "locales"
ENV = "SOUND_WORKSHOP_LANG"

_language = "en"
_catalogue: dict[str, str] = {}


def load_catalogue(code: str) -> dict[str, str]:
    if code == "en":
        return {}
    try:
        data = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return {k: v for k, v in data.items() if isinstance(v, str) and v}


def set_language(code: str | None) -> str:
    """Activate a language; unknown codes fall back to English. Returns the active code."""
    global _language, _catalogue
    _language = code if code in LANGUAGES else "en"
    _catalogue = load_catalogue(_language)
    return _language


def language() -> str:
    return _language


def system_language() -> str:
    """The OS language if we ship it, otherwise English."""
    for value in (os.environ.get("LC_ALL"), os.environ.get("LANG"), locale.getlocale()[0]):
        code = (value or "")[:2].lower()
        if code in LANGUAGES:
            return code
    return "en"


def initial_language(saved: str | None = None) -> str:
    """Environment variable, then the saved choice, then the OS language."""
    for code in (os.environ.get(ENV), saved):
        if code in LANGUAGES:
            return code
    return system_language()


def N_(text: str) -> str:
    """Mark an English string for translation without translating it yet."""
    return text


def tr(text: str, /, **values) -> str:  # positional-only, so a placeholder may itself be called {text}
    out = _catalogue.get(text, text)
    if values:
        try:
            return out.format(**values)
        except (KeyError, IndexError, ValueError):
            return text.format(**values)
    return out


def number(value: float, decimals: int = 2) -> str:
    """A number the way the active language writes it (decimal comma for tr and de)."""
    text = f"{value:.{decimals}f}"
    return text if _language == "en" else text.replace(".", ",")


def seconds(value: float, decimals: int = 2) -> str:
    return tr("{n} s", n=number(value, decimals))


def language_name() -> str:
    """English name of the active language, for telling Claude what to write in."""
    return {"en": "English", "tr": "Turkish", "de": "German"}[_language]


set_language(os.environ.get(ENV))
