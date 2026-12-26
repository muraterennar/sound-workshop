# Changelog

## Unreleased

## 0.7.1 — 2026-12-26

- A voice dropped into `voices/`, or a change to the provider settings, shows up
  in the window within two seconds; no restart needed.
- Voices from external providers are still listed on a machine without the
  macOS `say` command (this broke the Linux tests in 0.7.0).

## 0.7.0 — 2026-12-26

Speech from outside: any text-to-speech service or program, and any finished WAV.

- **Speech providers.** A `TTSProvider` layer sits behind every spoken line. The
  macOS voices remain the default provider; Piper voice models, speech programs
  and — new — speech services reached over HTTP plug in beside them. Describe a
  service or a script in `tts_providers.json` (or `SOUND_WORKSHOP_TTS_URL` for a
  quick try) and its voices appear everywhere as `provider:voice`.
- **Graceful fallback.** When a provider is not running, the line is read by the
  system voice and a note says so, unless the provider is set to fail instead.
- **Choose the voice.** The Voice tab has a "Read by" selector listing every voice
  with its kind; the Voices dialog can add a speech program, remove a voice and
  open the provider settings.
- **Import WAV.** Audio made elsewhere joins the library from the window or with
  the `import_voice_take` tool, then plays and exports like everything else.
- Lines accept optional `provider` and `ref_audio` fields; older scenes are
  unchanged.
- A Piper voice whose settings leave out the language is recognised by its file
  name (`tr_TR-name-quality.onnx`), so voices trained by others work when dropped
  into `voices/`.

## 0.6.1 — 2026-12-26

- **Quitting no longer crashes.** Closing the window while a job was still
  running in the background, such as an assistant handling a request, made macOS
  report that the app quit unexpectedly. The window now stops whatever it
  started, waits for it, and marks an interrupted request as cancelled.
- Switching language waits until background jobs have finished.

## 0.6.0 — 2026-12-26

Scenes that are delivered, not read out.

- **Emotion and intensity.** Every spoken line can carry an emotion (neutral,
  calm, happy, excited, sad, angry, scared, tired, whisper) and how strongly. It
  changes pace, pitch, level, the pause after the line and the colour of the
  voice: breath for a whisper, a tremble for fear, compression and edge for
  anger, a duller tone for sadness. Neural voices also vary their melody and
  timing more or less freely. Assistants set it per line; when you write lines
  yourself, `Cashier (angry): We are closing.` works, in your own language too.
- **Engines that act.** A speech program plugged in through `.voice.json` now
  receives `{emotion}`, `{intensity}` and `{reference}` — a clip of the voice in
  that emotion from `voices/<voice>/<emotion>.wav` — and is left to perform.
- Lines are joined with short fades, so there are no clicks between them.
- The voice table has Emotion and Intensity columns and keeps the text readable.

## 0.5.0 — 2026-12-26

Speech that does not sound robotic.

- **Voice models.** Lines can be read by voice models you add, instead of the
  built-in macOS voices. "Add or manage voices" in the Voice tab installs the
  optional Piper engine and downloads voices for it; you can also drop your own
  Piper voice into `voices/`, or describe any other speech program with a
  `.voice.json` file. Nothing is installed or downloaded unless you ask.
- **Pitch changes keep the voice natural.** Lowering or raising a voice used to
  move its resonances along with the pitch, which sounded like slowed or sped-up
  tape. The resonances now stay close to where they belong, so one voice can play
  a convincing man, woman or child. A new optional `formant` field controls how
  big the speaker sounds.
- **Better voices are found and preferred.** Voice models come first, then the
  enhanced voices you download in macOS; voices that exist in several languages
  are selected for the right language; the joke voices are offered last.

## 0.4.0 — 2026-12-26

- **Every tab can ask the assistant.** Effect, Music and Voice each have a
  description box and a "Send to assistant" button; the options beside it travel
  with the request as hints. The same tabs keep a "no AI" button for presets, so
  it is clear which button uses which. The separate Ask tab is gone.
- **Game tab.** Point it at your game's folder and the assistant reads the code
  and makes the sounds it is missing. When the window launches Claude Code for
  this, it may read the project and nothing else.
- How requests reach the assistant, and the list of requests, now sit below the
  tabs and apply to all of them.

- Tests run on GitHub Actions for every push and pull request (Linux, about a minute); the full
  macOS suite with speech, the sandbox and the MCP smoke check runs for releases and on request.

## 0.3.4 — 2026-12-26

- **Sounds survive a move.** A library whose folder was renamed, moved or copied
  from another machine could not play its sounds, because each sound stored the
  absolute path of its audio. Sounds now find their audio in their own folder.

## 0.3.3 — 2026-12-26

- **A real macOS app.** `scripts/build_macos_app.py` builds `Sound Workshop.app`
  for your machine (`--install` copies it to `~/Applications`). Opened that way
  the app has its own name in the menu bar and its own icon in the Dock, the app
  switcher and Mission Control; started from a terminal it was "Python" with
  Python's rocket. `Sound Workshop.command` and the MCP tool `open_app` use the
  bundle when it exists.

## 0.3.2 — 2026-12-26

- **A logo and an app icon.** The mark is one envelope on the dark screen: a sharp
  attack and a long decay, the shape every struck sound has in time. The window,
  the macOS dock and the Windows taskbar now show it instead of Python's icon,
  and the window carries it next to the name.
- Icon files for every platform (`.png` sizes, `.ico`, `.icns`) are built from
  `sound_workshop/assets/logo.svg` by `scripts/make_icons.py`.
- The Turkish and German READMEs are complete and all three link to each other.

## 0.3.1 — 2026-12-26

Fixes from a code review and a security review of 0.3.0.

- **Export is safer.** Sound names become plain file names, so a tampered library
  item cannot write outside the chosen folder. Export never writes through
  symbolic links, refuses a `manifest.json` that another tool created instead of
  rewriting it, and a refused export leaves nothing behind, so it can be retried.
  Assistants can no longer export into hidden, system or Library folders.
- **Library items are checked when read.** Only audio inside a sound's own
  folder is used, whatever its `item.json` claims.
- **Recipes are bounded**: at most 48 layers, 24 tracks and 6000 notes, so a tiny
  recipe cannot ask for gigabytes of audio.
- **Sandboxed code** has CPU and file-size limits, its output can no longer fill
  memory, and `render` must really be a function.
- **Requests**: two assistants can no longer take over the same abandoned request,
  and simultaneous writes no longer collide.
- A music recipe with empty tracks, or badly shaped input to an MCP tool, now
  gives a readable error instead of an internal one. Music always has one take;
  a voice line without a voice uses the system default.

## 0.3.0 — 2026-12-26

Better-sounding results from any assistant, at no cost.

- **Physical models.** Three new layer sources: `modal` (a struck object in
  wood, metal, glass, stone, plastic, bell or drum), `pluck` (a plucked string)
  and `grains` (a cloud of noise grains for gravel, rain, fire, debris). They
  also work as music instruments.
- **Design knowledge served over MCP.** `recipe_reference("sfx")` now teaches the
  layering and realism rules and how to build some thirty kinds of sound;
  `recipe_reference("cookbook")` gives twelve complete, measured recipes to adapt.
  This reaches every assistant, not only those with a skill system.
- **A better ear for the assistant.** The analysis returned with each sound adds
  attack time, energy per frequency band, a tone-versus-noise measure and
  warnings for clipping, silence and cut-off endings.
- Presets use the new models: footsteps on gravel, wood, stone and grass; a new
  "Object strike" category; a wooden door latch.
- The layer table gained Material, Ring and Hardness columns.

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
