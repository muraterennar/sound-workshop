---
name: add-translation
description: Add or change interface text in Sound Workshop, translate it, or add a whole new language. Use whenever you write or edit any string a person will read in the window or in an error message — a button, label, tooltip, status line, placeholder, option name — and when asked to translate, to add a language, or to fix wording in Turkish or German. A string that skips these steps ships untranslated and fails the test suite.
---

# Interface text and translations

English is the source language. The English text itself is the key:

```python
from .i18n import tr, N_

button.setText(tr("Export to game…"))
status(tr("Exported {n} sounds to {folder}", n=len(items), folder=dest))
```

Translations are flat JSON maps, `{english: translation}`, one per language, in
`sound_workshop/locales/` (`tr.json`, `de.json`). A missing or empty value falls
back to English.

## Adding or changing a string

1. Write `tr("English text")` in the code. Put variable parts in named
   placeholders (`{n}`, `{name}`) and pass them as keyword arguments — never
   build a sentence by concatenating translated fragments, because word order
   differs between languages.
2. Run `.venv/bin/python scripts/i18n_keys.py --update`. It adds the new key to
   every catalogue with an empty value, removes keys the code no longer uses, and
   prints what needs translating.
3. Fill in the empty values in each `locales/<code>.json`. Keep every
   `{placeholder}` exactly as in the English text.
4. Run `.venv/bin/python -m pytest tests/test_i18n.py`. It fails while a string
   is untranslated, a stale key is left behind, or a placeholder was lost.
5. Look at it: `.venv/bin/python scripts/ui_snapshot.py /tmp/sw-ui de` (then
   `tr`). German runs about a third longer than English, so check that buttons
   and table headers are not clipped. Shorten the wording rather than shrinking
   the font.

Changing the English text changes the key: update the catalogues in the same
commit (step 2 shows the old key as removed and the new one as missing).

## Strings defined at import time

Option lists and table headers are module-level constants, evaluated before the
language is chosen. Mark them with `N_("...")` (a no-op that only lets the
extractor find them) and call `tr(label)` where they are displayed:

```python
TYPE_LABEL = {"sfx": N_("Effect"), "music": N_("Music")}
...
chip.setText(tr(TYPE_LABEL[item["type"]]))
```

Calling `tr()` at module level would freeze the text in whatever language was
active at import, and switching language would not update it.

## Logic must not depend on the language

Combo boxes keep a language-independent key as item data; read
`box.currentData()`, never `currentText()`, in any comparison, setting or request
(`_combo` in `app.py` does this for you). Numbers and durations go through
`i18n.number()` and `i18n.seconds()` so Turkish and German get a decimal comma.

## What is not translated

Text written for models, not people: MCP tool descriptions, the reference texts
in `reference.py`, the prompt in `inbox.prompt_for`. Those stay in English.
Recipe field names, waveform names and file names also stay as they are.

## Writing the translations

Translate meaning, not words, in the register the interface already uses:
informal and direct (Turkish "sen", German "du"), sentence case, no exclamation
marks. Use the terms already in the catalogue for the same concept — search the
JSON before inventing one ("take" is "çekim" / "Take", "library" is "kütüphane"
/ "Bibliothek"). Keep product and protocol names untranslated: MCP, Claude Code,
JSON, WAV.

## Adding a language

1. Copy `locales/de.json` to `locales/<code>.json` and translate every value.
2. Add the code and the language's own name to `LANGUAGES` in `i18n.py`, and its
   English name to `language_name()` (that name tells an assistant which language
   to write descriptions in).
3. If the language uses a decimal point, add it next to `"en"` in `number()`.
4. Add a `README.<code>.md` and link it from the language line at the top of
   each README.
5. Run the tests and the snapshot script in the new language.
