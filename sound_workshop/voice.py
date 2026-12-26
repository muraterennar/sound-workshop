"""Speech: reads lines aloud and adds character effects.

A "scene" is a list of lines; each has a speaker, a voice, a rate, a pitch, an
effect and a pause after it.

Three kinds of voice can read a line, and a line only names the voice:
- the voices built into macOS (the `say` command) - always there;
- voice models the user adds to the voices folder, read by the optional Piper
  engine (a small local neural engine; not installed or required by default);
- any other speech program, described by a `<name>.voice.json` file there.
Nothing here downloads or installs anything by itself.
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shlex
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy import signal

from . import engine
from .engine import SR
from .i18n import tr

EFFECTS = ("none", "radio", "telephone", "robot", "monster", "cave", "small")
_VOICE_LINE = re.compile(r"^(.+?)\s+([a-z]{2}_[A-Z0-9]{2,4})\s+#")


# Voice models live here (not in git); SOUND_WORKSHOP_VOICES moves them elsewhere.
VOICES_DIR = Path(os.environ.get("SOUND_WORKSHOP_VOICES") or Path(__file__).resolve().parent.parent / "voices")
PIPER = "piper_tts"
PIPER_VOICES_URL = "https://huggingface.co/rhasspy/piper-voices/tree/main"


class VoiceError(RuntimeError):
    pass


def piper_installed() -> bool:
    return importlib.util.find_spec(PIPER) is not None


def model_voices(folder: Path | None = None) -> list[dict]:
    """Voices the user added to the voices folder.

    `<name>.onnx` with `<name>.onnx.json` beside it is a Piper voice.
    `<name>.voice.json` describes any other speech program:
    {"locale": "tr_TR", "command": "my-tts --text {text} --out {out}"}; the
    command must write a WAV file to {out}.
    """
    folder = Path(folder or VOICES_DIR)
    voices = []
    if not folder.is_dir():
        return voices
    for model in sorted(folder.glob("*.onnx")):
        config = model.with_name(model.name + ".json")
        try:
            info = json.loads(config.read_text(encoding="utf-8"))
            locale = str(info["language"]["code"])
        except (OSError, ValueError, KeyError, TypeError):
            continue  # not a complete Piper voice
        voices.append({"name": model.stem, "locale": locale, "quality": "neural", "engine": "piper",
                       "path": str(model)})
    for spec in sorted(folder.glob("*.voice.json")):
        try:
            info = json.loads(spec.read_text(encoding="utf-8"))
            command, locale = str(info["command"]), str(info.get("locale", "en_US"))
        except (OSError, ValueError, KeyError, TypeError):
            continue
        if command.strip():
            voices.append({"name": spec.name[:-len(".voice.json")], "locale": locale, "quality": "neural",
                           "engine": "command", "command": command})
    return voices


# "Eddy (German (Germany))" - a trailing language description, written in the system's
# language, on voices that exist for several languages.
_LANGUAGE_SUFFIX = re.compile(r"\s*\([^()]*\([^()]*\)\)\s*$")


def list_voices() -> list[dict]:
    """Voices installed on this Mac, best first:
    [{'name': 'Samantha', 'locale': 'en_US', 'quality': 'standard'}, ...].

    `name` is what a line's `voice` field holds. It is unique: a voice that exists
    for several languages is listed once per language as "Eddy (de_DE)". Higher-
    quality downloads keep their marker, e.g. "Yelda (Enhanced)", and sort first.
    """
    try:
        out = subprocess.run(["say", "-v", "?"], capture_output=True, text=True, timeout=20).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("The macOS 'say' command failed: {error}", error=e)) from e
    found: dict[tuple[str, str], dict] = {}
    for line in out.splitlines():
        m = _VOICE_LINE.match(line)
        if not m:
            continue
        full, locale = m.group(1).strip(), m.group(2)
        short = _LANGUAGE_SUFFIX.sub("", full).strip()
        if short and (short, locale) not in found:
            # anything still in brackets is a quality marker: Enhanced, Premium, in any language
            found[(short, locale)] = {"short": short, "locale": locale, "say": full,
                                      "quality": "enhanced" if "(" in short else "standard"}
    counts: dict[str, int] = {}
    for short, _ in found:
        counts[short] = counts.get(short, 0) + 1
    voices = []
    for (short, locale), v in found.items():
        name = short if counts[short] == 1 else f"{short} ({locale})"
        _SAY_NAMES[name] = v["say"]
        voices.append({"name": name, "locale": locale, "quality": v["quality"]})
    voices.sort(key=lambda v: (v["quality"] != "enhanced", v["name"] in NOVELTY))
    for v in voices:
        v["engine"] = "macos"
    added = [{k: v[k] for k in ("name", "locale", "quality", "engine")} for v in model_voices()]
    taken = {v["name"] for v in added}
    return added + [v for v in voices if v["name"] not in taken]  # models the user added come first


_SAY_NAMES: dict[str, str] = {}
# Joke and effect voices that ship with macOS; real ones are offered before them.
NOVELTY = {"Albert", "Bad News", "Bahh", "Bells", "Boing", "Bubbles", "Cellos", "Wobble", "Good News", "Jester",
           "Organ", "Superstar", "Trinoids", "Whisper", "Zarvox", "Fred", "Junior", "Kathy", "Ralph"}


def say_name(voice: str) -> str:
    """The exact name the `say` command wants for one of our voice names."""
    if voice and voice not in _SAY_NAMES:
        try:
            list_voices()
        except VoiceError:
            pass
    return _SAY_NAMES.get(voice, voice)


def _run_speech(cmd: list[str], out: Path, voice: str) -> np.ndarray:
    try:
        proc = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=180)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("Speech failed: {error}", error=e)) from e
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size < 100:
        problem = (proc.stderr.strip().splitlines() or [tr("unknown error")])[-1][:300]
        raise VoiceError(tr("Could not read with the voice '{voice}': {error}", voice=voice, error=problem))
    return engine.read_wav(out)


def _speak(text: str, voice: str, rate: float) -> np.ndarray:
    model = next((m for m in model_voices() if m["name"] == voice), None) if voice else None
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "line.wav"
        if model and model["engine"] == "piper":
            if not piper_installed():
                raise VoiceError(tr("The voice '{voice}' needs the Piper speech engine, which is not installed.",
                                    voice=voice))
            # Piper speaks at one pace per voice; length-scale stretches it (1.0 = the voice's own pace).
            scale = engine._clamp(175.0 / rate, 0.4, 2.5)
            return _run_speech([sys.executable, "-m", PIPER, "-m", model["path"], "-f", str(path),
                                "--length-scale", f"{scale:.3f}", "--", text], path, voice)
        if model:  # any other speech program; no shell, so the text cannot inject anything
            parts = [p.replace("{text}", text).replace("{out}", str(path)).replace("{rate}", str(int(rate)))
                     for p in shlex.split(model["command"])]
            return _run_speech(parts, path, voice)
        cmd = ["say", "-o", str(path), "--data-format=LEI16@44100", "-r", str(int(rate))]
        if voice:
            cmd += ["-v", say_name(voice)]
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


def _keep_formants(x: np.ndarray, pitch_factor: float, formant_factor: float) -> np.ndarray:
    """Put the voice's resonances back after a pitch change made by resampling.

    Resampling moves everything together, pitch and vocal-tract resonances alike,
    which is why a lowered voice sounds like slowed tape rather than a bigger
    person. Here the smooth outline of each short-time spectrum (found by keeping
    only the slow part of its cepstrum) is slid back so the resonances sit at
    `formant_factor` times their original place, while the pitch stays changed.
    """
    size, hop = 1024, 256
    if len(x) < size * 2:
        return x
    _, _, spec = signal.stft(x, SR, nperseg=size, noverlap=size - hop)
    log_mag = np.log(np.abs(spec) + 1e-9)
    cepstrum = np.fft.irfft(log_mag, axis=0)
    keep = 80  # below the spacing of the voice's harmonics, so only the outline survives
    cepstrum[keep:-keep + 1] = 0.0
    outline = np.fft.rfft(cepstrum, axis=0).real
    bins = np.arange(outline.shape[0])
    source = np.clip(bins * pitch_factor / formant_factor, 0, bins[-1])
    low = np.floor(source).astype(int)
    high = np.minimum(low + 1, bins[-1])
    frac = (source - low)[:, None]
    target = outline[low] * (1.0 - frac) + outline[high] * frac
    gain = np.exp(np.clip(target - outline, -2.5, 2.5))  # at most about 22 dB either way
    _, y = signal.istft(spec * gain, SR, nperseg=size, noverlap=size - hop)
    return y[:len(x)]


def render_line(line: dict) -> np.ndarray:
    """Read one line. `pitch` is in semitones and changes how high the voice is
    without changing its speed; `formant`, also in semitones, changes how big the
    speaker sounds and follows the pitch a little when it is not given."""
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
    # A man's voice is about ten semitones below a woman's but his resonances only about
    # three: by default the resonances follow the pitch by that proportion.
    formant = engine._clamp(engine._num(line, "formant", pitch * 0.3), -6.0, 6.0)
    formant_factor = 2.0 ** (formant / 12.0)
    if abs(factor - formant_factor) > 1e-3:
        x = _keep_formants(x, factor, formant_factor)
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


# ---------------------------------------------------- adding voice models
def install_piper() -> str:
    """Install the Piper engine into this Python environment. Only when the user asks."""
    try:
        proc = subprocess.run([sys.executable, "-m", "pip", "install", "piper-tts"], capture_output=True, text=True,
                              timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("Could not install the speech engine: {error}", error=e)) from e
    if proc.returncode != 0:
        raise VoiceError(tr("Could not install the speech engine: {error}",
                            error=(proc.stderr.strip().splitlines() or ["pip"])[-1][:300]))
    importlib.invalidate_caches()
    return tr("The Piper speech engine is installed.")


def downloadable_voices(language: str = "") -> list[str]:
    """Names of the voices Piper can download, e.g. "en_US-ryan-medium", for a language prefix."""
    if not piper_installed():
        return []
    try:
        proc = subprocess.run([sys.executable, "-m", f"{PIPER}.download_voices"], capture_output=True, text=True,
                              timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return []
    names = [n.strip() for n in proc.stdout.splitlines() if re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}-[\w.]+-[a-z_]+", n.strip())]
    return [n for n in names if n.lower().startswith(language.lower())]


def download_voice(name: str) -> str:
    """Download one Piper voice into the voices folder. Only when the user asks."""
    if not re.fullmatch(r"[a-z]{2,3}_[A-Z]{2}-[\w.]+-[a-z_]+", name):
        raise VoiceError(tr("That is not a voice name: {name}", name=name))
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    try:
        proc = subprocess.run([sys.executable, "-m", f"{PIPER}.download_voices", "--data-dir", str(VOICES_DIR), name],
                              capture_output=True, text=True, timeout=900)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("Could not download the voice: {error}", error=e)) from e
    if proc.returncode != 0 or not (VOICES_DIR / f"{name}.onnx").is_file():
        raise VoiceError(tr("Could not download the voice: {error}",
                            error=((proc.stderr or proc.stdout).strip().splitlines() or ["?"])[-1][:300]))
    return tr("Downloaded {name}.", name=name)


def voice_card_url(name: str) -> str:
    """Where a downloadable voice's licence and origin are stated."""
    m = re.fullmatch(r"(([a-z]{2,3})_[A-Z]{2})-([\w.]+)-([a-z_]+)", name)
    return f"{PIPER_VOICES_URL}/{m.group(2)}/{m.group(1)}/{m.group(3)}/{m.group(4)}" if m else PIPER_VOICES_URL
