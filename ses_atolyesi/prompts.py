"""Claude'a giden talimatlar ve yanıt şemaları.

Her mod bir soundbox skill'ine bağlıdır. Skill dosyaları her istekte diskten
okunup talimata eklenir; skill'i güncellersen uygulama da yeni kuralları kullanır.
Skill'lerin Mirli'ye ses ürettiren adımları burada geçersizdir: ses, tarifle
bu uygulamanın motorunda üretilir.
"""
from __future__ import annotations

import json
from pathlib import Path

SKILLS_DIR = Path.home() / ".claude" / "skills"
SKILL_FILES = {
    "soundbox-sfx": ["SKILL.md", "references/prompting.md"],
    "soundbox-sound-pass": ["SKILL.md"],
    "soundbox-voice-story": ["SKILL.md"],
}
MODE_SKILLS = {
    "sfx": ["soundbox-sfx"],
    "music": ["soundbox-sfx"],
    "code": ["soundbox-sfx"],
    "voice": ["soundbox-voice-story"],
    "pass": ["soundbox-sound-pass", "soundbox-sfx"],
}


def skill_status(name: str) -> bool:
    return (SKILLS_DIR / name / "SKILL.md").is_file()


def load_skill(name: str) -> str:
    parts = []
    for rel in SKILL_FILES.get(name, ["SKILL.md"]):
        path = SKILLS_DIR / name / rel
        if path.is_file():
            parts.append(f"--- {name}/{rel} ---\n{path.read_text(encoding='utf-8')}")
    return "\n\n".join(parts)


ADAPTATION = """\
You are the sound designer behind a desktop tool called "Ses Atölyesi". The user is
making a game and wants usable, non-professional placeholder-to-shippable audio.

The skill text below is the user's own working method and you MUST follow its
judgement: how to describe a sound (material + action + space), how long each kind
of sound should be, one-shot / set / loop kinds, one event per sound, layering,
default gains, inventory-before-generation, casting and line writing.

One thing differs: the Mirli server and every `mirli.*` tool are NOT available and
must never be mentioned or called. Wherever the skill says to generate through
Mirli, you instead author the sound yourself for this tool's built-in engine, in
the output format described below. You cannot hear the result, so be deliberate.
Write `name` as a short snake_case ASCII id and `description` in the user's
language, phrased the way the skill says a prompt should be written.
"""

ENGINE_REFERENCE = """\
# The synth engine (44.1 kHz mono)

A sound recipe is JSON: {name, description, kind, gain, layers[], effects{}}.
`kind`: "one-shot" | "set" (several takes picked at random) | "loop" (seamless).
`gain` 0..1 is the final peak level: UI 0.6-0.8, foley 0.8-1.0, ambience 0.3-0.5.

Each layer is one oscillator with its own envelope and filter:
- wave: sine | square | saw | triangle | noise (white) | pink | brown
- start, duration: seconds. duration is the layer's whole length incl. release.
- freq, freq_end: Hz; pitch glides from freq to freq_end over the layer.
  curve: "exp" (default, musical) | "lin". Ignored by noise waves.
- volume 0..1 (relative mix between layers)
- attack, decay, sustain (0..1 level), release: seconds. Percussive = tiny attack,
  sustain 0, decay ~ the length. Decay and release are exponential.
- duty 0.05..0.95 (square only; 0.125/0.25 = thin retro)
- vibrato_rate Hz, vibrato_depth semitones; tremolo_rate Hz, tremolo_depth 0..1
- fm_ratio, fm_index: FM (ratio 1-3 + index 2-6 = bell/metal; ratio 0.5 = growl)
- arp: [semitone offsets], arp_rate: steps per second (retro arpeggio)
- filter: none | lowpass | highpass | bandpass; cutoff, cutoff_end (Hz, sweeps),
  resonance 0.3..20 (0.7 flat, 4+ whistly)

effects (whole sound): distortion 0..1, bitcrush 0..1, lowpass Hz, highpass Hz,
delay_time s, delay_feedback 0..0.9, delay_mix 0..1, reverb 0..1 (mix),
reverb_size 0..1 (0.1 small room, 0.9 hall).

How to build common sounds from these parts:
- UI blip/confirm: 1-2 sine or triangle layers 600-1500 Hz, 40-120 ms, sustain 0.
  Rising second note = positive, falling = negative/cancel.
- Coin/pickup: two square notes a fourth or fifth apart, second longer.
- Jump: square or triangle gliding up one octave in 0.15-0.3 s.
- Laser/zap: saw or square gliding from 1500-3000 Hz down to 150-400 Hz in 0.2 s.
- Explosion: brown + white noise 0.8-1.5 s, lowpass sweeping 3000 -> 150 Hz, a
  sine 90 -> 35 Hz thump under it, distortion 0.3, a little reverb.
- Impact/hit: 30-60 ms noise burst through bandpass + sine 180 -> 60 Hz in 0.1 s.
- Footstep: 60-90 ms noise through bandpass (gravel 2-4 kHz, wood 300-800 Hz,
  metal with fm) + low thump 80-120 Hz; dry.
- Door/creak: saw 80-180 Hz with slow vibrato and bandpass sweep, then an impact.
- Wind/ambience: pink or brown noise, 8-20 s, bandpass with slow cutoff sweep,
  slow tremolo, kind "loop", steady, no events.
- Machine hum/drone: saw or square 50-110 Hz + a fifth above, lowpass 400-900 Hz,
  slow tremolo, kind "loop".
- Alarm: square alternating with arp [0, 5] at arp_rate 4-8.
- Power-up: square with arp [0,4,7,12] arp_rate 16-24 while freq glides up.
Use 2-4 layers for body + transient + tail. Describe ONE event per sound; if the
request is really several events (handle click + creak + slam) return several
sounds and say in `notes` how to sequence them.
"""

MUSIC_REFERENCE = """\
# Music recipes

{type:"music", name, description, kind, bpm, gain, tracks[], effects{}}
`kind` "loop" (default, wraps seamlessly at the end) or "one-shot" (jingle/sting).
A track is either melodic:
  {name, volume 0..1, instrument:{...layer fields above except start/duration/freq},
   notes:"C4:1 E4:0.5 -:0.5 [C3 E3 G3]:2", effects:{...}}
  notes are space-separated `NOTE:beats`; `-` is a rest; `[A B C]` is a chord;
  octave 4 holds middle C; sharps `#`, flats `b`. Beats default to 1.
or drums:
  {name, type:"drums", volume, steps_per_beat:4,
   patterns:{kick:"x---x---x---x---", snare:"----x-------x---", hat:"x-x-x-x-x-x-x-x-"}}
  drums: kick, snare, hat, openhat, clap, tom, perc. `x` hit, `X` accent, `o` ghost,
  `-` rest. `|` and spaces are ignored, so you may group bars.
The longest track sets the length; shorter tracks repeat to fill it. Make every
track a whole number of bars (4 beats each) so repeats line up; 4-16 bars total.
Typical instruments: lead = square duty 0.25 with light vibrato; bass = triangle
or saw with lowpass 600; pad = saw, attack 0.3, release 0.6, lowpass 1200; pluck =
triangle sustain 0 decay 0.25; bell = sine with fm_ratio 3.5 fm_index 3.
Keep to one key, give the bass the chord roots, leave space in the melody, and end
the last bar so it leads back into the first. Balance: drums 0.7-0.9, bass 0.6,
lead 0.5, pad 0.3.
"""

VOICE_REFERENCE = """\
# Voice scenes

Speech is read by the Mac's built-in voices. Return a scene:
{title, lines:[{speaker, voice, text, rate, pitch, effect, pause_after}]}
- voice: MUST be one of the installed voice names given in the request, and its
  locale must match the language of `text`, otherwise the words are mangled.
- rate: words per minute, 175 normal, 140 slow/menacing, 210 hurried.
- pitch: semitones -12..12 applied after reading. Use it to tell characters apart
  when only one voice exists for the language (-4 older/male, +3 younger, -8 huge).
- effect: none | radio | telephone | robot | monster | cave | small
- pause_after: seconds of silence after the line (0.2-0.6 in dialogue).
Per the skill: every line gets a speaker; two characters must not sound the same
(different voice, or same voice with clearly different pitch); spell out numbers
and abbreviations as spoken; one or two sentences per line; never write stage
directions like "(whispering)" into `text` - they would be read aloud.
If the user gave exact lines, keep their wording; only fix what must be spoken
differently. If they described a scene, write the lines yourself, short and
playable, the way game barks and dialogue are written.
"""

CODE_REFERENCE = """\
# Free mode

The engine's recipe format is not flexible enough for this request, so write
Python instead. Return {name, description, kind, code}. `code` must define

    def render(sr: int) -> numpy.ndarray:   # mono float array, any amplitude

using only numpy (as np) and scipy, already imported for you as `np` and `scipy`
(import scipy.signal yourself if needed). No file, network, subprocess or
input/output of any kind; the tool normalises and saves the result. Keep it under
30 seconds of audio and a few seconds of compute. Use techniques the recipe engine
lacks: Karplus-Strong strings, granular clouds, modal/resonator banks, physical
impacts, formant filters, waveshaping, feedback networks.
"""

PASS_REFERENCE = """\
# Sound pass

You have Read, Glob and Grep on the user's game project (your working directory).
Follow the sound-pass skill: read enough of the project to inventory the moments
that should make a sound - input handlers, UI buttons, state changes, pickups,
damage, doors, footsteps, scene ambience - then author every sound.
Be economical: start with Glob for scripts (Unity: Assets/**/*.cs, skipping
Library/, Packages/, Plugins/ and third-party folders; Godot: **/*.gd; web: src/),
Grep for existing audio hooks (AudioSource, PlayOneShot, AudioClip, play(, sfx),
and read only the files that define gameplay events. Do not read binary, scene or
asset files. Stop exploring once you can name the events.
Return items[] with: id (snake_case, reuse the project's naming if it has one),
trigger (file:line or class.method where it should play), kind, variations (for
sets: 3-4), and a full recipe. Keep one coherent palette. Respect the limit on the
number of sounds the user gives. Put anything that needs speech or music, or that
you chose to leave out, in skipped[] with the reason.
"""

# ------------------------------------------------------------------ şemalar

_NUM = {"type": "number"}
_STR = {"type": "string"}
_LAYER_PROPS = {
    "wave": {"type": "string", "enum": ["sine", "square", "saw", "triangle", "noise", "pink", "brown"]},
    "start": _NUM, "duration": _NUM, "freq": _NUM, "freq_end": _NUM,
    "curve": {"type": "string", "enum": ["exp", "lin"]},
    "volume": _NUM, "attack": _NUM, "decay": _NUM, "sustain": _NUM, "release": _NUM,
    "duty": _NUM, "vibrato_rate": _NUM, "vibrato_depth": _NUM,
    "tremolo_rate": _NUM, "tremolo_depth": _NUM, "fm_ratio": _NUM, "fm_index": _NUM,
    "arp": {"type": "array", "items": _NUM}, "arp_rate": _NUM,
    "filter": {"type": "string", "enum": ["none", "lowpass", "highpass", "bandpass"]},
    "cutoff": _NUM, "cutoff_end": _NUM, "resonance": _NUM,
}
_EFFECTS = {"type": "object", "properties": {k: _NUM for k in (
    "distortion", "bitcrush", "lowpass", "highpass", "delay_time", "delay_feedback",
    "delay_mix", "reverb", "reverb_size")}}
_KIND = {"type": "string", "enum": ["one-shot", "set", "loop"]}
LAYER = {"type": "object", "properties": _LAYER_PROPS, "required": ["wave", "duration"]}
SFX_RECIPE = {
    "type": "object",
    "properties": {"name": _STR, "description": _STR, "kind": _KIND, "gain": _NUM,
                   "layers": {"type": "array", "items": LAYER, "minItems": 1},
                   "effects": _EFFECTS},
    "required": ["name", "description", "kind", "layers"],
}
_INSTRUMENT = {"type": "object", "properties": {
    k: v for k, v in _LAYER_PROPS.items() if k not in ("start", "duration", "freq")}}
MUSIC_RECIPE = {
    "type": "object",
    "properties": {
        "type": {"type": "string", "enum": ["music"]},
        "name": _STR, "description": _STR, "bpm": _NUM, "gain": _NUM,
        "kind": {"type": "string", "enum": ["loop", "one-shot"]},
        "tracks": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "properties": {
                "name": _STR, "type": {"type": "string", "enum": ["melodic", "drums"]},
                "volume": _NUM, "instrument": _INSTRUMENT, "notes": _STR,
                "steps_per_beat": _NUM,
                "patterns": {"type": "object", "additionalProperties": _STR},
                "effects": _EFFECTS},
            "required": ["name"]}},
        "effects": _EFFECTS},
    "required": ["type", "name", "description", "bpm", "tracks"],
}
SCHEMAS = {
    "sfx": {"type": "object", "properties": {
        "sounds": {"type": "array", "items": SFX_RECIPE, "minItems": 1},
        "notes": _STR}, "required": ["sounds"]},
    "music": {"type": "object", "properties": {"music": MUSIC_RECIPE, "notes": _STR},
              "required": ["music"]},
    "voice": {"type": "object", "properties": {
        "title": _STR,
        "lines": {"type": "array", "minItems": 1, "items": {
            "type": "object",
            "properties": {"speaker": _STR, "voice": _STR, "text": _STR, "rate": _NUM,
                           "pitch": _NUM, "pause_after": _NUM,
                           "effect": {"type": "string", "enum": [
                               "none", "radio", "telephone", "robot", "monster", "cave", "small"]}},
            "required": ["speaker", "voice", "text"]}},
        "notes": _STR}, "required": ["title", "lines"]},
    "code": {"type": "object", "properties": {
        "name": _STR, "description": _STR, "kind": _KIND, "code": _STR, "notes": _STR},
        "required": ["name", "description", "code"]},
    "pass": {"type": "object", "properties": {
        "project": _STR,
        "items": {"type": "array", "items": {
            "type": "object",
            "properties": {"id": _STR, "trigger": _STR, "kind": _KIND,
                           "variations": {"type": "integer"}, "recipe": SFX_RECIPE},
            "required": ["id", "trigger", "kind", "recipe"]}},
        "skipped": {"type": "array", "items": {
            "type": "object", "properties": {"what": _STR, "why": _STR}, "required": ["what", "why"]}},
        "notes": _STR}, "required": ["project", "items"]},
}
_REFERENCES = {
    "sfx": [ENGINE_REFERENCE],
    "music": [ENGINE_REFERENCE, MUSIC_REFERENCE],
    "voice": [VOICE_REFERENCE],
    "code": [CODE_REFERENCE],
    "pass": [ENGINE_REFERENCE, PASS_REFERENCE],
}


def system_prompt(mode: str) -> str:
    skills = "\n\n".join(filter(None, (load_skill(s) for s in MODE_SKILLS[mode])))
    if not skills:
        skills = "(The skill files were not found on disk; rely on the references below.)"
    return "\n\n".join([
        ADAPTATION, "# The user's skills (follow these)\n\n" + skills, *_REFERENCES[mode],
        "Answer only through the structured output. Put anything the user should know "
        "(how to sequence layers, what you could not do) in `notes`, in the user's language.",
    ])


def user_prompt(request: str, options: dict | None = None, current: dict | None = None) -> str:
    """İstek metni + arayüzde seçilenler (+ düzeltme isteniyorsa eldeki tarif)."""
    lines = []
    for key, value in (options or {}).items():
        if value not in (None, "", [], "Otomatik"):
            lines.append(f"- {key}: {value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)}")
    out = ""
    if lines:
        out += "Seçenekler:\n" + "\n".join(lines) + "\n\n"
    if current is not None:
        out += ("Şu anki sürüm (bunu düzelt, aynı biçimde tek bir sonuç döndür):\n"
                + json.dumps(current, ensure_ascii=False, indent=1) + "\n\nİstenen değişiklik: ")
    else:
        out += "İstek: "
    return out + request.strip()
