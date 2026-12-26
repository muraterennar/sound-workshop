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
  or a physical model, which sounds far less "synth" for real-world objects:
  modal (a struck object) | pluck (a plucked string) | grains (a cloud of tiny
  noise grains). See "Physical models" below.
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

# Physical models

Use these whenever the sound is a real object being hit, plucked or scattered.
They produce their own decay, so leave attack/decay/sustain/release unset; set
`duration` a little longer than the ring and the silent tail is trimmed.

- wave "modal": a struck object. freq = its lowest partial; material: wood | metal
  | glass | stone | plastic | bell | drum (sets the partial ratios and how long it
  rings); ring = seconds to die away (optional; defaults per material: wood 0.09,
  stone 0.05, plastic 0.06, drum 0.25, glass 0.7, metal 1.4, bell 2.2);
  hardness 0..1 = how hard and bright the strike is (0.2 felt mallet, 0.5 knuckle,
  0.9 metal on metal). Size is pitch: a teaspoon on a glass 2000-3500 Hz, a bottle
  600-1200, a door panel 90-200, a sheet-metal locker 150-400, a small bell 800-1500.
- wave "pluck": a plucked or twanged string. freq = pitch (best 60-1200 Hz, no
  glide); ring = seconds; hardness 0..1 = soft finger to hard pick. Also good for
  springs, rubber bands, tight ropes, and as a music instrument.
- wave "grains": hundreds of tiny noise grains. freq = centre frequency; spread =
  octaves the grains scatter over (0 = one pitch, 2 = wide); density = grains per
  second (5 sparse crackle, 40 gravel, 300 rain, 1500 fizz/hiss); grain_ms = grain
  length (2-6 sharp and dry, 15-40 soft). Unlike filtered noise it has texture:
  individual events you can hear.

The three laws that make a sound read as real rather than synthetic:
1. Layer by job. Transient (what touched: 2-30 ms click, noise or grains, bright),
   body (what it is made of: modal or pluck, or a pitched thump), tail (where it
   is: reverb, or a long quiet noise layer). A sound with only a body is a beep.
2. Nothing natural is perfectly steady or perfectly pitched. Give tonal layers a
   small glide (freq_end 2-8% off freq), a slow tremolo of depth 0.1-0.2 on
   sustained sounds, and ask for takes so repeats differ.
3. Size, distance and space are filters. Small and close = dry, bright, short.
   Big = lower freq, longer ring. Far = lowpass 1500-4000 Hz, less transient, more
   reverb. Indoors = reverb 0.1-0.3 with reverb_size 0.1-0.4; hall or cave 0.4-0.6
   with size 0.7-0.9; outdoors = no reverb, maybe a single quiet delay.

How to build common sounds from these parts:
- UI blip/confirm: 1-2 sine or triangle layers 600-1500 Hz, 40-120 ms, sustain 0.
  Rising second note = positive, falling = negative/cancel. For a tactile "tick"
  use modal plastic 1800-3000 Hz, hardness 0.7.
- Coin/pickup: two square notes a fourth or fifth apart, second longer. Realistic
  coin: modal metal 2500-4000 Hz ring 0.4, plus a second one 30-60 ms later a
  fifth higher.
- Jump: square or triangle gliding up one octave in 0.15-0.3 s.
- Laser/zap: saw or square gliding from 1500-3000 Hz down to 150-400 Hz in 0.2 s.
- Explosion: brown + white noise 0.8-1.5 s, lowpass sweeping 3000 -> 150 Hz, a
  sine 90 -> 35 Hz thump under it, distortion 0.3, reverb; add grains (freq 1500,
  spread 3, density 60, grain_ms 8) starting at 0.15 s for falling debris.
- Impact/hit on a body: 30-60 ms noise burst through bandpass + sine 180 -> 60 Hz
  in 0.1 s. On an object: modal of that material + a 5-15 ms noise transient.
- Footstep: 60-90 ms. Gravel = grains (freq 2500, spread 2, density 400, grain_ms
  4) with attack 0.01 decay 0.07 sustain 0; wood floor = modal wood 110-180 Hz +
  short noise through bandpass 600; stone = modal stone 200-300 Hz hardness 0.7;
  metal grating = modal metal 300-500 Hz ring 0.25; grass/leaves = grains freq
  4000 density 150 grain_ms 12; snow = grains freq 1200 spread 1 density 600
  grain_ms 3 through lowpass 2500. Always a set with takes=4, dry.
- Door: creak = saw 80-180 Hz with vibrato_rate 9, vibrato_depth 0.6 through a
  bandpass sweeping 500 -> 1500 at resonance 4; slam = modal wood 95-140 Hz ring
  0.2 hardness 0.6 + noise burst + sine 70 -> 40 Hz, reverb 0.15.
- Glass: clink = modal glass 1800-3200 Hz. Shatter = that, plus grains (freq 5000,
  spread 2, density 250, grain_ms 5) decaying over 0.6 s for the falling shards.
- Metal: clang = modal metal 250-900 Hz hardness 0.8; sword hit adds a second
  modal a tritone above and distortion 0.1; chain or keys = grains freq 4500
  density 50 over modal metal at volume 0.3.
- Swing/whoosh: noise through a bandpass sweeping 300 -> 4000 -> 300 Hz (two
  layers back to back), attack and release each half the length, no reverb.
- Fire: brown noise through lowpass 500 (the roar, volume 0.5, slow tremolo) +
  grains freq 2500 spread 2.5 density 12 grain_ms 5 (the crackle). Loop, 8-12 s.
- Rain: grains freq 5000 spread 2 density 900 grain_ms 4 + pink noise through
  highpass 1500 at volume 0.3. Heavier rain = higher density and a brown layer.
- Water drop: sine gliding 600 -> 1400 Hz in 40 ms, sustain 0, + reverb 0.3.
- Wind/ambience: pink or brown noise, 8-20 s, bandpass with slow cutoff sweep,
  slow tremolo, kind "loop", steady, no events.
- Machine hum/drone: saw or square 50-110 Hz + a fifth above, lowpass 400-900 Hz,
  slow tremolo, kind "loop".
- Alarm: square alternating with arp [0, 5] at arp_rate 4-8.
- Power-up: square with arp [0,4,7,12] arp_rate 16-24 while freq glides up.
- Bell/chime: modal bell 500-1500 Hz; a soft UI chime is modal bell hardness 0.2.
- Plucked instrument, rope twang, spring: pluck.
Use 2-4 layers. Describe ONE event per sound; if the request is really several
events (handle click + creak + slam) make several sounds and tell the user how to
sequence them.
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
Instrument waves may also be "pluck" (guitar, harp, bass: set ring 0.6-2 and
hardness) and "modal" (material bell = glockenspiel/chimes, wood = marimba, metal
= vibraphone-like, drum = toms), which sound much less electronic.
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
- voice: must be a `name` returned by list_voices, exactly as given there (some
  look like "Eddy (en_US)"), and its
  locale must match the language of `text`, otherwise the words are mangled.
- rate: words per minute, 175 normal, 140 slow/menacing, 210 hurried.
- pitch: semitones -12..12. The voice keeps its natural resonances, so a lowered
  voice sounds like a different person rather than slowed tape. Use it to tell
  characters apart when a language has one voice: from a female voice, -5 to -7
  reads as a man, -9 as a big or old man, +3 as a girl, +5 as a child.
- formant: optional semitones for how big the speaker sounds (-3 a large chest,
  +3 a small one). Leave it out and it follows the pitch sensibly; set it only
  for creatures and giants.
- Prefer voices whose `quality` is "neural" (voice models the user added), then
  "enhanced"; "standard" ones are robotic. If a language only has standard
  voices, say once that the user can add natural ones for free from the Voice
  tab of the Sound Workshop window ("Add or manage voices").
- If the request's options name a preferred_voice, the main speaker uses it.
- provider: optional. Who reads the line; only needed to force one. Every voice
  from list_voices already belongs to a provider ("system" is the Mac itself).
- ref_audio: optional path of a short clip for providers that copy a tone or a
  voice from a recording. Leave it out unless the user gave you one.
- emotion: neutral | calm | happy | excited | sad | angry | scared | tired | whisper.
  How the line is delivered: it changes pace, pitch, level, the pause after the
  line and the colour of the voice (breath for a whisper, a tremble for fear, a
  pushed edge for anger). This is what stops a scene from sounding read out.
  Give every line the emotion the character has at that moment, and let it
  change through the scene; a whole scene in one emotion is flat again.
- intensity: 0..1, how strongly (0.3 a hint, 0.6 clear, 1.0 extreme). Default 0.6.
- effect: none | radio | telephone | robot | monster | cave | small
- pause_after: seconds of silence after the line (0.2-0.6 in dialogue).
Every line gets a speaker; two characters must not sound the same
(different voice, or same voice with clearly different pitch); spell out numbers
and abbreviations as spoken; one or two sentences per line; never write stage
directions like "(whispering)" into `text` - they would be read aloud: that is
what `emotion` is for. Punctuation is also performance: a comma is a breath, an
ellipsis a hesitation, short sentences are urgent. Write lines the way they are
said, not the way they are written.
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

1. Search first: list_sounds(query). Reuse or adapt what exists. For a real-world
   sound, read recipe_reference("cookbook") and start from the closest recipe.
2. Describe the sound the way a recording would be described - material + action
   + space, one event, no mood words ("heavy oak door slamming shut in a stone
   corridor, short tail", not "scary door"). Use that sentence as `description`,
   then build layers that deliver each part of it: transient, body, tail.
3. Match length and kind to the event: clicks, hits, pickups 0.05-0.5 s one-shot;
   things that repeat (footsteps, impacts) are a "set" with takes=3-4; ambience
   and hums 8-20 s "loop". Gains: UI 0.6-0.8, foley 0.8-1.0, ambience 0.3-0.5.
4. Render with make_sound / make_voice / make_sound_from_code. Pass the user's own
   words as `request` and the game's name as `group`.
5. Check the returned `analysis` against your intent before the user hears it:
   - duration_s far from what you meant: the envelope, `ring` or `start` is off.
   - attack_ms: a hit, click or pluck should be under 10; a pad or swell 100+.
   - brightness_hz and bands_low_mid_high (share of energy below 250 Hz, 250-4000,
     above 4000): a "heavy" sound needs low > 0.3; a "crisp" or "glassy" one needs
     high > 0.15; mostly-mid with nothing above 4 kHz sounds dull and boxy.
   - tonality 0..1: 1 is a pure tone (reads as a beep), 0 is noise. Struck objects
     sit around 0.4-0.8; gravel, rain, shatter and whooshes under 0.3 (a low rumble
     reads higher because its energy sits in a narrow band).
     A "realistic" request that comes back above 0.9 is still a beep: add a noise
     or grains layer, or use a physical model.
   - level_start_mid_end: a hit must fall away (e.g. 0.3, 0.05, 0.0); an ambience
     must be even; anything that ends above ~0.05 without being a loop cuts off.
   - warnings lists definite faults (silence, cut-off ending, clipping) - fix them.
   Fix mismatches with update_sound, then go on.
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

A WAV made outside Sound Workshop (another speech tool, a recording) joins the
library with import_voice_take(wav_path, name, group, gain, lines); it can then
be played in the window and exported like the rest, but not re-rendered.

The results are synthesized, not recorded: good for retro, arcade and stylised
games. Say so once if the user asks for something that needs a real recording.
"""

COOKBOOK = """\
# Cookbook: complete recipes to adapt

Start from the closest one and change pitch (size), ring and hardness (material
and force), density (how much), and reverb (where). Each is a full recipe.

Wooden door slam, small room:
{"name":"door_slam","description":"heavy wooden door slamming shut in a small room, short tail","kind":"one-shot","gain":0.9,
 "layers":[{"wave":"noise","duration":0.05,"decay":0.045,"sustain":0,"release":0.004,"filter":"bandpass","cutoff":1400,"volume":0.9},
  {"wave":"modal","material":"wood","freq":118,"ring":0.22,"hardness":0.7,"duration":0.4},
  {"wave":"modal","material":"wood","freq":340,"ring":0.12,"hardness":0.8,"duration":0.25,"volume":0.5},
  {"wave":"sine","freq":72,"freq_end":40,"duration":0.18,"attack":0.001,"decay":0.16,"sustain":0,"release":0.01,"volume":0.4}],
 "effects":{"reverb":0.16,"reverb_size":0.25}}

Footstep on gravel (render with takes=4):
{"name":"step_gravel","description":"single footstep on dry gravel, close, dry","kind":"set","gain":0.85,
 "layers":[{"wave":"grains","freq":2600,"spread":2.2,"density":420,"grain_ms":4,"duration":0.11,"attack":0.012,"decay":0.08,"sustain":0,"release":0.01},
  {"wave":"sine","freq":95,"freq_end":60,"duration":0.07,"attack":0.002,"decay":0.06,"sustain":0,"release":0.005,"volume":0.1}]}

Footstep on a wooden floor (takes=4):
{"name":"step_wood","description":"single boot step on a hollow wooden floor, close","kind":"set","gain":0.85,
 "layers":[{"wave":"modal","material":"wood","freq":140,"ring":0.1,"hardness":0.6,"duration":0.2},
  {"wave":"noise","duration":0.03,"decay":0.025,"sustain":0,"release":0.003,"filter":"bandpass","cutoff":900,"resonance":0.8,"volume":0.8}]}

Glass bottle clink:
{"name":"glass_clink","description":"two glass bottles touching, close, dry","kind":"one-shot","gain":0.75,
 "layers":[{"wave":"modal","material":"glass","freq":2300,"ring":0.5,"hardness":0.75,"duration":0.7},
  {"wave":"modal","material":"glass","freq":2950,"ring":0.4,"hardness":0.7,"start":0.035,"duration":0.6,"volume":0.6}]}

Glass shattering on a hard floor:
{"name":"glass_shatter","description":"drinking glass shattering on a tiled floor, shards scattering","kind":"one-shot","gain":0.9,
 "layers":[{"wave":"noise","duration":0.02,"decay":0.018,"sustain":0,"release":0.002,"filter":"highpass","cutoff":3000,"volume":0.8},
  {"wave":"modal","material":"glass","freq":1700,"ring":0.3,"hardness":0.9,"duration":0.4},
  {"wave":"grains","freq":5200,"spread":2,"density":260,"grain_ms":5,"start":0.02,"duration":0.7,"attack":0.005,"decay":0.6,"sustain":0,"release":0.05,"volume":0.8}],
 "effects":{"reverb":0.12,"reverb_size":0.3}}

Metal pipe struck:
{"name":"metal_clang","description":"steel pipe struck with a wrench, workshop","kind":"one-shot","gain":0.85,
 "layers":[{"wave":"noise","duration":0.012,"decay":0.01,"sustain":0,"release":0.002,"filter":"highpass","cutoff":2500,"volume":0.5},
  {"wave":"modal","material":"metal","freq":410,"ring":1.3,"hardness":0.85,"duration":1.6}],
 "effects":{"reverb":0.18,"reverb_size":0.45}}

Coin dropped on a counter:
{"name":"coin_drop","description":"single coin landing and settling on a wooden counter","kind":"one-shot","gain":0.8,
 "layers":[{"wave":"modal","material":"metal","freq":3100,"ring":0.35,"hardness":0.8,"duration":0.45},
  {"wave":"modal","material":"metal","freq":3350,"ring":0.25,"hardness":0.6,"start":0.11,"duration":0.35,"volume":0.6},
  {"wave":"modal","material":"metal","freq":3250,"ring":0.2,"hardness":0.5,"start":0.18,"duration":0.3,"volume":0.4},
  {"wave":"modal","material":"wood","freq":260,"ring":0.05,"hardness":0.4,"duration":0.1,"volume":0.5}]}

Campfire (loop):
{"name":"campfire","description":"small campfire burning, close, steady crackle and low roar","kind":"loop","gain":0.5,
 "layers":[{"wave":"brown","duration":10,"attack":0,"decay":0,"sustain":1,"release":0,"filter":"lowpass","cutoff":520,"tremolo_rate":0.7,"tremolo_depth":0.25,"volume":1.0},
  {"wave":"grains","freq":2600,"spread":2.5,"density":13,"grain_ms":5,"duration":10,"attack":0,"decay":0,"sustain":1,"release":0,"volume":0.6},
  {"wave":"grains","freq":900,"spread":1.5,"density":4,"grain_ms":14,"duration":10,"attack":0,"decay":0,"sustain":1,"release":0,"volume":0.6}]}

Steady rain on a roof (loop):
{"name":"rain_roof","description":"steady rain on a tin roof, heard from inside","kind":"loop","gain":0.45,
 "layers":[{"wave":"grains","freq":5200,"spread":2,"density":950,"grain_ms":4,"duration":10,"attack":0,"decay":0,"sustain":1,"release":0},
  {"wave":"pink","duration":10,"attack":0,"decay":0,"sustain":1,"release":0,"filter":"highpass","cutoff":1500,"volume":0.3},
  {"wave":"grains","freq":1800,"spread":1,"density":60,"grain_ms":9,"duration":10,"attack":0,"decay":0,"sustain":1,"release":0,"volume":0.4}],
 "effects":{"lowpass":7000}}

Sword swing:
{"name":"sword_swing","description":"thin blade swung fast past the listener, outdoors, dry","kind":"set","gain":0.8,
 "layers":[{"wave":"noise","duration":0.16,"attack":0.1,"decay":0.05,"sustain":0,"release":0.01,"filter":"bandpass","cutoff":500,"cutoff_end":4200,"resonance":1.6},
  {"wave":"noise","start":0.13,"duration":0.16,"attack":0.02,"decay":0.13,"sustain":0,"release":0.01,"filter":"bandpass","cutoff":4200,"cutoff_end":700,"resonance":1.6,"volume":0.8}]}

Water drop in a cave:
{"name":"water_drop","description":"single water drop falling into a still pool in a cave","kind":"one-shot","gain":0.7,
 "layers":[{"wave":"sine","freq":620,"freq_end":1450,"duration":0.05,"attack":0.002,"decay":0.045,"sustain":0,"release":0.003},
  {"wave":"sine","freq":1900,"freq_end":1500,"start":0.045,"duration":0.03,"decay":0.025,"sustain":0,"release":0.003,"volume":0.3}],
 "effects":{"reverb":0.5,"reverb_size":0.85}}

Soft interface chime:
{"name":"ui_chime","description":"soft confirmation chime, two rising notes, clean","kind":"one-shot","gain":0.65,
 "layers":[{"wave":"modal","material":"bell","freq":880,"ring":0.5,"hardness":0.2,"duration":0.6},
  {"wave":"modal","material":"bell","freq":1320,"ring":0.6,"hardness":0.2,"start":0.09,"duration":0.7,"volume":0.8}],
 "effects":{"reverb":0.1,"reverb_size":0.3}}
"""

TOPICS = {"workflow": [WORKFLOW], "sfx": [ENGINE], "music": [ENGINE, MUSIC], "voice": [VOICE], "code": [CODE],
          "cookbook": [COOKBOOK]}


def text(topic: str) -> str:
    return "\n\n".join(TOPICS[topic])
