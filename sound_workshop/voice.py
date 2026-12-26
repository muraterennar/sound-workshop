"""Speech: reads lines with the macOS `say` command and adds character effects.

A "scene" is a list of lines; each has a speaker, a voice, a rate, a pitch, an
effect and a pause after it.
"""
from __future__ import annotations

import re
import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy import signal

from . import engine
from .engine import SR
from .i18n import tr

EFFECTS = ("none", "radio", "telephone", "robot", "monster", "cave", "small")
_VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2}_[A-Z0-9]{2,4})\s+#")


class VoiceError(RuntimeError):
    pass


def list_voices() -> list[dict]:
    """Voices installed on this Mac: [{'name': 'Samantha', 'locale': 'en_US'}, ...]."""
    try:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("The macOS 'say' command failed: {error}", error=e)) from e
    seen, voices = set(), []
    for line in out.splitlines():
        m = _VOICE_LINE.match(line)
        if not m:
            continue
        name = re.sub(r"\s*\(.*$", "", m.group(1)).strip()
        key = (name, m.group(2))
        if name and key not in seen:
            seen.add(key)
            voices.append({"name": name, "locale": m.group(2)})
    return voices


def _speak(text: str, voice: str, rate: float) -> np.ndarray:
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "line.wav"
        cmd = ["say", "-o", str(path), "--data-format=LEI16@44100", "-r", str(int(rate))]
        if voice:
            cmd += ["-v", voice]
        cmd += ["--", text]
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise VoiceError(tr("Speech failed: {error}", error=e)) from e
        if proc.returncode != 0 or not path.exists():
            raise VoiceError(tr("Could not read with the voice '{voice}': {error}", voice=voice,
                                error=proc.stderr.strip() or tr("unknown error")))
        return engine.read_wav(path)


def _effect(x: np.ndarray, name: str, rng: np.random.Generator) -> np.ndarray:
    if name in ("radio", "telephone"):
        lo, hi = (500.0, 2800.0) if name == "radio" else (350.0, 3300.0)
        x = engine.apply_filter(engine.apply_filter(x, "highpass", lo), "lowpass", hi)
        fx = {"distortion": 0.25 if name == "radio" else 0.08}
        x = engine.apply_effects(x, fx, rng)
        if name == "radio":
            x = x + rng.uniform(-1, 1, len(x)) * 0.012 * (np.max(np.abs(x)) or 1.0)
    elif name == "robot":
        t = np.arange(len(x)) / SR
        x = x * np.sign(np.sin(2 * np.pi * 55.0 * t)) * 0.6 + x * 0.4
        x = engine.apply_effects(x, {"delay_time": 0.012, "delay_feedback": 0.5, "delay_mix": 0.5}, rng)
    elif name == "monster":
        x = engine.apply_effects(x, {"distortion": 0.3, "reverb": 0.25, "reverb_size": 0.5,
                                     "lowpass": 3500}, rng)
    elif name == "cave":
        x = engine.apply_effects(x, {"reverb": 0.55, "reverb_size": 0.8}, rng)
    elif name == "small":
        x = engine.apply_filter(x, "highpass", 600.0)
    return x


def render_line(line: dict) -> np.ndarray:
    """Read one line. `pitch` is in semitones; the speaking rate is preserved."""
    text = str(line.get("text", "")).strip()
    if not text:
        raise VoiceError(tr("An empty line cannot be read."))
    rate = engine._clamp(engine._num(line, "rate", 175.0), 80.0, 400.0)
    pitch = engine._clamp(engine._num(line, "pitch", 0.0), -12.0, 12.0)
    factor = 2.0 ** (pitch / 12.0)
    # Resampling changes speed along with pitch; reading at the inverse rate
    # first means only the pitch ends up changed.
    x = _speak(text, str(line.get("voice", "") or ""), rate / factor)
    if abs(factor - 1.0) > 1e-3:
        x = signal.resample(x, max(1, int(len(x) / factor)))
    effect = str(line.get("effect", "none")).lower()
    x = _effect(x, effect if effect in EFFECTS else "none", np.random.default_rng(0))
    peak = np.max(np.abs(x)) if len(x) else 0.0
    if peak < 1e-6:
        raise VoiceError(tr("The line came out silent: {text}", text=repr(text[:40])))
    return x / peak * 0.9 * engine._clamp(engine._num(line, "volume", 1.0), 0.05, 1.0)


def render_story(story: dict) -> tuple[np.ndarray, list[np.ndarray]]:
    """Lay the whole scene end to end. Returns (joined audio, one clip per line)."""
    lines = [l for l in story.get("lines") or [] if isinstance(l, dict)]
    if not lines:
        raise VoiceError(tr("The scene has no lines."))
    clips, parts = [], []
    for line in lines:
        clip = render_line(line)
        clips.append(clip)
        pause = engine._clamp(engine._num(line, "pause_after", 0.3), 0.0, 10.0)
        parts += [clip, np.zeros(int(pause * SR))]
    return np.concatenate(parts[:-1] if len(parts) > 1 else parts), clips
