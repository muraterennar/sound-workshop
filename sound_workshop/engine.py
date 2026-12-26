"""The synth engine: turns a JSON recipe (sound effect or music) into mono audio.

The recipe format is described in reference.py (ENGINE, MUSIC); the designing
model writes recipes from that text and this module plays them. Unknown fields
are ignored and missing ones take defaults; a broken recipe raises an error
rather than rendering silence.
"""
from __future__ import annotations

import copy
import re
import wave
from pathlib import Path

import numpy as np
from scipy import signal

from .i18n import tr

SR = 44100
MAX_SFX_SECONDS = 60.0
MAX_MUSIC_SECONDS = 180.0
# A recipe is a few bytes per layer but a layer is megabytes of audio, so the
# counts are bounded: nothing reasonable comes near these.
MAX_LAYERS = 48
MAX_TRACKS = 24
MAX_EVENTS = 6000
NOISES = ("noise", "pink", "brown")
# Physical-model sources: they make their own decay and texture, so they sound
# far less "synth" than a plain oscillator for struck, plucked and granular things.
MODELS = ("modal", "pluck", "grains")
WAVES = ("sine", "square", "saw", "triangle") + NOISES + MODELS

# material -> (partial frequency ratios, ring time of the fundamental in seconds,
#              how much faster higher partials die, how fast their level falls off)
MATERIALS = {
    "wood":    ([1.0, 2.76, 5.40, 8.93], 0.09, 1.6, 1.3),
    "metal":   ([1.0, 2.76, 5.40, 8.93, 13.34, 18.64], 1.4, 0.5, 0.7),
    "glass":   ([1.0, 2.32, 4.25, 6.63, 9.38], 0.7, 0.8, 0.8),
    "stone":   ([1.0, 1.52, 2.11, 3.03, 4.20], 0.045, 1.2, 1.0),
    "plastic": ([1.0, 2.0, 3.2, 4.9], 0.06, 1.8, 1.4),
    "bell":    ([0.5, 1.0, 1.19, 1.5, 2.0, 2.51, 3.0, 4.17], 2.2, 0.35, 0.6),
    "drum":    ([1.0, 1.59, 2.14, 2.30, 2.65, 2.92], 0.25, 1.5, 1.1),
}


class RecipeError(ValueError):
    """The recipe is too broken to render."""


def _num(d: dict, key: str, default: float) -> float:
    v = d.get(key, default)
    if v is None or isinstance(v, bool):
        return float(default)
    try:
        v = float(v)
    except (TypeError, ValueError):
        return float(default)
    return v if np.isfinite(v) else float(default)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


# ------------------------------------------------------------------ sources

def _noise(kind: str, n: int, rng: np.random.Generator) -> np.ndarray:
    w = rng.uniform(-1.0, 1.0, n)
    if kind == "pink":
        b = [0.049922035, -0.095993537, 0.050612699, -0.004408786]
        a = [1.0, -2.494956002, 2.017265875, -0.522189400]
        w = signal.lfilter(b, a, w)
    elif kind == "brown":
        w = signal.lfilter([0.02], [1.0, -0.98], w)
    else:
        return w
    peak = np.max(np.abs(w)) if n else 0.0
    return w / peak if peak > 0 else w


def _osc(name: str, freq: np.ndarray, rng: np.random.Generator,
         duty: float, fm_ratio: float, fm_index: float) -> np.ndarray:
    n = len(freq)
    if name in NOISES:
        return _noise(name, n, rng)
    phase = np.cumsum(freq) / SR  # in cycles
    if fm_index > 0 and fm_ratio > 0:
        phase = phase + fm_index * np.sin(2 * np.pi * phase * fm_ratio) / (2 * np.pi)
    frac = phase % 1.0
    if name == "square":
        return np.where(frac < duty, 1.0, -1.0)
    if name == "saw":
        return 2.0 * frac - 1.0
    if name == "triangle":
        return 2.0 * np.abs(2.0 * frac - 1.0) - 1.0
    return np.sin(2 * np.pi * phase)


def _modal(layer: dict, freq: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """A struck object: a bank of decaying partials at the material's frequency ratios."""
    material = str(layer.get("material", "wood")).lower()
    if material not in MATERIALS:
        raise RecipeError(tr("Unknown material: {name}. Valid: {valid}", name=repr(material),
                             valid=", ".join(MATERIALS)))
    ratios, ring, damping, rolloff = MATERIALS[material]
    ring = _clamp(_num(layer, "ring", ring), 0.01, 20.0)
    hardness = _clamp(_num(layer, "hardness", 0.5), 0.0, 1.0)
    t = np.arange(n) / SR
    out = np.zeros(n)
    for i, ratio in enumerate(ratios):
        f = freq * ratio * (1.0 + rng.uniform(-0.006, 0.006))  # no two objects are identical
        if f >= SR * 0.45:
            continue
        tau = ring / (1.0 + damping * (ratio - ratios[0])) / 6.9  # ring = time to fall 60 dB
        level = (i + 1.0) ** (-rolloff * (1.6 - 1.2 * hardness))    # a hard strike excites the top
        out += level * np.exp(-t / tau) * np.sin(2 * np.pi * f * t + rng.uniform(0, 2 * np.pi) * (i > 0))
    click = int(_clamp(0.004 - 0.003 * hardness, 0.0008, 0.004) * SR)  # the strike itself
    if 0 < click < n:
        burst = rng.uniform(-1.0, 1.0, click) * np.linspace(1.0, 0.0, click) ** 2
        out[:click] += burst * (0.15 + 0.5 * hardness)
    return out / (np.max(np.abs(out)) or 1.0)


def _pluck(layer: dict, freq: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """A plucked string (Karplus-Strong): a noise burst circulating in a damped delay line."""
    period = int(_clamp(round(SR / max(freq, 20.0)), 2, SR // 20))
    ring = _clamp(_num(layer, "ring", 1.2), 0.02, 20.0)
    hardness = _clamp(_num(layer, "hardness", 0.5), 0.0, 1.0)
    burst = rng.uniform(-1.0, 1.0, period)
    burst = apply_filter(np.tile(burst, 2), "lowpass", 600.0 + 9000.0 * hardness)[period:]
    burst -= burst.mean()
    x = np.zeros(n)
    x[:min(period, n)] = burst[:min(period, n)]
    gain = 0.001 ** (period / (ring * SR))  # per trip round the string, so it has died after `ring`
    a = np.zeros(period + 2)
    a[0], a[period], a[period + 1] = 1.0, -gain / 2, -gain / 2  # averaging two samples damps the highs
    out = signal.lfilter([1.0], a, x)
    return out / (np.max(np.abs(out)) or 1.0)


def _grains(layer: dict, freq: float, n: int, rng: np.random.Generator) -> np.ndarray:
    """A cloud of tiny noise grains: fire crackle, rain, gravel, fizz, debris."""
    density = _clamp(_num(layer, "density", 40.0), 0.5, 2000.0)      # grains per second
    grain = _clamp(_num(layer, "grain_ms", 12.0), 1.0, 200.0) / 1000.0
    spread = _clamp(_num(layer, "spread", 1.0), 0.0, 4.0)            # octaves around freq
    m = max(8, int(grain * SR))
    window = np.hanning(m) ** 2
    tt = np.arange(m) / SR
    out = np.zeros(n + m - 1)
    bands = 7
    for b in range(bands):  # each band is one convolution, so thousands of grains stay cheap
        f = _clamp(freq * 2.0 ** (spread * (b / (bands - 1) - 0.5)), 40.0, SR * 0.45)
        count = rng.poisson(density * n / SR / bands)
        if count == 0:
            continue
        hits = np.zeros(n)
        np.add.at(hits, rng.integers(0, n, count), rng.uniform(0.2, 1.0, count) ** 2 * rng.choice([-1, 1], count))
        kernel = window * np.sin(2 * np.pi * f * tt + rng.uniform(0, 2 * np.pi))
        out += signal.fftconvolve(hits, kernel)
    out = out[:n]
    return out / (np.max(np.abs(out)) or 1.0)


_MODEL = {"modal": _modal, "pluck": _pluck, "grains": _grains}


def _curve(start: float, end: float, n: int) -> np.ndarray:
    """n samples approaching `end` from `start` exponentially (a natural percussive decay)."""
    if n <= 0:
        return np.zeros(0)
    x = np.linspace(0.0, 1.0, n, endpoint=False)
    shape = (1.0 - np.exp(-5.0 * x)) / (1.0 - np.exp(-5.0))
    return start + (end - start) * shape


def _adsr(n: int, a: float, d: float, s: float, r: float) -> np.ndarray:
    total = n / SR
    a = _clamp(a, 0.0, total)
    d, r = max(0.0, d), max(0.0, r)
    if d + r > total - a:  # if they do not fit, shrink decay and release in proportion
        fit = (total - a) / (d + r)
        d, r = d * fit, r * fit
    s = _clamp(s, 0.0, 1.0)
    na, nd, nr = int(a * SR), int(d * SR), int(r * SR)
    ns = max(0, n - na - nd - nr)
    release_from = s if (nd > 0 or ns > 0) else 1.0
    parts = [
        np.linspace(0.0, 1.0, na, endpoint=False),
        _curve(1.0, s, nd),
        np.full(ns, s),
        _curve(release_from, 0.0, nr),
    ]
    env = np.concatenate(parts)
    if len(env) < n:
        env = np.pad(env, (0, n - len(env)))
    return env[:n]


# ------------------------------------------------------------------ filters

def _biquad(kind: str, fc: float, q: float):
    fc = _clamp(fc, 20.0, SR * 0.45)
    q = _clamp(q, 0.3, 20.0)
    w0 = 2 * np.pi * fc / SR
    alpha = np.sin(w0) / (2 * q)
    c = np.cos(w0)
    if kind == "highpass":
        b = [(1 + c) / 2, -(1 + c), (1 + c) / 2]
    elif kind == "bandpass":
        b = [alpha, 0.0, -alpha]
    else:
        b = [(1 - c) / 2, 1 - c, (1 - c) / 2]
    a = [1 + alpha, -2 * c, 1 - alpha]
    return np.array(b) / a[0], np.array(a) / a[0]


def apply_filter(x: np.ndarray, kind: str, c0: float, c1: float | None = None,
                 q: float = 0.7) -> np.ndarray:
    if kind not in ("lowpass", "highpass", "bandpass") or len(x) == 0:
        return x
    c0 = _clamp(c0, 20.0, SR * 0.45)
    c1 = c0 if c1 is None else _clamp(c1, 20.0, SR * 0.45)
    if abs(c1 - c0) < 1.0:
        b, a = _biquad(kind, c0, q)
        return signal.lfilter(b, a, x)
    out = np.empty_like(x)
    block = 256
    zi = np.zeros(2)
    n = len(x)
    for i in range(0, n, block):
        fc = c0 * (c1 / c0) ** (i / n)
        b, a = _biquad(kind, fc, q)
        out[i:i + block], zi = signal.lfilter(b, a, x[i:i + block], zi=zi)
    return out


# -------------------------------------------------------------------- layer

def render_layer(layer: dict, rng: np.random.Generator, *, freq: float | None = None,
                 duration: float | None = None, transpose: float = 0.0,
                 time_scale: float = 1.0) -> np.ndarray:
    """Render one layer (or, in music, one note)."""
    name = str(layer.get("wave", "sine")).lower()
    if name not in WAVES:
        raise RecipeError(tr("Unknown wave type: {name}. Valid: {valid}", name=repr(name),
                             valid=", ".join(WAVES)))
    ts = _clamp(time_scale, 0.1, 10.0)
    dur = duration if duration is not None else _num(layer, "duration", 0.3) * ts
    dur = _clamp(dur, 0.005, MAX_SFX_SECONDS)
    n = max(1, int(dur * SR))
    t = np.arange(n) / SR
    x = t / dur

    base = _num(layer, "freq", 440.0)
    end = _num(layer, "freq_end", base)
    if freq is not None:  # a music note: keep the recipe's glide ratio
        end = freq * (end / base) if base > 0 else freq
        base = freq
    pitch = 2.0 ** (transpose / 12.0)
    base = _clamp(base * pitch, 1.0, SR * 0.45)
    end = _clamp(end * pitch, 1.0, SR * 0.45)
    if str(layer.get("curve", "exp")).lower() == "lin":
        f = base + (end - base) * x
    else:
        f = base * (end / base) ** x

    arp = layer.get("arp")
    if isinstance(arp, (list, tuple)) and arp:
        rate = _clamp(_num(layer, "arp_rate", 12.0) / ts, 0.5, 200.0)
        steps = np.array([float(s) for s in arp if isinstance(s, (int, float))] or [0.0])
        f = f * 2.0 ** (steps[(t * rate).astype(int) % len(steps)] / 12.0)

    vib_depth = _num(layer, "vibrato_depth", 0.0)
    if vib_depth:
        f = f * 2.0 ** (vib_depth * np.sin(2 * np.pi * _num(layer, "vibrato_rate", 6.0) * t) / 12.0)

    if name in MODELS:
        # These shape themselves, so the envelope only has to stay out of the way.
        sig = _MODEL[name](layer, base, n, rng)
        attack, decay, sustain, release = 0.0005, 0.0, 1.0, min(0.03, dur / 4)
    else:
        sig = _osc(name, f, rng, _clamp(_num(layer, "duty", 0.5), 0.05, 0.95),
                   _num(layer, "fm_ratio", 0.0), _num(layer, "fm_index", 0.0))
        attack, decay, sustain, release = 0.005, 0.1, 0.6, 0.1

    sig = sig * _adsr(n, _num(layer, "attack", attack) * ts, _num(layer, "decay", decay) * ts,
                      _num(layer, "sustain", sustain), _num(layer, "release", release) * ts)

    trem = _clamp(_num(layer, "tremolo_depth", 0.0), 0.0, 1.0)
    if trem:
        lfo = 0.5 + 0.5 * np.sin(2 * np.pi * _num(layer, "tremolo_rate", 8.0) * t)
        sig = sig * (1.0 - trem * lfo)

    kind = str(layer.get("filter", "none")).lower()
    if kind != "none":
        c0 = _num(layer, "cutoff", 2000.0)
        sig = apply_filter(sig, kind, c0, _num(layer, "cutoff_end", c0),
                           _num(layer, "resonance", 0.7))

    return sig * _clamp(_num(layer, "volume", 0.8), 0.0, 2.0)


# ------------------------------------------------------------------ effects

def apply_effects(x: np.ndarray, fx: dict | None, rng: np.random.Generator) -> np.ndarray:
    if not fx or len(x) == 0:
        return x
    dist = _clamp(_num(fx, "distortion", 0.0), 0.0, 1.0)
    if dist > 0:
        peak = np.max(np.abs(x)) or 1.0
        drive = 1.0 + dist * 20.0
        x = np.tanh(x / peak * drive) / np.tanh(drive) * peak

    crush = _clamp(_num(fx, "bitcrush", 0.0), 0.0, 1.0)
    if crush > 0:
        peak = np.max(np.abs(x)) or 1.0
        hold = 1 + int(crush * 10)
        levels = 2.0 ** (16 - crush * 12) / 2.0
        x = np.repeat(x[::hold], hold)[:len(x)]
        x = np.round(x / peak * levels) / levels * peak

    hp = _num(fx, "highpass", 0.0)
    if hp > 20:
        x = apply_filter(x, "highpass", hp)
    lp = _num(fx, "lowpass", 0.0)
    if 20 < lp < SR * 0.45:
        x = apply_filter(x, "lowpass", lp)

    mix = _clamp(_num(fx, "delay_mix", 0.0), 0.0, 1.0)
    dt = _clamp(_num(fx, "delay_time", 0.0), 0.0, 2.0)
    if mix > 0 and dt > 0.005:
        fb = _clamp(_num(fx, "delay_feedback", 0.3), 0.0, 0.9)
        step = int(dt * SR)
        taps, g = [], mix
        while g > 0.01 and len(taps) < 24:
            taps.append(g)
            g *= fb
        out = np.zeros(len(x) + step * len(taps))
        out[:len(x)] = x
        for i, g in enumerate(taps, start=1):
            out[i * step:i * step + len(x)] += x * g
        x = out

    rev = _clamp(_num(fx, "reverb", 0.0), 0.0, 1.0)
    if rev > 0:
        decay = 0.3 + _clamp(_num(fx, "reverb_size", 0.4), 0.0, 1.0) * 3.0
        m = int(decay * SR)
        ir = rng.standard_normal(m) * np.exp(-6.9 * np.arange(m) / m)
        ir = apply_filter(ir, "lowpass", 5000.0)
        ir /= np.sqrt(np.sum(ir ** 2)) or 1.0
        wet = signal.fftconvolve(x, ir)
        dry = np.pad(x, (0, len(wet) - len(x)))
        x = dry * (1.0 - 0.4 * rev) + wet * rev
    return x


def _finalize(x: np.ndarray, gain: float, loop: bool) -> np.ndarray:
    if len(x) == 0:
        raise RecipeError(tr("The recipe produced no audio."))
    x = x - np.mean(x)
    peak = np.max(np.abs(x))
    if peak < 1e-6:
        raise RecipeError(tr("The recipe came out silent (every layer has zero level)."))
    x = x / peak * 0.95 * _clamp(gain, 0.05, 1.0)
    if not loop:
        fi, fo = min(len(x), int(0.001 * SR)), min(len(x), int(0.006 * SR))
        x[:fi] *= np.linspace(0, 1, fi)
        x[-fo:] *= np.linspace(1, 0, fo)
    return x


def _trim_tail(x: np.ndarray, floor: float = 1e-4) -> np.ndarray:
    peak = np.max(np.abs(x)) if len(x) else 0.0
    if peak == 0:
        return x
    loud = np.nonzero(np.abs(x) > peak * floor)[0]
    return x[:loud[-1] + 1] if len(loud) else x


# ------------------------------------------------------------- sound effect

def render_sfx(recipe: dict, seed: int | None = None) -> np.ndarray:
    layers = [l for l in recipe.get("layers") or [] if isinstance(l, dict)]
    if not layers:
        raise RecipeError(tr("The recipe has no layers."))
    rng = np.random.default_rng(int(seed if seed is not None else _num(recipe, "seed", 0)))
    ts = _clamp(_num(recipe, "time_scale", 1.0), 0.1, 10.0)
    transpose = _num(recipe, "transpose", 0.0)
    if len(layers) > MAX_LAYERS:
        raise RecipeError(tr("Too many layers: {n} (at most {max}). Use fewer, or split it into several sounds.",
                             n=len(layers), max=MAX_LAYERS))
    limit = int(MAX_SFX_SECONDS * SR)
    mix = np.zeros(0)
    for layer in layers:  # mixed in as it is rendered, so only one layer is ever held
        start = int(_clamp(_num(layer, "start", 0.0) * ts, 0.0, MAX_SFX_SECONDS) * SR)
        audio = render_layer(layer, rng, transpose=transpose, time_scale=ts)[:max(0, limit - start)]
        if start + len(audio) > len(mix):
            mix = np.pad(mix, (0, start + len(audio) - len(mix)))
        mix[start:start + len(audio)] += audio
    total = len(mix)
    mix = apply_effects(mix, recipe.get("effects"), rng)
    loop = str(recipe.get("kind", "one-shot")).lower() == "loop"
    if loop:
        mix = _crossfade_loop(mix[:total] if len(mix) > total * 2 else mix)
    else:
        mix = _trim_tail(mix)
    return _finalize(mix, _num(recipe, "gain", 0.85), loop)


def _crossfade_loop(x: np.ndarray) -> np.ndarray:
    """Make a seamless loop by melting the tail into the head (equal-power crossfade)."""
    k = int(min(len(x) * 0.25, 0.75 * SR))
    if k < 16:
        return x
    ramp = np.linspace(0.0, np.pi / 2, k)
    out = x[:len(x) - k].copy()
    out[:k] = out[:k] * np.sin(ramp) + x[len(x) - k:] * np.cos(ramp)
    return out


# -------------------------------------------------------------------- music

_SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_NOTE_RE = re.compile(r"^([A-Ga-g])([#b]?)(-?\d)$")
_TOKEN_RE = re.compile(r"(\[[^\]]*\]|[^\s:\[\]]+)(?::([0-9]*\.?[0-9]+))?")


def note_to_freq(name: str) -> float:
    m = _NOTE_RE.match(name.strip())
    if not m:
        raise RecipeError(tr("Could not read note {name} (examples: C4, F#3, Bb2)", name=repr(name)))
    semis = _SEMITONE[m.group(1).upper()] + {"#": 1, "b": -1, "": 0}[m.group(2)]
    midi = 12 * (int(m.group(3)) + 1) + semis
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def parse_notes(text: str) -> list[tuple[list[float], float]]:
    """'C4:1 -:0.5 [C4 E4 G4]:2' -> [(frequencies, beats), ...]; '-' is a rest."""
    out = []
    for tok, beats in _TOKEN_RE.findall(text or ""):
        length = float(beats) if beats else 1.0
        if length <= 0:
            continue
        if tok in ("-", "_", "r", "R"):
            out.append(([], length))
        elif tok.startswith("["):
            out.append(([note_to_freq(p) for p in tok[1:-1].split()], length))
        else:
            out.append(([note_to_freq(tok)], length))
    return out


DRUMS = {
    "kick": [{"wave": "sine", "freq": 150, "freq_end": 42, "duration": 0.28, "attack": 0.001,
              "decay": 0.25, "sustain": 0, "release": 0.02, "volume": 1.0},
             {"wave": "noise", "duration": 0.02, "attack": 0.001, "decay": 0.018, "sustain": 0,
              "release": 0.001, "volume": 0.25, "filter": "lowpass", "cutoff": 3000}],
    "snare": [{"wave": "noise", "duration": 0.18, "attack": 0.001, "decay": 0.16, "sustain": 0,
               "release": 0.01, "volume": 0.8, "filter": "bandpass", "cutoff": 2200, "resonance": 0.6},
              {"wave": "triangle", "freq": 200, "freq_end": 140, "duration": 0.1, "attack": 0.001,
               "decay": 0.09, "sustain": 0, "release": 0.005, "volume": 0.5}],
    "hat": [{"wave": "noise", "duration": 0.05, "attack": 0.001, "decay": 0.045, "sustain": 0,
             "release": 0.003, "volume": 0.5, "filter": "highpass", "cutoff": 7000}],
    "openhat": [{"wave": "noise", "duration": 0.3, "attack": 0.001, "decay": 0.28, "sustain": 0,
                 "release": 0.01, "volume": 0.45, "filter": "highpass", "cutoff": 6000}],
    "clap": [{"wave": "noise", "duration": 0.15, "attack": 0.001, "decay": 0.13, "sustain": 0,
              "release": 0.01, "volume": 0.7, "filter": "bandpass", "cutoff": 1300, "resonance": 1.2,
              "tremolo_rate": 70, "tremolo_depth": 0.8}],
    "tom": [{"wave": "sine", "freq": 180, "freq_end": 90, "duration": 0.3, "attack": 0.001,
             "decay": 0.27, "sustain": 0, "release": 0.02, "volume": 0.9}],
    "perc": [{"wave": "triangle", "freq": 900, "freq_end": 600, "duration": 0.07, "attack": 0.001,
              "decay": 0.06, "sustain": 0, "release": 0.005, "volume": 0.6}],
}
_VELOCITY = {"X": 1.0, "x": 0.75, "o": 0.4}


def _drum_hit(name: str, rng: np.random.Generator) -> np.ndarray:
    layers = DRUMS.get(name.lower())
    if layers is None:
        raise RecipeError(tr("Unknown drum: {name}. Valid: {valid}", name=repr(name),
                             valid=", ".join(DRUMS)))
    parts = [render_layer(l, rng) for l in layers]
    out = np.zeros(max(len(p) for p in parts))
    for p in parts:
        out[:len(p)] += p
    return out


def _add(buf: np.ndarray, pos: int, a: np.ndarray) -> None:
    a = a[:max(0, len(buf) - pos)]
    buf[pos:pos + len(a)] += a


def render_music(recipe: dict, seed: int | None = None) -> np.ndarray:
    tracks = [t for t in recipe.get("tracks") or [] if isinstance(t, dict)]
    if not tracks:
        raise RecipeError(tr("The music recipe has no tracks."))
    if len(tracks) > MAX_TRACKS:
        raise RecipeError(tr("Too many tracks: {n} (at most {max}).", n=len(tracks), max=MAX_TRACKS))
    rng = np.random.default_rng(int(seed if seed is not None else _num(recipe, "seed", 0)))
    bpm = _clamp(_num(recipe, "bpm", 120.0) / _clamp(_num(recipe, "time_scale", 1.0), 0.25, 4.0), 30, 320)
    beat = 60.0 / bpm
    transpose = _num(recipe, "transpose", 0.0)

    plans = []  # (track, events[(beat, what to play)], length in beats)
    for track in tracks:
        if str(track.get("type", "")).lower() == "drums" or "patterns" in track:
            spb = _clamp(_num(track, "steps_per_beat", 4), 1, 12)
            events, length = [], 0.0
            for drum, pattern in (track.get("patterns") or {}).items():
                pattern = re.sub(r"[\s|]", "", str(pattern))
                length = max(length, len(pattern) / spb)
                events += [(i / spb, ("drum", drum, _VELOCITY[ch]))
                           for i, ch in enumerate(pattern) if ch in _VELOCITY]
        else:
            events, length = [], 0.0
            for freqs, beats in parse_notes(str(track.get("notes", ""))):
                events += [(length, ("note", fq, beats)) for fq in freqs]
                length += beats
        if length > 0:
            plans.append((track, events, length))
    if not plans:
        raise RecipeError(tr("The tracks in the music recipe are empty."))
    if sum(len(events) for _, events, _ in plans) > MAX_EVENTS:
        raise RecipeError(tr("Too many notes: at most {max} notes and drum hits in one piece.", max=MAX_EVENTS))

    total_beats = max(0.0, _num(recipe, "beats", 0.0)) or max(p[2] for p in plans)
    total_beats = min(total_beats, MAX_MUSIC_SECONDS / beat)
    loop_len = int(total_beats * beat * SR)
    tail = int(4.0 * SR)
    mix = np.zeros(loop_len + tail)
    drum_cache: dict[str, np.ndarray] = {}

    for track, events, length in plans:
        buf = np.zeros(loop_len + tail)
        inst = track.get("instrument") if isinstance(track.get("instrument"), dict) else {}
        release = _num(inst, "release", 0.1)
        repeats = int(np.ceil(total_beats / length)) if track.get("repeat", True) else 1
        for rep in range(repeats):
            for at, ev in events:
                pos_beats = rep * length + at
                if pos_beats >= total_beats:
                    continue
                pos = int(pos_beats * beat * SR)
                if ev[0] == "drum":
                    if ev[1] not in drum_cache:
                        drum_cache[ev[1]] = _drum_hit(ev[1], rng)
                    _add(buf, pos, drum_cache[ev[1]] * ev[2])
                else:
                    _add(buf, pos, render_layer(inst, rng, freq=ev[1], transpose=transpose,
                                                duration=ev[2] * beat + release))
        fx = track.get("effects")
        if isinstance(fx, dict):
            buf = apply_effects(buf, fx, rng)[:loop_len + tail]
            buf = np.pad(buf, (0, loop_len + tail - len(buf)))
        mix += buf * _clamp(_num(track, "volume", 0.7), 0.0, 2.0)

    mix = apply_effects(mix, recipe.get("effects"), rng)
    loop = str(recipe.get("kind", "loop")).lower() == "loop"
    if loop:  # fold the tail that overruns the loop back onto its start: no audible seam
        out = mix[:loop_len].copy()
        rest = mix[loop_len:]
        while len(rest):
            chunk = rest[:loop_len]
            out[:len(chunk)] += chunk
            rest = rest[loop_len:]
        mix = out
    else:
        mix = _trim_tail(mix)
    return _finalize(mix, _num(recipe, "gain", 0.8), loop)


# ------------------------------------------------------------------ general

def is_music(recipe: dict) -> bool:
    return str(recipe.get("type", "")).lower() == "music" or "tracks" in recipe


def render(recipe: dict, seed: int | None = None) -> np.ndarray:
    if not isinstance(recipe, dict):
        raise RecipeError(tr("A recipe must be a JSON object."))
    return render_music(recipe, seed) if is_music(recipe) else render_sfx(recipe, seed)


def vary(recipe: dict, seed: int, amount: float = 0.08) -> dict:
    """Another take of the same sound: nudges pitch, length and level a little."""
    out = copy.deepcopy(recipe)
    out["seed"] = int(seed)
    rng = np.random.default_rng(int(seed))

    def jitter(d: dict, key: str, amt: float) -> None:
        if isinstance(d.get(key), (int, float)) and not isinstance(d.get(key), bool):
            d[key] = round(d[key] * (1.0 + rng.uniform(-amt, amt)), 4)

    for layer in out.get("layers") or []:
        if not isinstance(layer, dict):
            continue
        shift = 1.0 + rng.uniform(-amount, amount)
        for key in ("freq", "freq_end"):
            if isinstance(layer.get(key), (int, float)):
                layer[key] = round(layer[key] * shift, 3)
        jitter(layer, "duration", amount / 2)
        jitter(layer, "volume", amount)
        jitter(layer, "cutoff", amount)
        jitter(layer, "decay", amount)
    return out


def write_wav(path: str | Path, x: np.ndarray) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (np.clip(x, -1.0, 1.0) * 32767.0).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    return path


def read_wav(path: str | Path) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        ch, width, rate, n = w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()
        raw = w.readframes(n)
    if width != 2:
        raise RecipeError(tr("Only 16-bit WAV files can be read: {path}", path=path))
    x = np.frombuffer(raw, dtype="<i2").astype(np.float64) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    if rate != SR:
        x = signal.resample_poly(x, SR, rate)
    return x


def peaks(x: np.ndarray, width: int) -> np.ndarray:
    """(min, max) pairs per column, for drawing a waveform."""
    if len(x) == 0 or width <= 0:
        return np.zeros((0, 2))
    edges = np.linspace(0, len(x), width + 1).astype(int)
    out = np.zeros((width, 2))
    for i in range(width):
        seg = x[edges[i]:max(edges[i] + 1, edges[i + 1])]
        out[i] = (seg.min(), seg.max())
    return out
