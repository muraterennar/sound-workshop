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

from . import engine, procs
from .engine import SR
from .i18n import tr

EFFECTS = ("none", "radio", "telephone", "robot", "monster", "cave", "small")
# How a line is delivered. Each emotion is a small set of changes at full intensity:
#   rate, pause  - fractions of the speaking rate and of the pause after the line
#   pitch        - semitones;  volume - fraction of the level
#   bright       - dB of treble added (negative = duller)
#   breath       - 0..1 of the voice replaced by its own whisper
#   shake        - depth of a tremble;  drive - saturation, the edge of a raised voice
#   press        - compression: quiet syllables come up, so the line sounds pushed and close
#   lively       - how much more (or less) a neural voice varies its melody and timing
EMOTIONS = {
    "neutral": {},
    "calm":    {"rate": -0.10, "pitch": -0.5, "volume": -0.15, "pause": 0.3, "lively": -0.2},
    "happy":   {"rate": 0.08, "pitch": 1.5, "bright": 3.0, "pause": -0.2, "lively": 0.2},
    "excited": {"rate": 0.16, "pitch": 2.5, "bright": 4.0, "press": 0.4, "pause": -0.4, "lively": 0.35},
    "sad":     {"rate": -0.18, "pitch": -1.5, "volume": -0.3, "bright": -6.0, "pause": 0.6, "lively": -0.25},
    "angry":   {"rate": 0.10, "pitch": -1.0, "bright": 3.0, "drive": 0.06, "press": 0.7, "pause": -0.3,
                "lively": 0.3},
    "scared":  {"rate": 0.18, "pitch": 2.0, "volume": -0.15, "shake": 0.3, "pause": -0.2, "lively": 0.35},
    "tired":   {"rate": -0.22, "pitch": -1.0, "volume": -0.35, "bright": -4.0, "pause": 0.8, "lively": -0.3},
    "whisper": {"rate": -0.08, "volume": -0.5, "bright": 2.0, "breath": 0.85, "press": 0.5, "pause": 0.2},
}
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
            if not isinstance(info, dict) or not {"language", "audio", "espeak", "phoneme_id_map"} & set(info):
                raise ValueError("not a Piper voice")
        except (OSError, ValueError):
            continue  # not a complete Piper voice
        # Voices trained by others often leave the language out; the file name usually has it.
        code = (info.get("language") or {}).get("code") if isinstance(info.get("language"), dict) else None
        named = re.match(r"([a-z]{2})[_-]([A-Z]{2})\b", model.stem)
        spoken = str((info.get("espeak") or {}).get("voice", "")) if isinstance(info.get("espeak"), dict) else ""
        locale = str(code or (f"{named.group(1)}_{named.group(2)}" if named else "")
                     or {"tr": "tr_TR", "de": "de_DE", "en-us": "en_US", "en": "en_GB"}.get(spoken, spoken) or "en_US")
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
    """Every voice a line can name, best first:
    [{'name', 'locale', 'quality', 'engine', 'provider'}, ...].

    Voices from external providers and voice models come first, then the macOS
    voices. `name` is what a line's `voice` field holds and is unique.
    """
    from . import tts
    return tts.all_voices()


def system_voices() -> list[dict]:
    """The macOS voices, best first. A voice that exists for several languages is
    listed once per language as "Eddy (de_DE)"; higher-quality downloads keep
    their marker, e.g. "Yelda (Enhanced)", and sort first."""
    if _SYSTEM_VOICES:
        return [dict(v) for v in _SYSTEM_VOICES]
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
    _SYSTEM_VOICES[:] = voices
    return [dict(v) for v in voices]


_SYSTEM_VOICES: list[dict] = []


def forget_voices() -> None:
    """Ask macOS again next time: the user may have downloaded a voice."""
    _SYSTEM_VOICES.clear()


_SAY_NAMES: dict[str, str] = {}
# Joke and effect voices that ship with macOS; real ones are offered before them.
NOVELTY = {"Albert", "Bad News", "Bahh", "Bells", "Boing", "Bubbles", "Cellos", "Wobble", "Good News", "Jester",
           "Organ", "Superstar", "Trinoids", "Whisper", "Zarvox", "Fred", "Junior", "Kathy", "Ralph"}


def say_name(voice: str) -> str:
    """The exact name the `say` command wants for one of our voice names."""
    if voice and voice not in _SAY_NAMES:
        try:
            system_voices()
        except VoiceError:
            pass
    return _SAY_NAMES.get(voice, voice)


def _run_speech(cmd: list[str], out: Path, voice: str) -> np.ndarray:
    try:
        proc = procs.run(cmd, 180, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise VoiceError(tr("Speech failed: {error}", error=e)) from e
    if proc.returncode != 0 or not out.is_file() or out.stat().st_size < 100:
        problem = (proc.stderr.strip().splitlines() or [tr("unknown error")])[-1][:300]
        raise VoiceError(tr("Could not read with the voice '{voice}': {error}", voice=voice, error=problem))
    return engine.read_wav(out)


def _model(voice: str) -> dict | None:
    return next((m for m in model_voices() if m["name"] == voice), None) if voice else None


def acts_itself(voice: str, provider: str = "") -> bool:
    """Whether the engine behind this voice performs the emotion itself."""
    from . import tts
    try:
        owner, name = tts.find(voice, provider)
    except VoiceError:
        return False
    return owner.performs_emotion(name)


def reference_clip(voice: str, emotion: str, given: str = "") -> str:
    """A short recording for engines that copy a tone from one. `given` is a line's own
    `ref_audio` (an absolute path, or a file name in the voices folder); otherwise
    voices/<voice>/<emotion>.wav, falling back to neutral.wav. Empty when there is none."""
    if given:
        clip = Path(given).expanduser()
        clip = clip if clip.is_absolute() else VOICES_DIR / clip
        if clip.is_file() and clip.suffix.lower() == ".wav":
            return str(clip)
    for name in (emotion, "neutral"):
        clip = VOICES_DIR / voice.replace(":", "-") / f"{name}.wav"
        if voice and clip.is_file():
            return str(clip)
    return ""


# The three ways a line gets read on this machine. tts.py wraps them as providers.
def say_line(text: str, voice: str, rate: float) -> np.ndarray:
    """Read with a macOS voice."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "line.wav"
        cmd = ["say", "-o", str(path), "--data-format=LEI16@44100", "-r", str(int(rate))]
        if voice:
            cmd += ["-v", say_name(voice)]
        cmd += ["--", text]
        try:
            proc = procs.run(cmd, 120, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise VoiceError(tr("Speech failed: {error}", error=e)) from e
        if proc.returncode != 0 or not path.exists():
            raise VoiceError(tr("Could not read with the voice '{voice}': {error}", voice=voice,
                                error=proc.stderr.strip() or tr("unknown error")))
        return engine.read_wav(path)


def piper_line(model_path: str, text: str, rate: float, lively: float, voice: str) -> np.ndarray:
    """Read with a Piper voice model."""
    if not piper_installed():
        raise VoiceError(tr("The voice '{voice}' needs the Piper speech engine, which is not installed.",
                            voice=voice))
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "line.wav"
        # Piper speaks at one pace per voice; length-scale stretches it (1.0 = the voice's own pace).
        scale = engine._clamp(175.0 / rate, 0.4, 2.5)
        # The two noise scales are how freely the voice varies its melody and its timing.
        melody = engine._clamp(0.667 + 0.6 * lively, 0.3, 1.1)
        timing = engine._clamp(0.8 + 0.5 * lively, 0.4, 1.2)
        return _run_speech([sys.executable, "-m", PIPER, "-m", model_path, "-f", str(path),
                            "--length-scale", f"{scale:.3f}", "--noise-scale", f"{melody:.3f}",
                            "--noise-w-scale", f"{timing:.3f}", "--", text], path, voice)


def command_line(command: str, text: str, rate: float, emotion: str, intensity: float, reference: str,
                 voice: str, engine_voice: str = "") -> np.ndarray:
    """Read with any speech program. No shell is involved, so the text cannot inject anything."""
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "line.wav"
        values = {"{text}": text, "{out}": str(path), "{rate}": str(int(rate)), "{emotion}": emotion,
                  "{intensity}": f"{intensity:.2f}", "{reference}": reference, "{voice}": engine_voice or voice}
        parts = []
        for part in shlex.split(command):
            for key, value in values.items():
                part = part.replace(key, value)
            parts.append(part)
        return _run_speech(parts, path, voice)


# Notes for the user about a line that was read differently from how it was asked,
# for example by the system voice because an external service was not running.
WARNINGS: list[str] = []


def take_warnings() -> list[str]:
    notes = list(dict.fromkeys(WARNINGS))
    WARNINGS.clear()
    return notes


def _speak(text: str, voice: str, rate: float, emotion: str = "neutral", intensity: float = 0.0,
           lively: float = 0.0, provider: str = "", reference: str = "") -> np.ndarray:
    from . import tts
    return tts.speak(text, voice, rate=rate, emotion=emotion, intensity=intensity, lively=lively,
                     provider=provider, reference=reference)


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


def _whisper(x: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    """The same words with breath instead of voice: keep each moment's spectral outline
    (the mouth shape) and replace what excites it with noise."""
    size, hop = 1024, 256
    if len(x) < size * 2:
        return x
    _, _, spec = signal.stft(x, SR, nperseg=size, noverlap=size - hop)
    cepstrum = np.fft.irfft(np.log(np.abs(spec) + 1e-9), axis=0)
    cepstrum[60:-59] = 0.0
    outline = np.exp(np.fft.rfft(cepstrum, axis=0).real)
    noise = np.exp(2j * np.pi * rng.random(spec.shape))
    _, y = signal.istft(outline * noise, SR, nperseg=size, noverlap=size - hop)
    y = y[:len(x)]
    level = np.sqrt(np.mean(x ** 2)) / (np.sqrt(np.mean(y ** 2)) or 1.0)
    return y * level


def _compress(x: np.ndarray, amount: float) -> np.ndarray:
    """Even out a line's loudness: the quieter a moment is, the more it is lifted."""
    level = np.sqrt(np.maximum(engine.apply_filter(x ** 2, "lowpass", 12.0), 1e-12))  # loudness over ~80 ms
    loud = np.percentile(level, 95) or 1.0
    gain = np.clip((level / loud) ** (-0.6 * amount), 1.0, 6.0)   # never lift a pause into hiss by more than 15 dB
    gain[level < loud * 0.03] = 1.0                                # silence stays silent
    return x * engine.apply_filter(gain, "lowpass", 25.0)          # no zipper noise from the gain itself


def _delivery(x: np.ndarray, feel: dict, k: float, rng: np.random.Generator) -> np.ndarray:
    """Colour a spoken line with an emotion: breath, treble, tremble, edge and push."""
    breath = engine._clamp(feel.get("breath", 0.0) * k, 0.0, 1.0)
    if breath > 0:
        x = x * (1.0 - breath) + _whisper(x, rng) * breath
    bright = feel.get("bright", 0.0) * k
    if bright > 0:
        x = x + engine.apply_filter(x, "highpass", 2500.0) * (10 ** (bright / 20.0) - 1.0)
    elif bright < 0:
        dull = engine._clamp(-bright / 8.0, 0.0, 1.0)
        x = x * (1.0 - dull) + engine.apply_filter(x, "lowpass", 3000.0) * dull
    shake = feel.get("shake", 0.0) * k
    if shake > 0:
        t = np.arange(len(x)) / SR
        x = x * (1.0 - shake * (0.5 + 0.5 * np.sin(2 * np.pi * 6.5 * t + 0.6 * np.sin(2 * np.pi * 1.3 * t))))
    drive = feel.get("drive", 0.0) * k
    if drive > 0:
        x = engine.apply_effects(x, {"distortion": drive}, rng)
    press = feel.get("press", 0.0) * k
    if press > 0:
        x = _compress(x, press)
    return x


def emotion_of(line: dict) -> tuple[str, dict, float]:
    """(name, its changes, how strongly) for a line; anything unknown is neutral."""
    name = str(line.get("emotion", "neutral") or "neutral").lower()
    if name not in EMOTIONS or name == "neutral":
        return "neutral", {}, 0.0
    return name, EMOTIONS[name], engine._clamp(engine._num(line, "intensity", 0.6), 0.0, 1.0)


def render_line(line: dict) -> np.ndarray:
    """Read one line. `pitch` is in semitones and changes how high the voice is
    without changing its speed; `formant`, also in semitones, changes how big the
    speaker sounds and follows the pitch a little when it is not given."""
    text = str(line.get("text", "")).strip()
    if not text:
        raise VoiceError(tr("An empty line cannot be read."))
    voice = str(line.get("voice", "") or "")
    provider = str(line.get("provider", "") or "")
    emotion, feel, k = emotion_of(line)
    if acts_itself(voice, provider):  # the engine performs the emotion; do not act on top of it
        feel = {}
    rate = engine._clamp(engine._num(line, "rate", 175.0) * (1.0 + feel.get("rate", 0.0) * k), 80.0, 400.0)
    pitch = engine._clamp(engine._num(line, "pitch", 0.0) + feel.get("pitch", 0.0) * k, -12.0, 12.0)
    factor = 2.0 ** (pitch / 12.0)
    # Resampling changes speed along with pitch; reading at the inverse rate
    # first means only the pitch ends up changed.
    x = _speak(text, voice, rate / factor, emotion, k, feel.get("lively", 0.0) * k, provider,
               reference_clip(voice, emotion, str(line.get("ref_audio", "") or "")))
    if abs(factor - 1.0) > 1e-3:
        x = signal.resample(x, max(1, int(len(x) / factor)))
    # A man's voice is about ten semitones below a woman's but his resonances only about
    # three: by default the resonances follow the pitch by that proportion.
    formant = engine._clamp(engine._num(line, "formant", pitch * 0.3), -6.0, 6.0)
    formant_factor = 2.0 ** (formant / 12.0)
    if abs(factor - formant_factor) > 1e-3:
        x = _keep_formants(x, factor, formant_factor)
    rng = np.random.default_rng(0)
    if feel:
        x = _delivery(x, feel, k, rng)
    effect = str(line.get("effect", "none")).lower()
    x = _effect(x, effect if effect in EFFECTS else "none", rng)
    peak = np.max(np.abs(x)) if len(x) else 0.0
    if peak < 1e-6:
        raise VoiceError(tr("The line came out silent: {text}", text=repr(text[:40])))
    volume = engine._clamp(engine._num(line, "volume", 1.0) * (1.0 + feel.get("volume", 0.0) * k), 0.05, 1.0)
    x = x / peak * 0.9 * volume
    edge = min(len(x) // 2, int(0.004 * SR))  # no click where lines are joined
    x[:edge] *= np.linspace(0.0, 1.0, edge)
    x[len(x) - edge:] *= np.linspace(1.0, 0.0, edge)
    return x


def render_story(story: dict) -> tuple[np.ndarray, list[np.ndarray]]:
    """Lay the whole scene end to end. Returns (joined audio, one clip per line)."""
    lines = [l for l in story.get("lines") or [] if isinstance(l, dict)]
    if not lines:
        raise VoiceError(tr("The scene has no lines."))
    clips, parts = [], []
    for line in lines:
        clip = render_line(line)
        clips.append(clip)
        _, feel, k = emotion_of(line)  # a sad line lingers, an excited one is cut short
        pause = engine._clamp(engine._num(line, "pause_after", 0.3) * (1.0 + feel.get("pause", 0.0) * k), 0.0, 10.0)
        parts += [clip, np.zeros(int(pause * SR))]
    return np.concatenate(parts[:-1] if len(parts) > 1 else parts), clips


# ---------------------------------------------------- adding voice models
def install_piper() -> str:
    """Install the Piper engine into this Python environment. Only when the user asks."""
    try:
        proc = procs.run([sys.executable, "-m", "pip", "install", "piper-tts"], 900, stdout=subprocess.PIPE,
                         stderr=subprocess.PIPE, text=True)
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
        proc = procs.run([sys.executable, "-m", f"{PIPER}.download_voices", "--data-dir", str(VOICES_DIR), name],
                         900, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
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


def add_program_voice(name: str, locale: str, command: str) -> str:
    """Register any speech program as a voice by writing <name>.voice.json into the voices folder."""
    name = re.sub(r"[^0-9A-Za-z_-]+", "-", name.strip()).strip("-")
    if not name:
        raise VoiceError(tr("Give the voice a name."))
    if "{out}" not in command or "{text}" not in command:
        raise VoiceError(tr("The command must contain {text} and {out}: where the words go and where the WAV "
                            "file is written.", text="{text}", out="{out}"))
    try:
        shlex.split(command)
    except ValueError as e:
        raise VoiceError(tr("The command could not be read: {error}", error=e)) from e
    VOICES_DIR.mkdir(parents=True, exist_ok=True)
    (VOICES_DIR / f"{name}.voice.json").write_text(
        json.dumps({"locale": locale, "command": command}, ensure_ascii=False, indent=1), encoding="utf-8")
    return tr("Added the voice {name}.", name=name)


def remove_voice(name: str) -> str:
    """Remove a voice the user added: its model files or its .voice.json. Only when the user asks."""
    model = _model(name)
    if model is None:
        raise VoiceError(tr("That is not a voice name: {name}", name=name))
    targets = [VOICES_DIR / f"{name}.voice.json"] if model["engine"] == "command" else \
        [Path(model["path"]), Path(model["path"] + ".json")]
    for path in targets:
        if path.parent == VOICES_DIR:
            path.unlink(missing_ok=True)
    return tr("Removed the voice {name}.", name=name)
