# Sound Workshop

A game-audio workshop driven through MCP. An AI assistant writes a sound
**recipe** (JSON); `sound_workshop/engine.py` renders it to WAV. The MCP server
(`mcp_server.py`) is how any assistant designs sounds; the desktop window
(`app.py`) is where the user listens, edits and exports. Both use the same engine
and the same library (`library/`, not in git).

## Commands

    .venv/bin/python -m pytest                 # tests
    .venv/bin/python -m sound_workshop         # the window
    .venv/bin/python scripts/mcp_smoke.py      # every MCP tool through a real client
    .venv/bin/python scripts/ui_snapshot.py    # screenshots of the window
    .venv/bin/python scripts/i18n_keys.py      # translation coverage (--update adds keys)
    .venv/bin/python scripts/make_icons.py     # rebuild app icons from assets/logo.svg
    .venv/bin/python scripts/build_macos_app.py  # build Sound Workshop.app (own name and icon on macOS)

## Rules

- macOS only: `say`, `afplay` and `sandbox-exec` are used.
- No AI audio model, and no dependency on one assistant vendor. The app never
  calls an LLM itself; sounds described in words arrive through MCP. Claude Code
  gets conveniences (one-click connect, a skill, an optional launcher) but
  nothing may require it.
- English is the source language for code, comments, file names, tool
  descriptions and interface strings. Interface text goes through `tr("...")`
  and is translated in `sound_workshop/locales/{tr,de}.json`; a test fails while
  a string is untranslated.
- The recipe format changes in two places together: the engine and
  `reference.py` (the text assistants read). See the `extend-sound-engine` skill.
- An interface change is not done until its screenshots have been looked at
  (`check-ui`).
- `library/` is the user's own sounds: never commit it; tests and scripts use a
  temporary library (`SOUND_WORKSHOP_LIBRARY`).

## Skills

For development, in `.claude/skills/`: `extend-sound-engine`, `add-mcp-tool`,
`check-ui`, `add-translation`, `release`. The user-facing skill is
`skills/sound-workshop/`; the window's Connect tab installs it into
`~/.claude/skills/`.
