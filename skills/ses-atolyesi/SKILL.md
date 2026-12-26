---
name: ses-atolyesi
description: Make game audio locally with the Ses Atölyesi MCP server (make_sound / make_voice / make_sound_from_code / play_sound / export_sounds) — sound effects, UI sounds, ambience loops, simple chiptune-style music and spoken lines, synthesized on the user's Mac with no AI audio model. Use whenever the user asks for a sound, SFX, jingle, loop, music or voice line for a game ("ses yap", "efekt üret", "oyuna ses ekle", "müzik yap", "seslendir", "make a sound"), wants to tweak or export one made earlier, or wants a sound pass over a project. Prefer this over AI-model audio skills (such as soundbox-* / Mirli) unless the user explicitly asks for those.
---

# Ses Atölyesi: design a sound, render it, let the user hear it

Ses Atölyesi is a local tool. A small synth engine on the user's Mac turns a
JSON **recipe** into WAV files; you are the sound designer who writes the recipe.
Nothing here runs an AI audio model, so nothing heavy loads and nothing freezes:
results are fast (under a second for effects) and sound synthetic — great for
retro, arcade and stylised games, not for realistic foley. Say so once if the
user asks for something that needs a real recording.

Every sound lands in one shared library (the `library/` folder of the Ses
Atölyesi project, or `$SES_ATOLYESI_LIBRARY`), which the desktop app also shows.
The tools return absolute paths, so you never need to guess where files are.

## Tools

| Tool | Use it for |
|---|---|
| `recipe_reference(kind)` | The recipe format for `sfx`, `music`, `voice` or `code`. **Read it before your first recipe of a session** |
| `list_sounds(query, group)` | Search the library — the sound may already exist |
| `make_sound(recipe, takes, group, request)` | Render an effect, ambience loop or music recipe |
| `make_voice(title, lines, group, request)` | Speech through the Mac's built-in voices |
| `make_sound_from_code(name, description, code, kind)` | Python `render(sr)` for sounds a recipe cannot express |
| `update_sound(sound_id, recipe)` | Re-render in place while iterating |
| `get_sound(sound_id)` | A sound's recipe, to edit it |
| `list_voices(language)` | Installed voices and their locales |
| `play_sound(sound_id, take)` / `stop_playback` | Play it on the user's speakers |
| `export_sounds(sound_ids, destination, format)` | Copy into the game project + `manifest.json` |
| `delete_sound(sound_id)` | Only when the user asks |
| `open_app` | Open the desktop window (sliders, layer table, library) |

If the tools are missing, the server is not connected: tell the user to open
the Ses Atölyesi app, go to the MCP tab and press "Claude Code'a bağla" (or run
`claude mcp list` and check `ses-atolyesi`). Do not silently fall back to a
different audio tool.

## Workflow

1. **Search first.** `list_sounds(query=<key nouns>)`. Reuse or adapt a hit
   instead of making a near-duplicate.
2. **Read the reference** for the kind you are about to make, once per session.
3. **Describe before you design.** Put the sound in words the way a sound
   designer would — material + action + space, one event, no mood words
   (`heavy oak door slamming shut in a stone corridor, short tail`, not `scary
   door`). That sentence is the recipe's `description`; then build layers that
   deliver each part of it: transient, body, tail.
4. **Match duration and kind to the event.** Clicks, hits, pickups 0.05–0.5 s
   `one-shot`; footsteps and impacts that repeat are a `set` (ask for
   `takes=3`–`4`); ambience and machine hums 8–20 s `loop`. Gains: UI 0.6–0.8,
   foley 0.8–1.0, ambience 0.3–0.5.
5. **Render**, passing the user's words as `request` and the game's name as
   `group`.
6. **Check by numbers — you cannot hear it.** The result carries an `analysis`:
   - `duration_s` far from what you intended → the envelope or `start` is off.
   - `brightness_hz` under ~400 for something meant to be crisp (or over ~4000
     for something meant to be heavy) → wrong wave, filter or pitch.
   - `level_start_mid_end` flat for a hit, or front-loaded for an ambience →
     wrong envelope.
   Fix obvious mismatches with `update_sound` before involving the user.
7. **Play it** with `play_sound` and ask what to change. Never claim it sounds
   right; say what you aimed for and that they need to judge by ear.
8. **Iterate on the same id** with `update_sound`. Change the thing they named
   ("daha tok" → lower pitch, more low body, less highpass; "daha kısa" → shorter
   decay/duration; "daha yumuşak" → sine/triangle, slower attack, lowpass).
9. **Export when they are happy.** `export_sounds` into the project's audio
   folder: `wav` for Unity/Unreal, `ogg` for Godot/web. Report the paths and,
   if you wired a sound into code, the snippet.

## One event per sound

A door is three sounds: handle click, creak, slam. Make them separately, name
them so the order is obvious (`door_1_handle`, `door_2_creak`, `door_3_slam`),
and tell the user how to sequence them. Games mix; one recipe should not try to.

## Speech

`make_voice` reads lines with macOS voices: intelligible, not acted. Call
`list_voices` first; the voice's locale must match the text's language or the
words come out mangled. Turkish usually has a single voice (Yelda), so tell
characters apart with `pitch` (−4 older/heavier, +3 younger) and `effect`
(`radio`, `telephone`, `robot`, `monster`, `cave`). Give every line a `speaker`,
keep lines to a sentence or two, spell out numbers as spoken, and never put
stage directions like "(fısıldayarak)" in `text` — they are read aloud.

## Sound pass over a whole project

When asked to add sound to a game: read the code for moments that should make a
sound (input handlers, UI, pickups, damage, doors, footsteps, scene ambience),
show the user a table — id, trigger (file:line), description, kind, takes — and
let them edit it. Then render every row with the project name as `group`, keep
one coherent palette, export, and wire the triggers through a small
`play_sfx(id)` helper that reads `manifest.json` rather than scattering file
paths. List anything skipped and why.

## When it is not this skill

- The user explicitly asks for an AI audio model (Mirli / Soundbox) → that tool's own skills.
- They need realistic recordings or sung vocals → say this tool cannot do that.
