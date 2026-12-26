---
name: check-ui
description: Change, restyle or verify the Ses Atölyesi desktop window (ses_atolyesi/app.py, theme.py) and prove the result with screenshots. Use for any UI work — a new tab, control, table column, colour, font, empty state, wording — and before saying a UI change is done. Also use when asked "nasıl görünüyor", "arayüzü iyileştir", or when a layout looks cramped or cut off. You cannot see the window unless you run the snapshot script.
---

# Working on the window

## Look at it

```bash
.venv/bin/python scripts/ui_snapshot.py /tmp/ses-ui      # prints the folder
```

It opens the window offscreen with a temporary library and saves one PNG per
state: empty, effect, music, voice, free code, empty search, MCP tab. Read the
PNGs. Do this before the change (to know what you are changing) and after. A UI
change that was not looked at is not verified — importing without error only
proves the code parses.

When you add a state worth checking (a new tab, a dialog, an error), add a shot
for it to the script.

Screenshots of the MCP tab contain the user's home path. Don't commit them or
put them in the README.

## The design, so changes stay in character

Defined in `ses_atolyesi/theme.py`. The idea is a light instrument faceplate
with one dark measurement screen in it.

- **One bold element.** The screen (`theme.Screen`: waveform, time ruler,
  playhead, readouts) is the only dark, saturated thing. Everything around it is
  flat and quiet. Don't add a second attraction.
- **Colour carries meaning.** Each sound type has one colour (`TYPE_COLOR`):
  effect orange, music blue, voice green, free code violet. It appears on the
  library row, the chip and the waveform trace, and nowhere decorative. Status
  uses `OK` / `WARN` / `BAD`. The primary action is ink, not a colour.
- **Type.** Avenir Next for the interface, Avenir Next Condensed for titles, DIN
  Alternate for numbers and readouts, Menlo only for code. Sentence case; no
  all-caps labels.
- **Numbers** are shown the Turkish way: decimal comma, unit after a space
  (`0,65 sn`).
- Style through object names in the stylesheet (`primary`, `muted`, `sub`,
  `section`, `chip`, `code`, `link`, `example`), not per-widget `setStyleSheet`.

## Wording

Turkish, plain, addressed to the person ("Claude'a gönder", "Seçilenleri oyuna
aktar…"). A button says what happens; the status line afterwards uses the same
verb. Errors say what went wrong and what to do, without apologising. An empty
area says how to fill it.

## Behaviour rules that are easy to break

- Anything slow (a Claude request, rendering, `say`, file conversion) runs in a
  `Worker` thread; widgets are only touched from the `done` / `failed` slots.
  Read widget values *before* starting the worker.
- Set `self.loading = True` while filling widgets from a recipe, or every
  `setValue` fires a change handler and starts a render.
- Editing a recipe goes through `self.recipe` → `_sync_json()` →
  `render_timer.start()` (debounced), so the sliders, the layer table and the
  JSON tab never disagree.
- The library is shared with the MCP server; `_check_library` picks up outside
  changes every few seconds and must not discard an edit in progress.
- Exceptions inside Qt slots do not exit the app; when testing by script, a
  failed assertion in a timer callback looks like a hang. Run with a watchdog
  `QTimer.singleShot(…, app.quit)`.

## After changing

Run the snapshot script and `.venv/bin/python -m pytest`, then restart the app
for the user if it is open — a running window keeps the old code.
