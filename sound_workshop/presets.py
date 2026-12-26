"""Built-in generators that need no AI at all.

The app uses these when Claude Code is not installed, or when the user just
wants a quick starting point: a category picks a recipe template, a random seed
varies it, and the result is an ordinary recipe that can be edited like any other.
"""
from __future__ import annotations

import random
import re

from .i18n import N_
from .voice import EMOTIONS

# category id -> English label (shown translated); the order is the menu order
CATEGORIES = {
    "ui": N_("Interface (click, confirm, error)"), "pickup": N_("Pickup / reward"), "jump": N_("Jump / movement"),
    "hit": N_("Impact / hit"), "strike": N_("Object strike (wood, metal, glass)"), "laser": N_("Shot / laser"), "explosion": N_("Explosion"), "footstep": N_("Footstep"),
    "door": N_("Door / mechanical"), "machine": N_("Machine / device"), "alarm": N_("Alarm / warning"),
    "ambience": N_("Ambience"),
}
STYLES = {"retro": N_("8-bit retro"), "soft": N_("Soft / modern"), "dark": N_("Dark / horror"), "scifi": N_("Sci-fi"),
          "cartoon": N_("Cartoon")}
MOODS = {"calm": N_("Calm"), "tense": N_("Tense / eerie"), "happy": N_("Cheerful"), "sad": N_("Sad"), "action": N_("Action"),
         "mystery": N_("Mysterious"), "victory": N_("Victory")}


def _r(rng: random.Random, lo: float, hi: float, digits: int = 3) -> float:
    return round(rng.uniform(lo, hi), digits)


def _ui(rng):
    f = _r(rng, 700, 1400, 0)
    up = rng.random() < 0.7
    return {"name": "ui_blip", "description": "short interface blip, two tones, clean and dry",
            "kind": "one-shot", "gain": 0.7, "layers": [
                {"wave": "sine", "freq": f, "duration": 0.06, "decay": 0.05, "sustain": 0, "release": 0.01},
                {"wave": "triangle", "freq": round(f * (1.5 if up else 0.75)), "start": 0.055,
                 "duration": 0.1, "decay": 0.08, "sustain": 0, "release": 0.02, "volume": 0.7}]}


def _pickup(rng):
    f = _r(rng, 800, 1100, 0)
    return {"name": "pickup", "description": "coin pickup, two rising square notes, bright and dry",
            "kind": "one-shot", "gain": 0.8, "layers": [
                {"wave": "square", "duty": 0.25, "freq": f, "duration": 0.07, "decay": 0.05, "sustain": 0.4,
                 "release": 0.02},
                {"wave": "square", "duty": 0.25, "freq": round(f * rng.choice([1.335, 1.5])), "start": 0.065,
                 "duration": _r(rng, 0.25, 0.4), "decay": 0.25, "sustain": 0, "release": 0.03}]}


def _jump(rng):
    f = _r(rng, 220, 380, 0)
    return {"name": "jump", "description": "quick upward pitch sweep, light and springy",
            "kind": "one-shot", "gain": 0.8, "layers": [
                {"wave": rng.choice(["square", "triangle"]), "duty": 0.5, "freq": f,
                 "freq_end": round(f * _r(rng, 1.8, 2.6)), "duration": _r(rng, 0.14, 0.24), "attack": 0.004,
                 "decay": 0.12, "sustain": 0.3, "release": 0.04}]}


def _hit(rng):
    return {"name": "hit", "description": "short dull impact, body thump with a noise snap, dry",
            "kind": "set", "gain": 0.9, "layers": [
                {"wave": "noise", "duration": 0.05, "attack": 0.001, "decay": 0.045, "sustain": 0, "release": 0.004,
                 "filter": "bandpass", "cutoff": _r(rng, 1200, 2600, 0), "resonance": 0.9, "volume": 0.7},
                {"wave": "sine", "freq": _r(rng, 150, 220, 0), "freq_end": 55, "duration": 0.12, "attack": 0.001,
                 "decay": 0.11, "sustain": 0, "release": 0.01}]}


def _laser(rng):
    return {"name": "laser", "description": "short electronic zap with a falling pitch sweep",
            "kind": "one-shot", "gain": 0.8, "layers": [
                {"wave": rng.choice(["saw", "square"]), "freq": _r(rng, 1500, 2800, 0),
                 "freq_end": _r(rng, 150, 400, 0), "duration": _r(rng, 0.15, 0.28), "attack": 0.002,
                 "decay": 0.15, "sustain": 0.2, "release": 0.04},
                {"wave": "noise", "duration": 0.03, "decay": 0.025, "sustain": 0, "release": 0.003,
                 "filter": "highpass", "cutoff": 4000, "volume": 0.3}]}


def _explosion(rng):
    d = _r(rng, 0.9, 1.5)
    return {"name": "explosion", "description": "low rumbling blast, noise burst sinking into a thump",
            "kind": "one-shot", "gain": 0.95, "layers": [
                {"wave": "brown", "duration": d, "attack": 0.003, "decay": d * 0.8, "sustain": 0, "release": 0.1,
                 "filter": "lowpass", "cutoff": 2600, "cutoff_end": 160},
                {"wave": "noise", "duration": 0.35, "attack": 0.001, "decay": 0.3, "sustain": 0, "release": 0.03,
                 "filter": "lowpass", "cutoff": 5000, "cutoff_end": 700, "volume": 0.6},
                {"wave": "sine", "freq": _r(rng, 80, 110, 0), "freq_end": 34, "duration": 0.5, "attack": 0.002,
                 "decay": 0.45, "sustain": 0, "release": 0.04}],
            "effects": {"distortion": 0.3, "reverb": 0.2, "reverb_size": 0.5}}


def _footstep(rng):
    surface = rng.choice(["gravel", "wood", "stone", "grass"])
    thump = {"wave": "sine", "freq": _r(rng, 85, 120, 0), "freq_end": 60, "duration": 0.07, "attack": 0.002,
             "decay": 0.06, "sustain": 0, "release": 0.005, "volume": 0.1}
    if surface == "gravel":
        layers = [{"wave": "grains", "freq": _r(rng, 2200, 3000, 0), "spread": 2.2, "density": 420, "grain_ms": 4,
                   "duration": 0.11, "attack": 0.012, "decay": 0.08, "sustain": 0, "release": 0.01}, thump]
    elif surface == "grass":
        layers = [{"wave": "grains", "freq": _r(rng, 3500, 4500, 0), "spread": 1.5, "density": 160, "grain_ms": 12,
                   "duration": 0.14, "attack": 0.02, "decay": 0.1, "sustain": 0, "release": 0.02}, thump]
    else:
        freq = _r(rng, 120, 170, 0) if surface == "wood" else _r(rng, 200, 300, 0)
        layers = [{"wave": "modal", "material": surface, "freq": freq, "hardness": 0.6, "duration": 0.2},
                  {"wave": "noise", "duration": 0.03, "decay": 0.025, "sustain": 0, "release": 0.003,
                   "filter": "bandpass", "cutoff": 900, "resonance": 0.8, "volume": 0.7}]
    return {"name": f"footstep_{surface}", "description": f"single footstep on {surface}, close, dry",
            "kind": "set", "gain": 0.85, "layers": layers}


def _strike(rng):
    material = rng.choice(["wood", "metal", "glass"])
    freq = {"wood": _r(rng, 180, 420, 0), "metal": _r(rng, 300, 900, 0), "glass": _r(rng, 1600, 3000, 0)}[material]
    return {"name": f"{material}_strike", "description": f"a {material} object struck once, close, small room",
            "kind": "set", "gain": 0.85, "layers": [
                {"wave": "noise", "duration": 0.012, "decay": 0.01, "sustain": 0, "release": 0.002,
                 "filter": "highpass", "cutoff": 2500, "volume": 0.5},
                {"wave": "modal", "material": material, "freq": freq, "hardness": _r(rng, 0.5, 0.9, 2),
                 "duration": 2.0}],
            "effects": {"reverb": 0.12, "reverb_size": 0.3}}


def _door(rng):
    f = _r(rng, 90, 160, 0)
    return {"name": "door", "description": "creaking hinge followed by a dull latch, small room",
            "kind": "one-shot", "gain": 0.85, "layers": [
                {"wave": "saw", "freq": f, "freq_end": round(f * 1.35), "duration": 0.9, "attack": 0.05,
                 "decay": 0.3, "sustain": 0.6, "release": 0.15, "vibrato_rate": 9, "vibrato_depth": 0.6,
                 "filter": "bandpass", "cutoff": 500, "cutoff_end": 1500, "resonance": 4, "volume": 0.6},
                {"wave": "noise", "start": 0.95, "duration": 0.05, "decay": 0.045, "sustain": 0, "release": 0.004,
                 "filter": "bandpass", "cutoff": 1400, "volume": 0.9},
                {"wave": "modal", "material": "wood", "start": 0.95, "freq": _r(rng, 100, 135, 0), "ring": 0.2,
                 "hardness": 0.7, "duration": 0.4},
                {"wave": "sine", "start": 0.95, "freq": 72, "freq_end": 40, "duration": 0.18, "decay": 0.16,
                 "sustain": 0, "release": 0.01, "volume": 0.4}],
            "effects": {"reverb": 0.12, "reverb_size": 0.2}}


def _machine(rng):
    f = _r(rng, 50, 90, 0)
    return {"name": "machine_hum", "description": "steady machine hum with a slow pulse, close and even",
            "kind": "loop", "gain": 0.45, "layers": [
                {"wave": "saw", "freq": f, "duration": 6, "attack": 0, "decay": 0, "sustain": 1, "release": 0,
                 "filter": "lowpass", "cutoff": _r(rng, 400, 800, 0), "tremolo_rate": _r(rng, 2, 6, 1),
                 "tremolo_depth": 0.25},
                {"wave": "square", "freq": round(f * 1.5), "duration": 6, "attack": 0, "decay": 0, "sustain": 1,
                 "release": 0, "filter": "lowpass", "cutoff": 500, "volume": 0.3}]}


def _alarm(rng):
    return {"name": "alarm", "description": "two-tone alarm alternating between pitches, insistent",
            "kind": "loop", "gain": 0.7, "layers": [
                {"wave": "square", "duty": 0.5, "freq": _r(rng, 600, 900, 0), "duration": 2, "attack": 0.005,
                 "decay": 0, "sustain": 1, "release": 0.005, "arp": [0, rng.choice([4, 5, 7])],
                 "arp_rate": rng.choice([4, 6, 8]), "filter": "lowpass", "cutoff": 3500}]}


def _ambience(rng):
    c = _r(rng, 300, 900, 0)
    return {"name": "ambience", "description": "soft steady wind, even and without events, wide open space",
            "kind": "loop", "gain": 0.4, "layers": [
                {"wave": "pink", "duration": 12, "attack": 0, "decay": 0, "sustain": 1, "release": 0,
                 "filter": "bandpass", "cutoff": c, "cutoff_end": round(c * 1.6), "resonance": 0.8,
                 "tremolo_rate": 0.15, "tremolo_depth": 0.3},
                {"wave": "brown", "duration": 12, "attack": 0, "decay": 0, "sustain": 1, "release": 0,
                 "filter": "lowpass", "cutoff": 250, "volume": 0.5}],
            "effects": {"reverb": 0.2, "reverb_size": 0.7}}


_SFX = {"ui": _ui, "pickup": _pickup, "jump": _jump, "hit": _hit, "laser": _laser, "explosion": _explosion,
        "footstep": _footstep, "strike": _strike, "door": _door, "machine": _machine, "alarm": _alarm, "ambience": _ambience}


def _apply_style(recipe: dict, style: str) -> dict:
    fx = recipe.setdefault("effects", {})
    tonal = [l for l in recipe["layers"] if l["wave"] in ("sine", "square", "saw", "triangle")]
    # physical-model layers keep their material: a style changes the electronics, not the object
    if style == "retro":
        for layer in tonal:
            layer["wave"] = "square"
            layer.setdefault("duty", 0.25)
        fx["bitcrush"] = 0.25
    elif style == "soft":
        for layer in tonal:
            layer["wave"] = "sine" if layer["wave"] != "triangle" else "triangle"
        fx["lowpass"] = 5000
    elif style == "dark":
        recipe["transpose"] = -6
        fx["reverb"] = max(fx.get("reverb", 0), 0.35)
        fx["reverb_size"] = 0.8
    elif style == "scifi":
        for layer in tonal:
            layer.update(fm_ratio=2.0, fm_index=3.0)
        fx.update(delay_time=0.09, delay_feedback=0.35, delay_mix=0.25)
    elif style == "cartoon":
        recipe["transpose"] = 5
        for layer in tonal:
            if "freq_end" in layer:
                layer["freq_end"] = round(layer["freq"] + (layer["freq_end"] - layer["freq"]) * 1.5)
                layer["freq_end"] = max(40, layer["freq_end"])
    if not fx:
        recipe.pop("effects")
    return recipe


def sfx(category: str, style: str = "", duration: float = 0.0, kind: str = "",
        seed: int | None = None) -> dict:
    """A ready-made sound-effect recipe. Unknown categories fall back to a UI blip."""
    rng = random.Random(seed)
    recipe = _apply_style(_SFX.get(category, _ui)(rng), style)
    if kind in ("one-shot", "set", "loop"):
        recipe["kind"] = kind
    if duration > 0:
        total = max(l.get("start", 0) + l["duration"] for l in recipe["layers"])
        recipe["time_scale"] = round(max(0.1, min(10.0, duration / total)), 3)
    recipe["seed"] = rng.randrange(1, 10**6)
    return recipe


# mood -> (scale as semitones, chord roots as scale degrees, bpm, root MIDI note)
_MOOD = {
    "calm": ([0, 2, 4, 7, 9], [0, 3, 4, 3], 84, 60),
    "tense": ([0, 1, 3, 5, 7, 8, 10], [0, 1, 0, 6], 72, 57),
    "happy": ([0, 2, 4, 5, 7, 9, 11], [0, 4, 5, 3], 124, 60),
    "sad": ([0, 2, 3, 5, 7, 8, 10], [0, 5, 3, 4], 76, 57),
    "action": ([0, 2, 3, 5, 7, 8, 10], [0, 0, 5, 6], 146, 52),
    "mystery": ([0, 2, 3, 5, 7, 9, 10], [0, 3, 1, 4], 90, 55),
    "victory": ([0, 2, 4, 5, 7, 9, 11], [0, 3, 4, 0], 132, 60),
}
_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]


def _note(midi: int) -> str:
    return f"{_NAMES[midi % 12]}{midi // 12 - 1}"


def music(mood: str = "calm", style: str = "", bars: int = 4, bpm: int = 0, loop: bool = True,
          seed: int | None = None) -> dict:
    """A small procedural loop: chords, bass, a wandering lead and drums."""
    rng = random.Random(seed)
    scale, degrees, tempo, root = _MOOD.get(mood, _MOOD["calm"])
    bars = max(1, min(16, bars or 4))

    def pitch(degree: int, octave: int = 0) -> int:
        return root + 12 * (octave + degree // len(scale)) + scale[degree % len(scale)]

    pad, bass, lead = [], [], []
    position = rng.randrange(len(scale))
    for bar in range(bars):
        d = degrees[bar % len(degrees)]
        pad.append("[" + " ".join(_note(pitch(d + step, 0)) for step in (0, 2, 4)) + "]:4")
        bass += [f"{_note(pitch(d, -2))}:2", f"{_note(pitch(d, -2))}:1", f"{_note(pitch(d + 4, -2))}:1"]
        for length in rng.choice([[1, 1, 2], [2, 1, 1], [1, 0.5, 0.5, 2], [1.5, 0.5, 2], [2, 2]]):
            if rng.random() < 0.15:
                lead.append(f"-:{length:g}")
                continue
            position = max(0, min(len(scale) * 2, position + rng.choice([-2, -1, -1, 1, 1, 2])))
            lead.append(f"{_note(pitch(position, 1))}:{length:g}")
    energetic = mood in ("happy", "action", "victory")
    drums = {"kick": "x---x---x---x---" if energetic else "x-------x-------",
             "hat": "x-x-x-x-x-x-x-x-" if energetic else "--x---x---x---x-"}
    if energetic:
        drums["snare"] = "----x-------x---"
    retro = style in ("chiptune", "")
    tracks = [
        {"name": "lead", "volume": 0.5, "notes": " ".join(lead), "instrument": (
            {"wave": "square", "duty": 0.25, "attack": 0.005, "decay": 0.1, "sustain": 0.6, "release": 0.12,
             "vibrato_rate": 5.5, "vibrato_depth": 0.12} if retro else
            {"wave": "triangle", "attack": 0.01, "decay": 0.3, "sustain": 0.3, "release": 0.3})},
        {"name": "bass", "volume": 0.6, "notes": " ".join(bass), "instrument": {
            "wave": "triangle", "attack": 0.005, "decay": 0.2, "sustain": 0.7, "release": 0.08,
            "filter": "lowpass", "cutoff": 700}},
        {"name": "pad", "volume": 0.28, "notes": " ".join(pad), "instrument": {
            "wave": "saw", "attack": 0.3, "decay": 0.4, "sustain": 0.8, "release": 0.6, "filter": "lowpass",
            "cutoff": 1100}},
    ]
    if style not in ("ambient", "drone"):
        tracks.append({"name": "drums", "type": "drums", "volume": 0.75, "patterns": drums})
    if style in ("ambient", "drone"):
        tracks = [t for t in tracks if t["name"] != "lead"] if style == "drone" else tracks
    return {"type": "music", "name": f"{mood}_loop" if loop else f"{mood}_jingle",
            "description": f"{mood} {'loop' if loop else 'jingle'}, {bars} bars",
            "kind": "loop" if loop else "one-shot", "bpm": bpm or tempo, "gain": 0.75, "tracks": tracks,
            "effects": {"reverb": 0.25 if style in ("ambient", "drone", "lofi") else 0.12, "reverb_size": 0.6},
            "seed": rng.randrange(1, 10**6)}


_LINE = re.compile(r"^\s*([^:\n(]{1,40}?)\s*(?:\(([^)\n]{1,24})\))?\s*:\s*(.+)$")
_PITCHES = [0, -4, 3, -7, 5, -2]


def scene(text: str, voices: list[str], effect: str = "none", title: str = "", emotion: str = "",
          emotion_names: dict[str, str] | None = None) -> dict:
    """Turn "Speaker: line" text into a voice scene without any AI.

    Each speaker gets the next installed voice; once the voices run out, speakers
    are told apart by pitch. "Speaker (angry): line" sets that line's emotion;
    `emotion_names` maps the words a user may type (in their language) to emotion
    keys, and `emotion` is used for lines that do not say.
    """
    names = {k.lower(): v for k, v in (emotion_names or {}).items()}
    speakers: dict[str, dict] = {}
    lines = []
    for raw in text.splitlines():
        raw = raw.strip()
        if not raw:
            continue
        m = _LINE.match(raw)
        speaker, mood, spoken = (m.group(1), (m.group(2) or "").strip().lower(), m.group(3)) if m else ("", "", raw)
        feeling = names.get(mood) or (mood if mood in EMOTIONS else "") or emotion or "neutral"
        if speaker not in speakers:
            n = len(speakers)
            speakers[speaker] = {"voice": voices[n % len(voices)] if voices else "",
                                 "pitch": _PITCHES[(n // max(1, len(voices))) % len(_PITCHES)]}
        lines.append({"speaker": speaker, "text": spoken, "rate": 175, "effect": effect or "none",
                      "emotion": feeling, "intensity": 0.6, "pause_after": 0.35, **speakers[speaker]})
    return {"title": title or (lines[0]["text"][:30] if lines else "scene"), "lines": lines}
