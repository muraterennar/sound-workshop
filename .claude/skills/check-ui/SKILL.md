---
name: check-ui
description: Change, restyle or verify the Sound Workshop desktop window (sound_workshop/app.py, theme.py) and prove the result with screenshots. Use for any UI work — a new tab, control, table column, colour, font, empty state, wording — and before saying a UI change is done. Also use when asked how something looks, to improve the interface, or when a layout looks cramped or cut off. You cannot see the window unless you run the snapshot script.
---

# Working on the window

## Look at it

```bash
.venv/bin/python scripts/ui_snapshot.py /tmp/sw-ui         # English; prints the folder
.venv/bin/python scripts/ui_snapshot.py /tmp/sw-ui-de de   # German is the longest: check clipping
```

It opens the window offscreen with a temporary library and saves one PNG per
state: empty, effect, music, voice, code, empty search, and each left-hand tab.
Read the PNGs. Do this before the change (to know what you are changing) and
after. A UI change that was not looked at is not verified — importing without
error only proves the code parses.

When you add a state worth checking (a new tab, a dialog, an error), add a shot
for it to the script.

Screenshots of the Connect tab contain the user's home path. Don't commit them
or put them in the README.

## The design, so changes stay in character

Defined in `sound_workshop/theme.py`. The idea is a light instrument faceplate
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
- **Numbers** go through `i18n.number()` and `i18n.seconds()`, so each language
  gets its own decimal mark and unit.
- Style through object names in the stylesheet (`primary`, `muted`, `sub`,
  `section`, `chip`, `code`, `link`, `example`), not per-widget `setStyleSheet`.

## The logo and app icon

The mark is `sound_workshop/assets/logo.svg`: a dark rounded tile (the app's own
screen) with one orange envelope, a sharp attack and a long decay. It is the only
file to edit. After changing it, run `.venv/bin/python scripts/make_icons.py`,
which rebuilds the PNG sizes, `icon.ico` and `icon.icns`, and copy it to
`docs/logo.svg` for the READMEs. `theme.app_icon()` loads the PNGs;
`theme.apply()` sets it on the application (title bar and taskbar on Windows and
Linux, the dock on macOS) and `theme.identify_process()` gives Windows an
application id so the taskbar does not file the window under Python. Keep the
mark legible at 16 px: nothing thinner than about 8% of the box.

On macOS the name in the menu bar and the icon in the Dock, the app switcher and
Mission Control come from the bundle the running program lives in, not from
anything set at run time. Started with `python -m sound_workshop` the app is
therefore "Python" with Python's icon whatever Qt is told. `scripts/build_macos_app.py`
builds `Sound Workshop.app`, whose launcher runs a copy of the interpreter from
inside the bundle with `PYTHONEXECUTABLE` pointing at the virtual environment.
Check the result with `lsappinfo list | grep -A3 "Sound Workshop"`: the bundle id
must be ours. After changing the icon or the version, rebuild the bundle.

## Wording

Every string goes through `tr()`; see `add-translation`. Write plainly and to
the person ("Send to assistant", "Export to game…"). A button says what happens;
the status line afterwards uses the same verb. Errors say what went wrong and
what to do, without apologising. An empty area says how to fill it. The window
never mentions a specific assistant vendor except where it offers a convenience
for one.

## How the left panel is organised

One pattern for every tab, so nobody has to guess which control talks to the AI:
a description box, the options as hints, a primary **Send to assistant** button,
and below it (where one exists) a plain button that says "no AI" in its label.
`_tab()` builds that layout; add a new tab through it. The assistant setting and
the request list sit under the tabs because they belong to all of them. A
control that only affects the preset must say so in its tooltip.

## Behaviour rules that are easy to break

- Anything slow (rendering, `say`, file conversion, a launched assistant) runs in a
  `Worker` thread; widgets are only touched from the `done` / `failed` slots.
  Read widget values *before* starting the worker.
- Set `self.loading = True` while filling widgets from a recipe, or every
  `setValue` fires a change handler and starts a render.
- Editing a recipe goes through `self.recipe` → `_sync_json()` →
  `render_timer.start()` (debounced), so the sliders, the layer table and the
  JSON tab never disagree.
- The library and the request queue are shared with the MCP server;
  `_check_library` picks up outside changes every two seconds and must not
  discard an edit in progress.
- Switching language rebuilds the whole window (`main()` in `app.py`), so
  nothing may keep state that only exists in widgets.
- Anything that starts another program goes through `procs.run`, not
  `subprocess.run`. Closing the window calls `procs.stop_all()` and then waits
  for every worker; a thread still running when Qt destroys it aborts the whole
  program (macOS shows "quit unexpectedly"), and a worker blocked on a child that
  takes minutes is exactly how that happens.
- Exceptions inside Qt slots do not exit the app; when testing by script, a
  failed assertion in a timer callback looks like a hang. Run with a watchdog
  `QTimer.singleShot(…, app.quit)`.

## After changing

Run the snapshot script and `.venv/bin/python -m pytest`, then restart the app
for the user if it is open — a running window keeps the old code.
