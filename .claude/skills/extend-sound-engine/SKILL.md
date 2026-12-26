---
name: extend-sound-engine
description: Add or change what the Ses Atölyesi synth engine can do — a new recipe field, waveform, filter, effect, drum voice, voice effect or music feature. Use whenever a change touches ses_atolyesi/engine.py or voice.py, when a sound "can't be expressed" in a recipe, when Claude keeps producing recipes the engine rejects, or when asked to make the engine sound better. The engine, the reference text Claude reads and the JSON schema must change together; this skill is the checklist that keeps them in step.
---

# Extending the sound engine

A recipe travels through four places. A feature that exists in only some of them
is a bug that shows up later as "Claude never uses it" or "Claude uses it and
nothing happens":

| Place | File | What it is for |
|---|---|---|
| Engine | `ses_atolyesi/engine.py` (speech: `voice.py`) | Turns the field into sound |
| Reference | `ses_atolyesi/prompts.py` → `ENGINE_REFERENCE`, `MUSIC_REFERENCE`, `VOICE_REFERENCE` | The only description of the format the designing model ever sees — in the app *and* through the MCP tool `recipe_reference` |
| Schema | `ses_atolyesi/prompts.py` → `_LAYER_PROPS`, `_EFFECTS`, `SCHEMAS` | What `claude -p --json-schema` lets the app's Claude return. A field missing here is silently dropped |
| Editor | `ses_atolyesi/app.py` → `LAYER_COLS`, `LINE_COLS`, sliders | Only if a person should tweak it by hand |

## Steps

1. **Write a failing test first** in `tests/test_engine.py`. Test what is audible
   in numbers: duration, peak, dominant frequency via FFT, RMS of a section,
   start/end continuity for loops. See the existing tests for the patterns.
2. **Implement in the engine.** Follow its conventions:
   - Read numbers with `_num(d, key, default)` and bound them with `_clamp`. A
     recipe is model-written input: missing, null, string and absurd values must
     not crash or produce inf/NaN.
   - Unknown fields are ignored; unknown *enumerated values* (a wave name, a drum
     name) raise `RecipeError` with the valid options in the message, because that
     message is what the model reads to correct itself.
   - Everything is mono float at `SR` (44.1 kHz). `_finalize` normalises and
     fades; don't normalise inside a layer.
   - Honour the top-level `transpose` and `time_scale` — the app's quick sliders
     write those, so a new time or pitch parameter that ignores them makes the
     sliders lie.
   - Keep it numpy/scipy and vectorised. A per-sample Python loop over a 20 s
     ambience is seconds of lag on every slider move.
3. **Describe it in the reference** in one or two lines, with units, range and
   what it is good for ("fm_ratio 1–3 + fm_index 2–6 = bell/metal"). Add a line to
   the "how to build common sounds" list when the feature unlocks a kind of sound.
   Write for a model that cannot hear: say what the number does to the sound.
4. **Add it to the schema.** Keep new fields optional; only `wave` and `duration`
   are required on a layer.
5. **Editor column** if it deserves one. Enumerations become a combo box in
   `_fill_table` so nobody can type an invalid value.
6. **Run** `.venv/bin/python -m pytest`, then make one real request through the
   app or MCP that should use the feature and check the returned recipe uses it.
7. **Note it in `CHANGELOG.md`** under "Unreleased".

## Things that have gone wrong before

- **Envelope starvation.** A 0.1 s layer with default decay + release used to
  come out nearly silent because release was allocated before decay. Decay and
  release now shrink proportionally (`_adsr`). When you add a time parameter,
  test it on a 50 ms layer.
- **Loops.** `kind: "loop"` sound effects are crossfaded tail-into-head; music
  loops fold the reverb/release tail back onto the start. Anything that adds a
  tail (delay, reverb) must happen before that step or the loop clicks.
- **Changing defaults changes old sounds.** Library items store recipes, not
  audio decisions; re-rendering an old recipe after a default changed gives a
  different sound. Prefer a new field over a new meaning for an old one.
