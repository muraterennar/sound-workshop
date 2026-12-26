# Changelog

## Unreleased

## 0.2.0 — 2026-12-26

The project is now **Sound Workshop** (previously "Ses Atölyesi") and works
with any AI assistant. This release changes names and removes a dependency, so
read the first three points if you used 0.1.0.

- **Renamed.** Repository and MCP server are `sound-workshop`, the package is
  `sound_workshop`, the library variable is `SOUND_WORKSHOP_LIBRARY`. Reconnect
  your assistant from the Connect tab; your sounds in `library/` are untouched.
- **Any assistant, through MCP.** The window no longer calls Claude itself.
  Sounds described in words are designed by whichever MCP client you connect;
  Claude Code is optional.
- **English is the source language**, with Turkish and German translations and a
  language selector. The interface follows the system language on first start.
- **Ask from the window.** Requests typed in the Ask tab are picked up by a
  listening assistant (`wait_for_request`, `finish_request`) or handed to a
  command-line assistant you choose.
- **Presets.** Effects, music and speech can be generated on the Mac with no AI.
- The working method is served by the MCP server (`recipe_reference("workflow")`),
  so assistants without a skill system get it too.
- Sounds changed by an assistant reload in the open window.

## 0.1.0 — 2026-12-26

First release.

- Desktop app: requests for effects, music, speech and a project sound pass were
  sent to Claude; the returned recipe was rendered locally and played in the app.
- Synth engine: layered synthesis (seven waveforms, envelope, filter, FM,
  arpeggio, vibrato), effects (reverb, delay, distortion, bitcrush), seamless
  loops, note-based music and drum patterns.
- Speech with macOS voices, pitch and character effects.
- Free mode: model-written sound code runs in a sandbox without network access.
- Editing: pitch, length, level and reverb sliders, layer table, recipe editor,
  extra takes.
- Library with search and export to a game folder as WAV / OGG / MP3 with
  `manifest.json`.
- MCP server (13 tools) and a Claude Code skill.
