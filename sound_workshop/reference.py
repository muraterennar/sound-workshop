"""Reference texts for whoever designs the sounds.

The MCP server serves these through `recipe_reference`, so any connected model
learns the recipe format and the working method from one place. Keep them in
step with engine.py and voice.py: a field that is rendered but not described
here will never be used, and one described but not rendered does nothing.
"""

ENGINE = """\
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

MUSIC = """\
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

VOICE = """\
# Voice scenes

Speech is read by the Mac's built-in voices. Call make_voice with a title and
lines:[{speaker, voice, text, rate, pitch, effect, pause_after}]
- voice: must be a name returned by list_voices, and its
  locale must match the language of `text`, otherwise the words are mangled.
- rate: words per minute, 175 normal, 140 slow/menacing, 210 hurried.
- pitch: semitones -12..12 applied after reading. Use it to tell characters apart
  when only one voice exists for the language (-4 older/male, +3 younger, -8 huge).
- effect: none | radio | telephone | robot | monster | cave | small
- pause_after: seconds of silence after the line (0.2-0.6 in dialogue).
Every line gets a speaker; two characters must not sound the same
(different voice, or same voice with clearly different pitch); spell out numbers
and abbreviations as spoken; one or two sentences per line; never write stage
directions like "(whispering)" into `text` - they would be read aloud.
If the user gave exact lines, keep their wording; only fix what must be spoken
differently. If they described a scene, write the lines yourself, short and
playable, the way game barks and dialogue are written.
"""

CODE = """\
# Free mode

When the recipe format cannot express a sound, write Python instead and call
make_sound_from_code(name, description, code, kind). `code` must define

    def render(sr: int) -> numpy.ndarray:   # mono float array, any amplitude

using only numpy (as np) and scipy, already imported for you as `np` and `scipy`
(import scipy.signal yourself if needed). No file, network, subprocess or
input/output of any kind; the tool normalises and saves the result. Keep it under
30 seconds of audio and a few seconds of compute. Use techniques the recipe engine
lacks: Karplus-Strong strings, granular clouds, modal/resonator banks, physical
impacts, formant filters, waveshaping, feedback networks.
"""

WORKFLOW = """\
# Workflow

You are the sound designer. You cannot hear, so work deliberately:

1. Search first: list_sounds(query). Reuse or adapt what exists.
2. Describe the sound the way a recording would be described - material + action
   + space, one event, no mood words ("heavy oak door slamming shut in a stone
   corridor, short tail", not "scary door"). Use that sentence as `description`,
   then build layers that deliver each part of it: transient, body, tail.
3. Match length and kind to the event: clicks, hits, pickups 0.05-0.5 s one-shot;
   things that repeat (footsteps, impacts) are a "set" with takes=3-4; ambience
   and hums 8-20 s "loop". Gains: UI 0.6-0.8, foley 0.8-1.0, ambience 0.3-0.5.
4. Render with make_sound / make_voice / make_sound_from_code. Pass the user's own
   words as `request` and the game's name as `group`.
5. Check the returned `analysis` against your intent: duration_s far off means the
   envelope or `start` is wrong; brightness_hz under ~400 for something crisp (or
   over ~4000 for something heavy) means wrong wave, filter or pitch;
   level_start_mid_end flat for a hit, or front-loaded for an ambience, means the
   wrong envelope. Fix obvious mismatches with update_sound before involving the user.
6. play_sound so the user can listen, and ask what to change. Never claim it
   sounds right; say what you aimed for.
7. Iterate on the same id with update_sound ("fuller" = lower pitch, more low body;
   "shorter" = shorter decay; "softer" = sine/triangle, slower attack, lowpass).
8. When they are happy, export_sounds into the project's audio folder: wav for
   Unity and Unreal, ogg for Godot and the web.

One event per sound: a door is a handle click, a creak and a slam - three sounds,
named so the order is obvious, with a note on how to sequence them.

For a sound pass over a whole game: read the code for moments that should make a
sound, show the user a table (id, trigger file:line, description, kind, takes) and
let them edit it, then render every row with one coherent palette, export, and
wire the triggers through a small play_sfx(id) helper that reads manifest.json.

The results are synthesized, not recorded: good for retro, arcade and stylised
games. Say so once if the user asks for something that needs a real recording.
"""

TOPICS = {"workflow": [WORKFLOW], "sfx": [ENGINE], "music": [ENGINE, MUSIC], "voice": [VOICE], "code": [CODE]}


def text(topic: str) -> str:
    return "\n\n".join(TOPICS[topic])
