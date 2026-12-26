<img src="docs/logo.svg" alt="" width="72" height="72" align="right">

# Sound Workshop

[![Tests](https://github.com/muraterennar/sound-workshop/actions/workflows/tests.yml/badge.svg)](https://github.com/muraterennar/sound-workshop/actions/workflows/tests.yml)

**Languages:** **English** · [Türkçe](README.tr.md) · [Deutsch](README.de.md)

A macOS workshop for game audio, driven by the AI assistant of your choice.
You describe a sound; your assistant designs it as a small JSON recipe; a local
synth engine renders it to WAV in under a second; you listen, tweak and export.

No AI audio model runs anywhere: nothing to download, no GPU, nothing that
freezes your machine. The trade-off is that sounds are synthesized, which suits
retro, arcade and stylised games and does not replace real recordings.

![The Sound Workshop window: requests on the left, the library in the middle, waveform and layers on the right](docs/screenshot.png)

## What it does

- **Effects** — interface sounds, pickups, jumps, hits, explosions, footsteps,
  doors, machine hums, ambience loops.
- **Physical models** — struck wood, metal, glass and stone (modal synthesis),
  plucked strings (Karplus-Strong) and grain clouds for gravel, rain, fire and
  debris, so real-world objects do not sound like a synth.
- **Music** — short loops and jingles from note tracks and drum patterns.
- **Speech** — reads lines with the Mac's built-in voices and tells characters
  apart with pitch and effects (radio, telephone, robot, monster, cave).
- **Sound pass** — your assistant reads your game, lists the moments that need
  a sound and makes them all.
- **Editing** — pitch, length, level and reverb on sliders; every layer in a
  table; the full recipe as JSON. Changes re-render instantly.
- **Export** — WAV, OGG or MP3 into your game folder, with a `manifest.json`.
- **Presets** — quick starting points that need no AI at all.

## How it works

```
you ──► your AI assistant ──MCP──► recipe (JSON) ──► engine (numpy) ──► WAV ──► library
```

Sound Workshop is two things that share one library:

- an **MCP server** that gives any MCP-capable assistant the tools to design,
  render, revise and export sounds;
- a **desktop window** where you see what was made, listen, adjust and export.

The assistant can be Claude Code, Claude Desktop, Cursor, Windsurf, Gemini CLI,
or anything else that speaks the Model Context Protocol. Nothing in the project
depends on a particular vendor.

Everything an assistant needs to design well travels through the server, not
through any one vendor's plugin system: `recipe_reference` serves the working
method, the recipe formats, the rules that make a sound read as real, and a
cookbook of complete recipes (doors, footsteps, glass, metal, fire, rain…) to
adapt. Any model that can call MCP tools gets the same knowledge.

A recipe describes layers — a waveform or physical model, an envelope and a filter each:

```json
{
  "name": "coin_pickup",
  "kind": "one-shot",
  "layers": [
    {"wave": "square", "freq": 988, "duration": 0.08, "decay": 0.05, "sustain": 0.5},
    {"wave": "square", "freq": 1319, "start": 0.07, "duration": 0.3, "decay": 0.25, "sustain": 0}
  ]
}
```

## Requirements

- macOS (uses `say` for speech, `afplay` for playback and `sandbox-exec` for
  running assistant-written code safely)
- Python 3.11 or newer
- An MCP-capable AI assistant, for sounds described in words
- Optional: `ffmpeg`, for OGG and MP3 export

## Install

```bash
git clone https://github.com/muraterennar/sound-workshop.git
cd sound-workshop
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python scripts/build_macos_app.py --install
open -a "Sound Workshop"
```

The build step makes `Sound Workshop.app` for this machine and copies it to
`~/Applications`, so it opens from Spotlight and Launchpad with its own name and
icon in the Dock. (Running `.venv/bin/python -m sound_workshop` directly also
works, but macOS then labels the window "Python".) Rebuild the app if you move
the project folder or upgrade Python.

## Connect your assistant

Open the **Connect** tab. It shows the settings block for this machine, ready to
copy into any MCP client:

```json
{
  "mcpServers": {
    "sound-workshop": {
      "command": "/path/to/sound-workshop/.venv/bin/python",
      "args": ["/path/to/sound-workshop/mcp_server.py"]
    }
  }
}
```

If Claude Code is installed, the same tab connects it with one click and installs
a skill that teaches it the working method. Other assistants get that method from
the server itself (`recipe_reference("workflow")`).

Then ask, in your own words:

- "Make a coin pickup sound: two rising notes, 8-bit."
- "A wooden door creaking open in a small room."
- "Make the footsteps fuller and give me four takes."
- "Read my game and make the sounds it is missing."

## Asking from the window

Every tab on the left works the same way: describe what you want, optionally
narrow it with the options, and press **Send to assistant**.

| Tab | Describe | Without an assistant |
|---|---|---|
| **Effect** | a sound effect; category, style, kind, length and takes are hints | **Quick preset** makes a starting point from the options |
| **Music** | a loop or jingle; mood, style, length and tempo are hints | **Quick preset** makes a small procedural tune |
| **Voice** | a scene to write and cast, or the lines themselves | **Read my lines as written** |
| **Game** | point it at your game's folder: the assistant reads the code and makes the sounds it is missing | — |

MCP servers cannot push a message to an assistant, so under the tabs you choose
how a request reaches yours:

- **A listening assistant picks it up.** Tell your assistant once: "listen for
  Sound Workshop requests". It waits with `wait_for_request`, handles each
  request as you send it, and reports back. Works with every assistant.
- **Run an assistant now.** The window starts a command-line assistant for each
  request — Claude Code if it is installed, or any command you enter
  (`my-agent --prompt {prompt}`).

The list below shows what is waiting, in progress and done. To change a sound
that is open, describe the change in the box under it.

## Voices

Speech is read by the voice each line names. Three kinds work side by side:

- **macOS voices** are built in. The standard ones sound robotic; better ones are
  free downloads in System Settings > Accessibility > Spoken Content > System
  Voice > Manage Voices, and Sound Workshop lists them first.
- **Voice models** read far more naturally. In the Voice tab choose **Add or
  manage voices**: it installs the optional [Piper](https://github.com/OHF-Voice/piper1-gpl)
  engine (free, GPL, about 135 MB, a second or so per line on an ordinary Mac)
  and downloads voices for it into `voices/`. You can also drop your own Piper
  voice there: `name.onnx` with `name.onnx.json` beside it.
- **Any other speech program** can be a voice. Put a `name.voice.json` in
  `voices/`: `{"locale": "tr_TR", "command": "my-tts --text {text} --out {out}"}`.
  The command must write a WAV file to `{out}`; `{rate}` is also available.

### External speech services and programs

A speech model that runs outside Sound Workshop — a local server such as
Chatterbox or Qwen3-TTS, or your own script — becomes a provider. Choose
**Speech service settings** in the Voices dialog, or create `tts_providers.json`
next to the project (copy `tts_providers.example.json`; `SOUND_WORKSHOP_TTS`
points at a file elsewhere):

```json
{
  "providers": [
    {
      "name": "my-service",
      "type": "http",
      "url": "http://127.0.0.1:8004/tts",
      "voices": [{"name": "narrator", "locale": "en_US"}],
      "performs_emotion": true,
      "fallback": true,
      "timeout": 120
    },
    {
      "name": "my-script",
      "type": "command",
      "command": "/path/to/env/bin/python /path/to/tts_wrapper.py --text {text} --out {out} --voice {voice}",
      "voices": [{"name": "default", "locale": "en_US"}]
    }
  ]
}
```

Its voices appear as `my-service:narrator` in the Voice tab and in `list_voices`.
The macOS voices stay the default: nothing changes until a line names another
voice. With `"fallback": true` a line whose service is not running is read by
the system voice and a note says so; with `false` it is an error. To try a single
service without a file, set `SOUND_WORKSHOP_TTS_URL` (and `SOUND_WORKSHOP_TTS_LOCALE`).

**The HTTP contract.** For every line Sound Workshop sends one request:

```bash
curl -X POST http://127.0.0.1:8004/tts \
  -H "Content-Type: application/json" -H "Accept: audio/wav" \
  -d '{"text": "We are closing.", "voice": "narrator", "language": "en_US", "rate": 175,
       "emotion": "angry", "intensity": 0.8, "reference_audio": null, "format": "wav"}' \
  --output line.wav
```

The service answers `200` with either the WAV file as the body, or JSON
`{"audio_base64": "..."}`. Any sample rate is fine; mono is used. An error
status with a short message in the body is shown to the user. `reference_audio`
is the path of a clip on this machine when there is one (a line's `ref_audio`, or
`voices/<provider>-<voice>/<emotion>.wav`). Set `"performs_emotion": true` if the
service acts the emotion itself, so nothing is added on top. A command provider
receives the same values as `{text}`, `{out}`, `{voice}`, `{rate}`, `{emotion}`,
`{intensity}` and `{reference}`; `docs/examples/tts_wrapper.py` is a template for
wrapping a Python model.

**Audio made elsewhere.** A finished WAV from any other tool joins the library
with **Import WAV** above the library list, or the `import_voice_take` tool. It
can be played and exported with the rest; it is not re-rendered.

**Licences and watermarks.** A model's licence governs what it produces. Some
open models and voices forbid commercial use, some services keep rights to
output, and some (Chatterbox, for one) embed an inaudible watermark in everything
they generate. Check the terms of the model, the voice and any reference clip
before you ship, and only clone a voice you own or have permission to use.

### Emotion

Each line has an `emotion` (neutral, calm, happy, excited, sad, angry, scared,
tired, whisper) and an `intensity` from 0 to 1. It changes the pace, the pitch,
the level, the pause after the line and the colour of the voice: breath for a
whisper, a tremble for fear, a pushed edge for anger, a duller tone for sadness.
Your assistant sets it line by line; when you write lines yourself, put it after
the speaker — `Cashier (angry): We are closing.` — or choose one for the scene.

This is delivery, not acting: a light engine cannot cry or laugh. For that, plug
in a speech model that performs emotions. A `.voice.json` command may use
`{emotion}` and `{intensity}`, and `{reference}`, which is the path of a short
clip of the voice in that emotion if you have put one at
`voices/<voice>/<emotion>.wav` (falling back to `neutral.wav`). An engine that
takes `{emotion}` is left to perform it; nothing is added on top. Only clone a
voice you own or have clear permission to use.

Every voice has its own licence. Some downloadable voices do not allow
commercial use (the Turkish `tr_TR-dfki-medium` is CC BY-NC-SA, for example), so
read a voice's card before shipping it in a game you sell; the dialog links to it.
Changing a voice's pitch keeps its natural resonances, so one voice can play a
man, a woman or a child without sounding like slowed tape.

## Tools

| Tool | What it does |
|---|---|
| `recipe_reference` | The working method, the recipe formats and a cookbook of complete recipes |
| `make_sound` | Renders an effect, an ambience loop or music |
| `make_voice` | Reads lines aloud |
| `make_sound_from_code` | Renders a sound from Python when a recipe is not enough |
| `update_sound` | Re-renders an existing sound in place |
| `list_sounds`, `get_sound` | Searches the library, fetches a recipe |
| `list_voices` | Lists every speech voice and who provides it |
| `import_voice_take` | Brings a WAV made elsewhere into the library |
| `play_sound`, `stop_playback` | Plays on the speakers, stops |
| `export_sounds` | Copies into a game folder and writes the manifest |
| `delete_sound` | Removes a sound from the library |
| `wait_for_request`, `list_requests`, `finish_request` | Handle requests sent from the window |
| `open_app` | Opens the desktop window |

Every tool that makes a sound returns a numeric analysis — length, attack,
brightness, energy per band, how tonal or noisy it is, level over time, and
warnings such as a cut-off ending — because the assistant cannot hear what it
made and has to check its work by numbers.

## Languages

The interface is available in English, Turkish and German; choose one at the
bottom left. It follows the system language on first start.

This document is available in the same three languages:

| Language | README |
|---|---|
| English | [README.md](README.md) |
| Türkçe | [README.tr.md](README.tr.md) |
| Deutsch | [README.de.md](README.de.md) |

To add a language, see [Contributing](#contributing).

## Sound quality, honestly

Sounds are built from oscillators, noise and three physical models. That is
free, instant and entirely yours to ship, and it covers a lot: interface and
arcade sounds, impacts on wood, metal and glass, footsteps, rain, fire, drones,
simple music. It will not pass for a field recording of a busy street or a
human scream; for those you still want recorded or AI-generated audio.

## Limits

- macOS only.
- Synthesized, mono, 44.1 kHz.
- Speech is delivered rather than acted: emotions change pace, pitch and colour,
  but a light engine does not laugh or cry.
- The assistant cannot hear the result; the final judgement is your ear.

## Contributing

```bash
.venv/bin/python -m pytest                 # tests
.venv/bin/python scripts/mcp_smoke.py      # every MCP tool through a real client
.venv/bin/python scripts/ui_snapshot.py    # screenshots of every state (add: <folder> tr)
.venv/bin/python scripts/i18n_keys.py      # translation coverage
.venv/bin/python scripts/make_icons.py     # rebuild the app icons from assets/logo.svg
```

| Path | Contents |
|---|---|
| `sound_workshop/engine.py` | Recipe → audio (effects and music) |
| `sound_workshop/voice.py` | Speech: scenes, pitch, emotion and effects |
| `sound_workshop/tts.py` | Speech providers: system, Piper, command and HTTP |
| `sound_workshop/reference.py` | The recipe formats and working method served to assistants |
| `sound_workshop/mcp_server.py` | The MCP server |
| `sound_workshop/inbox.py`, `runner.py` | Requests sent from the window |
| `sound_workshop/presets.py` | Generators that need no AI |
| `sound_workshop/freecode.py` | Sandbox for assistant-written code |
| `sound_workshop/library.py` | The library and export |
| `sound_workshop/app.py`, `theme.py` | The window and its look |
| `sound_workshop/i18n.py`, `locales/` | Translations |
| `skills/sound-workshop/` | Skill for Claude Code |
| `.claude/skills/` | Skills for developing this project with Claude Code |

**Adding or changing text:** write `tr("English text")` in the code, run
`scripts/i18n_keys.py --update`, then fill in the new empty values in
`sound_workshop/locales/tr.json` and `de.json`. **Adding a language:** copy a
catalogue to `<code>.json`, translate it, and add the code to `LANGUAGES` in
`i18n.py`. A test fails while any string is untranslated.

Your sounds live in `library/`, which is not part of the repository; set
`SOUND_WORKSHOP_LIBRARY` to keep them elsewhere.

History: [CHANGELOG.md](CHANGELOG.md)

## Acknowledgements

The physical models are standard techniques: modal synthesis with partial
ratios of an ideal free bar, the Karplus-Strong plucked string, and granular
noise. The idea of serving sound-design knowledge to coding agents owes a debt
to community skills such as [sfxwright](https://github.com/m4bwav/sfxwright);
no code or text from them is included here.

## License

[MIT](LICENSE)
