"""The Sound Workshop MCP server: opens the engine and the library to MCP clients.

In the desktop app a headless Claude writes the recipe; here the model on the
other end of the connection writes it and renders it with these tools. The
library is shared, so a sound made here shows up in the app too.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np
import functools

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__, engine, freecode, reference, tts, voice
from .inbox import Inbox, prompt_for
from .library import Library

ROOT = Path(__file__).resolve().parent.parent
INSTRUCTIONS = """\
Sound Workshop makes game audio locally with a small synth engine: sound effects,
ambience loops, simple music, and speech through the Mac's built-in voices. No AI
audio model is involved, so results are instant and sound synthesized.

You are the sound designer: write a JSON recipe and these tools render it to WAV
files in a shared library that the user also sees in the Sound Workshop window.
Before your first make_* call, read recipe_reference("workflow") and the format
you need ("sfx", "music", "voice" or "code"). You cannot hear the result: check
the returned analysis, then use play_sound so the user can listen.
"""
server = MCPServer("sound-workshop", instructions=INSTRUCTIONS, version=__version__)


def tool(fn):
    """Register a tool and pass the message of expected errors on to the caller."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except (engine.RecipeError, voice.VoiceError, ValueError, RuntimeError, OSError) as e:
            raise ToolError(str(e)) from e
        except (TypeError, AttributeError, KeyError, IndexError) as e:
            # A recipe with the wrong shape (a string where an object belongs, say):
            # the caller wrote it, so tell the caller in words it can act on.
            raise ToolError(f"Invalid input ({type(e).__name__}: {e}). Check the shapes against "
                            "recipe_reference.") from e
    return server.tool()(wrapper)


_player: subprocess.Popen | None = None


def _lib() -> Library:
    return Library()


def _analysis(x: np.ndarray, loop: bool = False) -> dict:
    """A numeric summary of a sound, for a caller that cannot hear it."""
    spectrum = np.abs(np.fft.rfft(x)) ** 2
    freqs = np.fft.rfftfreq(len(x), 1.0 / engine.SR)
    total = float(spectrum.sum()) or 1.0
    magnitude = np.sqrt(spectrum)
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x ** 2)))
    third = max(1, len(x) // 3)
    parts = [float(np.sqrt(np.mean(x[i * third:(i + 1) * third] ** 2))) for i in range(3)]
    env = np.abs(x)
    reach = np.nonzero(env >= 0.9 * peak)[0]
    # How much spectrum holds 90% of the energy: a tone needs a few Hz, a struck object
    # a few dozen, noise thousands. Mapped to 1 (pure tone) .. 0 (noise) on a log scale.
    ranked = np.sort(spectrum)[::-1]
    lines = int(np.searchsorted(np.cumsum(ranked), 0.9 * total)) + 1
    occupied_hz = lines * engine.SR / len(x)
    tonality = 1.0 - float(np.clip(np.log10(max(occupied_hz, 20.0) / 20.0) / np.log10(4000.0 / 20.0), 0.0, 1.0))
    bands = [float(spectrum[(freqs >= lo) & (freqs < hi)].sum()) / total
             for lo, hi in ((0, 250), (250, 4000), (4000, engine.SR))]
    tail = float(np.sqrt(np.mean(x[-max(1, int(0.01 * engine.SR)):] ** 2)))
    warnings = []
    if peak >= 0.999:
        warnings.append("clipping: lower gain or distortion")
    if not loop and tail > 0.05 * (peak or 1.0):
        warnings.append("ends abruptly: lengthen duration/ring or add release")
    if loop and abs(parts[0] - parts[2]) > 0.5 * max(parts):
        warnings.append("loop is uneven: start and end levels differ, the seam will be heard")
    if rms < 0.01:
        warnings.append("nearly silent")
    return {
        "duration_s": round(len(x) / engine.SR, 3),
        "peak": round(peak, 3),
        "rms_db": round(20 * np.log10(max(rms, 1e-9)), 1),
        "attack_ms": round(float(reach[0]) / engine.SR * 1000, 1) if len(reach) else 0.0,
        "brightness_hz": int(float((freqs * magnitude).sum()) / (float(magnitude.sum()) or 1.0)),
        "loudest_hz": int(freqs[int(np.argmax(spectrum))]),
        "bands_low_mid_high": [round(b, 2) for b in bands],
        "tonality": round(tonality, 2),
        "level_start_mid_end": [round(p, 3) for p in parts],
        "warnings": warnings,
    }


def _summary(item: dict, audios: list[np.ndarray] | None = None) -> dict:
    out = {"id": item["id"], "name": item["name"], "type": item["type"],
           "kind": (item.get("recipe") or {}).get("kind", ""), "group": item.get("group", ""),
           "description": item.get("description", ""), "duration_s": item.get("duration", 0),
           "paths": item.get("files", [])}
    if audios:
        out["analysis"] = _analysis(audios[0], out["kind"] == "loop" or item["type"] == "music"
                                    and out["kind"] != "one-shot")
    return out


def _find(sound_id: str) -> dict:
    item = _lib().get(sound_id)
    if item is None:
        raise ValueError(f"No sound with id {sound_id!r}. Use list_sounds to find ids.")
    return item


def _render(kind_of: str, recipe: dict, takes: int) -> list[np.ndarray]:
    if kind_of == "voice":
        return [voice.render_story(recipe)[0]]
    if kind_of == "code":
        return [freecode.run_code(str(recipe.get("code", "")), str(recipe.get("kind", "one-shot")),
                                  engine._num(recipe, "gain", 0.85))]
    base = int(engine._num(recipe, "seed", 0))
    return [engine.render(recipe if i == 0 else engine.vary(recipe, base + i * 101))
            for i in range(max(1, min(8, takes)))]


@tool
def recipe_reference(kind: str = "workflow") -> str:
    """How to design sounds with this server. kind: "workflow" (the working method -
    read it first), "sfx" (effects and ambience recipes, including the physical
    models that make real-world objects convincing), "cookbook" (complete recipes
    for doors, footsteps, glass, metal, fire, rain and more, to adapt), "music",
    "voice", or "code" (free-form Python for sounds a recipe cannot express). Read
    "workflow" and the format you need before your first make_* call of a session."""
    if kind not in reference.TOPICS:
        raise ValueError('kind must be "workflow", "sfx", "cookbook", "music", "voice" or "code"')
    return reference.text(kind)


@tool
def make_sound(recipe: dict[str, Any], takes: int = 1, group: str = "", request: str = "") -> dict:
    """Render a sound-effect or music recipe to WAV and save it in the library.

    recipe: see recipe_reference("sfx") / ("music"). takes: number of slightly
    varied takes (use 3-4 for kind "set": footsteps, hits, coins). group: a tag such
    as the game's name. request: the user's own words, kept with the sound.
    Returns id, absolute WAV paths and a numeric analysis of the first take."""
    if not isinstance(recipe, dict):
        raise ValueError("recipe must be a JSON object")
    kind_of = "music" if engine.is_music(recipe) else "sfx"
    if kind_of == "music":
        takes = 1  # takes vary an effect's layers; a tune would come out identical each time
    elif recipe.get("kind") == "set" and takes < 2:
        takes = 3
    audios = _render(kind_of, recipe, takes)
    return _summary(_lib().add(kind_of, recipe, audios, request=request, group=group), audios)


@tool
def make_voice(title: str, lines: list[dict[str, Any]], group: str = "", request: str = "") -> dict:
    """Read dialogue or narration aloud and save one WAV.

    lines: [{speaker, voice, text, rate, pitch, emotion, intensity, effect,
    pause_after, provider, ref_audio}] - see recipe_reference("voice"). `voice`
    must be a name from list_voices whose locale matches the language of `text`.
    If an external speech provider is not running, the line is read by the system
    voice when that provider allows it, and `warnings` in the result says so."""
    _check_lines(lines)
    story = {"title": title, "lines": lines}
    voice.take_warnings()
    audios = _render("voice", story, 1)
    out = _summary(_lib().add("voice", story, audios, request=request, group=group), audios)
    return _with_speech_warnings(out)


def _check_lines(lines) -> None:
    if not isinstance(lines, list) or not all(isinstance(l, dict) for l in lines):
        raise ValueError("lines must be a list of objects like {speaker, voice, text}")
    installed = {v["name"] for v in voice.list_voices()}
    for line in lines:
        name, provider = line.get("voice"), str(line.get("provider") or "")
        if provider:
            tts.find(str(name or ""), provider)  # raises with the reason if that provider cannot read it
        elif name and name not in installed:  # an empty voice means the system default
            raise ValueError(f"Voice not installed: {name}. Call list_voices.")


def _with_speech_warnings(out: dict) -> dict:
    notes = voice.take_warnings()
    if notes:
        out.setdefault("analysis", {}).setdefault("warnings", []).extend(notes)
        out["warnings"] = notes
    return out


@tool
def import_voice_take(wav_path: str, name: str = "", group: str = "", gain: float = 0.9,
                      lines: list[dict[str, Any]] | None = None, sound_id: str = "", request: str = "") -> dict:
    """Bring a WAV file that was made outside Sound Workshop (another TTS tool, a
    recording, a sample) into the library, so the user can hear it in the window
    and export it as wav, ogg or mp3 like any other sound.

    wav_path: absolute path to an existing .wav file. name: what to call it.
    gain: final peak level 0..1. lines: optional [{speaker, text, ...}] describing
    what is said, kept as notes. sound_id: add this file as another take of an
    earlier import instead of making a new sound. Nothing is re-synthesized."""
    item = _lib().import_audio(wav_path, name, group=group, gain=gain, lines=lines, request=request, into=sound_id)
    return _summary(item, [engine.read_wav(item["files"][-1])])


@tool
def make_sound_from_code(name: str, description: str, code: str, kind: str = "one-shot",
                         group: str = "", request: str = "") -> dict:
    """Render a sound from Python when a recipe is not enough. `code` must define
    render(sr) -> mono numpy array; see recipe_reference("code"). The code runs in
    a sandbox: no network, no other programs, no files except its own scratch folder."""
    recipe = {"name": name, "description": description, "kind": kind, "code": code}
    audios = _render("code", recipe, 1)
    return _summary(_lib().add("code", recipe, audios, request=request, group=group), audios)


@tool
def update_sound(sound_id: str, recipe: dict[str, Any]) -> dict:
    """Replace a library sound's recipe and re-render it in place (same id, same
    number of takes). For voice pass {title, lines}; for code {name, description,
    kind, code}. Use this to iterate instead of piling up near-duplicates."""
    item = _find(sound_id)
    if item["type"] == "import":
        raise ValueError("An imported sound has no recipe to re-render. Import a new take with "
                         "import_voice_take(sound_id=...), or make a new sound.")
    if item["type"] == "voice":
        _check_lines(recipe.get("lines") if isinstance(recipe, dict) else None)
        voice.take_warnings()
    audios = _render(item["type"], recipe, len(item.get("files") or []) or 1)
    return _with_speech_warnings(_summary(_lib().update(item, recipe, audios), audios))


@tool
def list_sounds(query: str = "", group: str = "", limit: int = 50) -> list[dict]:
    """Search the library (newest first). query matches name, description and the
    original request; group filters by tag. Check here before making a sound."""
    q = query.lower().strip()
    out = []
    for item in _lib().items():
        text = " ".join(str(item.get(k, "")) for k in ("name", "description", "request")).lower()
        if (not q or all(w in text for w in q.split())) and (not group or item.get("group") == group):
            out.append(_summary(item))
    return out[:max(1, limit)]


@tool
def get_sound(sound_id: str) -> dict:
    """A library sound's full recipe, paths and original request."""
    item = _find(sound_id)
    return {**_summary(item), "recipe": item.get("recipe"), "request": item.get("request", ""),
            "trigger": item.get("trigger", "")}


@tool
def list_voices(language: str = "") -> list[dict]:
    """Speech voices as [{name, locale, quality, engine, provider}], best first.
    language: a locale prefix such as "tr" or "en"; empty returns every voice. Use
    `name` exactly as given. "neural" voices (external providers and voice models
    the user added) sound the most natural, then "enhanced"; "standard" ones are
    robotic. `provider` is who reads it: "system" is the Mac itself."""
    return [v for v in voice.list_voices() if v["locale"].lower().startswith(language.lower())]


@tool
def play_sound(sound_id: str, take: int = 1) -> str:
    """Play a library sound on the user's speakers so they can judge it. Returns
    immediately; a new call stops the previous playback."""
    global _player
    files = _find(sound_id).get("files") or []
    if not files:
        raise ValueError("This sound has no audio file.")
    path = files[max(0, min(take - 1, len(files) - 1))]
    if _player and _player.poll() is None:
        _player.terminate()
    _player = subprocess.Popen(["afplay", path], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return f"Playing {Path(path).name}"


@tool
def stop_playback() -> str:
    """Stop whatever play_sound started."""
    if _player and _player.poll() is None:
        _player.terminate()
        return "Stopped"
    return "Nothing was playing"


@tool
def export_sounds(sound_ids: list[str], destination: str, format: str = "wav") -> dict:
    """Copy sounds into a game project folder and write/merge manifest.json
    ({name: {files, kind, gain}}). format: wav (Unity, Unreal), ogg (Godot, web)
    or mp3. `destination` must be an absolute path to a folder inside the user's
    project (it is created if its parent exists). Files are named after each
    sound; a file already there is replaced only if an earlier export made it."""
    if format not in ("wav", "ogg", "mp3"):
        raise ValueError('format must be "wav", "ogg" or "mp3"')
    dest = Path(destination).expanduser()
    if not dest.is_absolute():
        raise ValueError("destination must be an absolute path")
    dest = dest.resolve()
    home = Path.home().resolve()
    # resolved forms: /etc and /var are links into /private on macOS
    system = [Path(p) for p in ("/System", "/Library", "/usr", "/bin", "/sbin", "/private/etc", "/private/var/db",
                                "/private/var/root", "/Applications", "/opt", "/dev", "/cores")] + [home / "Library"]
    hidden = [part for part in dest.parts if part.startswith(".")]
    if (dest in (Path("/"), home) or len(dest.parts) < 4 or not dest.parent.is_dir() or hidden
            or any(dest == s or s in dest.parents for s in system)):
        raise ValueError("destination must be a normal folder inside the user's game project (for example "
                         "<project>/assets/sfx) whose parent exists - not a hidden, system or Library folder. "
                         "Ask the user where their game keeps audio.")
    items = [_find(i) for i in sound_ids]
    manifest = _lib().export(items, dest, format)
    return {"destination": str(dest), "manifest": str(manifest),
            "files": sorted(p.name for p in dest.iterdir() if p.suffix[1:] == format)}


@tool
def delete_sound(sound_id: str) -> str:
    """Remove a sound from the library for good. Only when the user asks."""
    item = _find(sound_id)
    _lib().delete(sound_id)
    return f"Deleted {item['name']}"


def _request_view(req: dict) -> dict:
    return {"request_id": req["id"], "text": req["text"], "kind": req.get("kind", ""),
            "language": req.get("language", "English"), "change_sound_id": req.get("sound_id", ""),
            "options": req.get("options") or {}, "project_folder": req.get("folder", ""),
            "status": req["status"], "instructions": prompt_for(req)}


@tool
def wait_for_request(timeout_s: float = 50.0) -> dict:
    """Wait for the user to send a request from the Sound Workshop window, then
    return it. Use this when the user asks you to "listen" or to "handle my Sound
    Workshop requests": call it, do what the returned `instructions` say, call
    finish_request, and call it again. Returns {"status": "none"} when nothing
    arrived within timeout_s (at most 55) - call again to keep listening, and
    stop when the user tells you to."""
    req = Inbox().wait(max(0.0, min(55.0, timeout_s)))
    return _request_view(req) if req else {"status": "none"}


@tool
def list_requests() -> list[dict]:
    """Requests the user typed in the Sound Workshop window that nobody has
    handled yet. Use wait_for_request to take one."""
    return [_request_view(r) for r in Inbox().all() if r["status"] == "pending"]


@tool
def finish_request(request_id: str, sound_ids: list[str] | None = None, note: str = "",
                   failed: bool = False) -> str:
    """Tell the Sound Workshop window that a request is handled. sound_ids: the
    sounds you made or changed. note: one sentence for the user, in their
    language. failed=true with a reason in note if you could not do it."""
    Inbox().finish(request_id, sound_ids, note, failed)
    return "Recorded"


@tool
def open_app() -> str:
    """Open the Sound Workshop desktop window, where the user can browse the library,
    listen, and tweak sounds with sliders."""
    bundle = ROOT / "Sound Workshop.app"
    if sys.platform == "darwin" and bundle.is_dir():
        # the app bundle, so the window is "Sound Workshop" to macOS rather than "Python"
        subprocess.Popen(["open", str(bundle)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    else:
        subprocess.Popen([sys.executable, "-m", "sound_workshop"], cwd=ROOT, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
    return "Opened"


def main() -> None:
    server.run()


if __name__ == "__main__":
    main()
