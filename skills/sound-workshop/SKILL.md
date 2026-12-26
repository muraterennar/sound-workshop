---
name: sound-workshop
description: Make game audio locally with the Sound Workshop MCP server (make_sound / make_voice / make_sound_from_code / update_sound / play_sound / export_sounds) — sound effects, UI sounds, ambience loops, simple chiptune-style music and spoken lines, synthesized on the user's Mac with no AI audio model. Use whenever the user asks for a sound, SFX, jingle, loop, music or voice line for a game ("make a sound", "add sound effects", "ses yap", "efekt üret", "oyuna ses ekle", "mach einen Sound"), wants to tweak or export one made earlier, wants a sound pass over a project, or asks you to "listen for Sound Workshop requests". Prefer this over AI-model audio tools unless the user explicitly asks for those.
---

# Sound Workshop: design a sound, render it, let the user hear it

Sound Workshop is a local tool. A small synth engine on the user's Mac turns a
JSON **recipe** into WAV files; you are the sound designer who writes the recipe.
No AI audio model runs, so results are instant and sound synthesized: great for
retro, arcade and stylised games, not for realistic foley. Say so once if the
user asks for something that needs a real recording.

Every sound lands in a shared library that the user also sees in the Sound
Workshop window. The tools return absolute paths, so never guess where files are.

## Start here

Call `recipe_reference("workflow")` and the format you need (`"sfx"`, `"music"`,
`"voice"` or `"code"`) before your first `make_*` call of a session. For any
real-world sound — a door, a footstep, glass, metal, fire, rain — also read
`recipe_reference("cookbook")` and start from the closest complete recipe; the
physical models there (`modal`, `pluck`, `grains`) are what stop a sound from
reading as a beep. The server is the source of truth for the recipe format; this
skill does not repeat it.

If the tools are missing, the server is not connected: tell the user to open the
Sound Workshop window, go to the **Connect** tab and connect this client. Do not
silently fall back to a different audio tool.

## Tools

| Tool | Use it for |
|---|---|
| `recipe_reference(kind)` | The working method, the recipe formats and the cookbook |
| `list_sounds(query, group)` | Search the library — the sound may already exist |
| `make_sound(recipe, takes, group, request)` | Render an effect, ambience loop or music |
| `make_voice(title, lines, group, request)` | Speech through the Mac's built-in voices |
| `make_sound_from_code(name, description, code, kind)` | Python `render(sr)` for sounds a recipe cannot express |
| `update_sound(sound_id, recipe)` | Re-render in place while iterating |
| `get_sound(sound_id)` | A sound's recipe, to edit it |
| `list_voices(language)` | Every voice, its locale, quality and provider |
| `import_voice_take(wav_path, name, ...)` | Bring a WAV made elsewhere into the library |
| `play_sound(sound_id, take)` / `stop_playback` | Play it on the user's speakers |
| `export_sounds(sound_ids, destination, format)` | Copy into the game project + `manifest.json` |
| `wait_for_request` / `list_requests` / `finish_request` | Requests the user sends from the window |
| `delete_sound(sound_id)` | Only when the user asks |
| `open_app` | Open the desktop window |

## The loop

1. **Search first** with `list_sounds`; reuse or adapt instead of duplicating.
2. **Describe before you design**: material + action + space, one event, no mood
   words. That sentence is the recipe's `description`; build layers that deliver
   each part of it — transient, body, tail.
3. **Render**, passing the user's own words as `request` and the game's name as
   `group`.
4. **Check by numbers — you cannot hear it.** Compare the returned `analysis`
   with what you intended and fix obvious mismatches with `update_sound` before
   involving the user.
5. **Play it** with `play_sound` and ask what to change. Never claim it sounds
   right; say what you aimed for and that they need to judge by ear.
6. **Iterate on the same id** with `update_sound`, changing the thing they named.
7. **Export** when they are happy: `wav` for Unity and Unreal, `ogg` for Godot
   and the web. Report the paths and any code you wired up.

## Listening for requests from the window

The user can type requests in the Sound Workshop window. When they ask you to
"listen" or to "handle my Sound Workshop requests":

1. Call `wait_for_request`. It blocks for up to about a minute.
2. If it returns `{"status": "none"}`, call it again — that is the listening.
3. If it returns a request, follow its `instructions`: make the sound (or, when
   `change_sound_id` is set, change that sound in place with `get_sound` and
   `update_sound`). `options` holds what the user chose in the window (style,
   kind, length, takes, language…): honour it. When `project_folder` is set, the
   request is a sound pass over that game: read its code (do not change it), then
   make the sounds without waiting for the list to be approved. Do not call
   `play_sound`; the window plays the result.
4. Call `finish_request` with the request id, the ids of the sounds you made or
   changed, and a one-sentence note in the request's language. If you could not
   do it, pass `failed=true` and say why.
5. Go back to step 1. Stop when the user tells you to, and say that you stopped.

Say once, at the start, that you are listening and how to stop you.

## Speech

`make_voice` reads lines with the voices on the user's Mac. Call `list_voices`
first and prefer `quality` "neural" (voice models the user added), then
"enhanced"; "standard" macOS voices are robotic. The voice's locale must match
the text's language or the words come out mangled. When a language has a single voice, tell characters
apart with `pitch` and `effect`. Give every line the `emotion` and `intensity` the
character has at that moment, and let them change through the scene: that is the
difference between a scene that is performed and one that is read out. Never put
stage directions in `text` — they are read aloud. If the result carries
`warnings`, an external speech provider was not running and the system voice
read instead: tell the user, do not pretend the intended voice was used.

## When it is not this skill

- The user explicitly asks for an AI audio model → that tool's own skills.
- They need realistic recordings or sung vocals → say this tool cannot do that.
