"""Speech providers: one interface for every way a line can be read.

A line names a voice (and optionally a provider). The registry here finds who
owns that voice and asks it for audio:

- `system`  - the macOS voices; always present and the default.
- `piper`   - voice models in the voices folder (optional engine).
- command   - any speech program: a `<name>.voice.json` in the voices folder, or
              a "command" entry in the provider settings.
- http      - a speech service you run yourself, reached by HTTP POST: an "http"
              entry in the provider settings.

Provider settings live in `tts_providers.json` next to the project (or the file
named by SOUND_WORKSHOP_TTS). A provider that is not running does not have to
break a scene: with `"fallback": true` the line is read by the system voice and
a note says so.
"""
from __future__ import annotations

import base64
import json
import os
import tempfile
import urllib.error
import urllib.request
from pathlib import Path

import numpy as np

from . import voice as _voice
from .i18n import tr
from .voice import VoiceError

CONFIG = Path(os.environ.get("SOUND_WORKSHOP_TTS") or Path(__file__).resolve().parent.parent / "tts_providers.json")
EXAMPLE = Path(__file__).resolve().parent.parent / "tts_providers.example.json"


class TTSProvider:
    """One source of speech. Subclasses fill in `voices` and `synthesize_line`."""
    name = ""
    fallback = False

    def list_voices(self) -> list[dict]:
        """[{'name', 'locale', 'quality', 'engine', 'provider'}] - `name` is unique across providers."""
        return []

    def performs_emotion(self, voice: str) -> bool:
        """True when the engine acts the emotion itself, so nothing is added on top."""
        return False

    def locale_of(self, voice: str) -> str:
        return next((v["locale"] for v in self.list_voices() if v["name"] == voice), "")

    def synthesize_line(self, text: str, voice: str, *, rate: float = 175.0, emotion: str = "neutral",
                        intensity: float = 0.0, lively: float = 0.0, reference: str = "") -> np.ndarray:
        raise NotImplementedError

    def synthesize_lines(self, lines: list[dict]) -> list[np.ndarray]:
        """Several lines at once. The default reads them one by one."""
        return [self.synthesize_line(str(l.get("text", "")), str(l.get("voice", "")),
                                     rate=float(l.get("rate", 175.0)), emotion=str(l.get("emotion", "neutral")),
                                     intensity=float(l.get("intensity", 0.0)), reference=str(l.get("ref_audio", "")))
                for l in lines]


class SystemProvider(TTSProvider):
    name = "system"

    def list_voices(self) -> list[dict]:
        try:
            return [{**v, "provider": self.name} for v in _voice.system_voices()]
        except VoiceError:  # no `say` here: other providers still have their voices
            return []

    def synthesize_line(self, text, voice, *, rate=175.0, **_):
        return _voice.say_line(text, voice, rate)


class PiperProvider(TTSProvider):
    name = "piper"

    def _models(self) -> list[dict]:
        return [m for m in _voice.model_voices() if m["engine"] == "piper"]

    def list_voices(self) -> list[dict]:
        return [{"name": m["name"], "locale": m["locale"], "quality": "neural", "engine": "piper",
                 "provider": self.name} for m in self._models()]

    def synthesize_line(self, text, voice, *, rate=175.0, lively=0.0, **_):
        model = next(m for m in self._models() if m["name"] == voice)
        return _voice.piper_line(model["path"], text, rate, lively, voice)


class _Configured(TTSProvider):
    """A provider described by settings: it lists the voices it was told about."""
    engine = ""

    def __init__(self, name: str, voices: list[dict], fallback: bool = False, acts: bool = False,
                 prefix: bool = True):
        self.name, self.fallback, self.acts = name, bool(fallback), bool(acts)
        # public name -> (the engine's own voice id, locale)
        self.voices = {(f"{name}:{v['name']}" if prefix else v["name"]): (v["name"], v.get("locale", "en_US"))
                       for v in voices if isinstance(v, dict) and v.get("name")}

    def list_voices(self) -> list[dict]:
        return [{"name": public, "locale": locale, "quality": "neural", "engine": self.engine,
                 "provider": self.name} for public, (_, locale) in self.voices.items()]

    def performs_emotion(self, voice: str) -> bool:
        return self.acts


class CommandProvider(_Configured):
    engine = "command"

    def __init__(self, name, command: str, voices, fallback=False, acts=None, prefix=True):
        super().__init__(name, voices, fallback, "{emotion}" in command if acts is None else acts, prefix)
        self.command = command

    def synthesize_line(self, text, voice, *, rate=175.0, emotion="neutral", intensity=0.0, reference="", **_):
        return _voice.command_line(self.command, text, rate, emotion, intensity, reference, voice,
                                   self.voices[voice][0])


class HttpProvider(_Configured):
    """A speech service reached by HTTP POST. See the README for the contract."""
    engine = "http"

    def __init__(self, name, url: str, voices, fallback=False, acts=False, timeout: float = 120.0,
                 headers: dict | None = None):
        super().__init__(name, voices, fallback, acts)
        if not url.lower().startswith(("http://", "https://")):
            raise VoiceError(tr("The address of {provider} must start with http:// or https://.", provider=name))
        self.url, self.timeout, self.headers = url, float(timeout), dict(headers or {})

    def synthesize_line(self, text, voice, *, rate=175.0, emotion="neutral", intensity=0.0, reference="", **_):
        engine_voice, locale = self.voices[voice]
        body = json.dumps({"text": text, "voice": engine_voice, "language": locale, "rate": int(rate),
                           "emotion": emotion, "intensity": round(float(intensity), 2),
                           "reference_audio": reference or None, "format": "wav"}).encode("utf-8")
        request = urllib.request.Request(self.url, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "Accept": "audio/wav",
                                                  **self.headers})
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                kind = response.headers.get_content_type()
                data = response.read(200 * 1024 * 1024)
        except urllib.error.HTTPError as e:
            detail = e.read(300).decode("utf-8", "replace").strip()
            raise VoiceError(tr("{provider} answered with an error ({code}): {detail}", provider=self.name,
                                code=e.code, detail=detail or e.reason)) from e
        except (urllib.error.URLError, OSError, ValueError) as e:
            raise VoiceError(tr("{provider} could not be reached at {url}: {error}", provider=self.name,
                                url=self.url, error=getattr(e, "reason", e))) from e
        if kind == "application/json":  # {"audio_base64": "..."} is accepted as well as a WAV body
            try:
                data = base64.b64decode(json.loads(data)["audio_base64"])
            except (ValueError, KeyError, TypeError) as e:
                raise VoiceError(tr("{provider} did not send audio.", provider=self.name)) from e
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "line.wav"
            path.write_bytes(data)
            from .library import load_audio
            try:
                return load_audio(path)
            except (RuntimeError, OSError, EOFError, ValueError) as e:
                raise VoiceError(tr("{provider} did not send audio.", provider=self.name)) from e


# ------------------------------------------------------------------ registry
def load_config(path: Path | None = None) -> tuple[list[dict], list[str]]:
    """(provider entries, problems found). A missing file is simply no entries."""
    path = Path(path or CONFIG)
    entries, problems = [], []
    url = os.environ.get("SOUND_WORKSHOP_TTS_URL")  # the shortest way to try one service
    if url:
        entries.append({"name": "external", "type": "http", "url": url, "fallback": True,
                        "voices": [{"name": "default", "locale": os.environ.get("SOUND_WORKSHOP_TTS_LOCALE", "en_US")}]})
    if path.is_file():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            found = data.get("providers") if isinstance(data, dict) else None
            if not isinstance(found, list):
                raise ValueError('expected {"providers": [...]}')
            entries += [e for e in found if isinstance(e, dict)]
        except (OSError, ValueError) as e:
            problems.append(tr("The provider settings in {file} could not be read: {error}", file=path.name, error=e))
    return entries, problems


def providers(config: Path | None = None) -> list[TTSProvider]:
    """Every provider, external ones first and the system voices last."""
    entries, problems = load_config(config)
    found: list[TTSProvider] = []
    for entry in entries:
        name, kind = str(entry.get("name", "")).strip(), str(entry.get("type", "")).lower()
        try:
            if not name or name in ("system", "piper") or ":" in name:
                raise VoiceError(tr("A provider needs a name of its own."))
            if kind == "http":
                found.append(HttpProvider(name, str(entry.get("url", "")), entry.get("voices") or [],
                                          entry.get("fallback", True), entry.get("performs_emotion", False),
                                          entry.get("timeout", 120), entry.get("headers")))
            elif kind == "command":
                found.append(CommandProvider(name, str(entry.get("command", "")), entry.get("voices") or [],
                                             entry.get("fallback", True), entry.get("performs_emotion")))
            else:
                raise VoiceError(tr('The provider {provider} needs "type": "http" or "command".', provider=name))
        except VoiceError as e:
            problems.append(str(e))
    for model in _voice.model_voices():
        if model["engine"] == "command":
            found.append(CommandProvider(model["name"], model["command"],
                                         [{"name": model["name"], "locale": model["locale"]}], prefix=False))
    found.append(PiperProvider())
    found.append(SystemProvider())
    _voice.WARNINGS.extend(problems)
    return found


def all_voices() -> list[dict]:
    seen, voices = set(), []
    for provider in providers():
        for v in provider.list_voices():
            if v["name"] not in seen:
                seen.add(v["name"])
                voices.append(v)
    return voices


def find(voice: str, provider: str = "") -> tuple[TTSProvider, str]:
    """Who reads this voice, and under which of its names."""
    everyone = providers()
    if provider:
        owner = next((p for p in everyone if p.name == provider), None)
        if owner is None:
            raise VoiceError(tr("There is no speech provider called {provider}.", provider=provider))
        names = [v["name"] for v in owner.list_voices()]
        for candidate in (voice, f"{provider}:{voice}"):
            if candidate in names:
                return owner, candidate
        if not voice and names:
            return owner, names[0]
        if isinstance(owner, SystemProvider):
            return owner, voice
        raise VoiceError(tr("{provider} has no voice called {voice}.", provider=provider, voice=voice or "?"))
    for owner in everyone:
        if voice and any(v["name"] == voice for v in owner.list_voices()):
            return owner, voice
    return everyone[-1], voice  # the system provider: an empty voice is the Mac's default


def speak(text: str, voice: str, *, rate: float = 175.0, emotion: str = "neutral", intensity: float = 0.0,
          lively: float = 0.0, provider: str = "", reference: str = "") -> np.ndarray:
    """Read one line with whoever owns the voice; fall back to the system voice if allowed."""
    owner, name = find(voice, provider)
    try:
        return owner.synthesize_line(text, name, rate=rate, emotion=emotion, intensity=intensity, lively=lively,
                                     reference=reference)
    except VoiceError as problem:
        if not owner.fallback or isinstance(owner, SystemProvider):
            raise
        locale = owner.locale_of(name)
        system = SystemProvider()
        stand_in = next((v["name"] for v in system.list_voices()
                         if v["locale"] == locale and v["name"] not in _voice.NOVELTY), "")
        _voice.WARNINGS.append(tr("{provider} was not available, so the system voice read instead. ({error})",
                                  provider=owner.name, error=problem))
        return system.synthesize_line(text, stand_in, rate=rate)
