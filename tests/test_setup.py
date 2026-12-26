import json
import os
import shutil
import tomllib
from pathlib import Path

import pytest

import sound_workshop
from sound_workshop import engine, freecode, mcp_setup, reference, voice

ROOT = Path(sound_workshop.__file__).parent.parent
# Assistant-written code only ever runs inside the macOS sandbox, so those tests need a Mac.
needs_sandbox = pytest.mark.skipif(not os.access(freecode.SANDBOX, os.X_OK), reason="needs the macOS sandbox")


def test_mcp_status_and_snippets(tmp_path):
    cfg = tmp_path / "claude.json"
    assert mcp_setup.status(cfg)[0] == "missing"
    cmd = mcp_setup.server_command()
    cfg.write_text(json.dumps({"mcpServers": {mcp_setup.NAME: {"command": cmd[0], "args": cmd[1:]}}}))
    assert mcp_setup.status(cfg)[0] == "connected"
    cfg.write_text(json.dumps({"mcpServers": {mcp_setup.NAME: {"command": "/old/python", "args": ["x.py"]}}}))
    assert mcp_setup.status(cfg)[0] == "stale"
    assert mcp_setup.add_command().startswith(f"claude mcp add --scope user {mcp_setup.NAME} -- ")
    snippet = json.loads(mcp_setup.json_config())["mcpServers"][mcp_setup.NAME]
    assert [snippet["command"], *snippet["args"]] == cmd and cmd[1].endswith("mcp_server.py")


def test_skill_install_and_status(tmp_path):
    target = tmp_path / "skills" / mcp_setup.NAME / "SKILL.md"
    assert mcp_setup.skill_status(target)[0] == "missing"
    mcp_setup.install_skill(target)
    assert mcp_setup.skill_status(target)[0] == "installed"
    target.write_text("old")
    assert mcp_setup.skill_status(target)[0] == "outdated"


def test_version_is_consistent():
    version = sound_workshop.__version__
    assert tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["version"] == version
    assert f"## {version}" in (ROOT / "CHANGELOG.md").read_text()


def test_reference_covers_every_topic_and_names_real_fields():
    for topic in ("workflow", "sfx", "cookbook", "music", "voice", "code"):
        assert len(reference.text(topic)) > 300
    for material in engine.MATERIALS:
        assert material in reference.ENGINE
    for wave in engine.WAVES:
        assert wave in reference.ENGINE
    for drum in engine.DRUMS:
        assert drum in reference.MUSIC
    for effect in voice.EFFECTS:
        assert effect in reference.VOICE


@needs_sandbox
def test_free_code_runs_and_cannot_write_outside_its_folder(tmp_path):
    good = "def render(sr):\n    t = np.arange(int(sr*0.2))/sr\n    return np.sin(2*np.pi*440*t)\n"
    assert 0.15 < len(freecode.run_code(good)) / engine.SR <= 0.2
    target = tmp_path / "leak.txt"
    bad = f"def render(sr):\n    open({str(target)!r}, 'w').write('x')\n    return np.ones(10)\n"
    if shutil.which("sandbox-exec"):
        with pytest.raises(engine.RecipeError):
            freecode.run_code(bad)
        assert not target.exists()
    with pytest.raises(engine.RecipeError):
        freecode.run_code("x = 1")


@pytest.mark.skipif(not shutil.which("say"), reason="needs the macOS say command")
def test_voice_reads_a_scene():
    voices = voice.list_voices()
    names = [v["name"] for v in voices]
    assert voices and len(names) == len(set(names))                 # a name picks exactly one voice
    assert all(v["quality"] in ("standard", "enhanced", "neural") for v in voices)
    assert all(v["engine"] in ("macos", "piper", "command") for v in voices)
    assert all(voice.say_name(n) for n in names)
    name = next((v["name"] for v in voices if v["locale"].startswith("en_")), voices[0]["name"])
    story = {"lines": [{"speaker": "A", "voice": name, "text": "Hello.", "pause_after": 0.5},
                       {"speaker": "B", "voice": name, "text": "Hi.", "pitch": -4, "effect": "radio"}]}
    mix, clips = voice.render_story(story)
    assert len(clips) == 2 and len(mix) == len(clips[0]) + len(clips[1]) + int(0.5 * engine.SR)
    with pytest.raises(voice.VoiceError):
        voice.render_story({"lines": []})


@needs_sandbox
def test_free_code_cannot_read_files_run_programs_or_see_the_environment(tmp_path, monkeypatch):
    secret = Path.home() / ".sound_workshop_sandbox_probe"
    secret.write_text("TOPSECRET")
    monkeypatch.setenv("SOUND_WORKSHOP_PROBE", "ENVSECRET")
    try:
        probes = {
            "read": f"open({str(secret)!r}).read()",
            "env": "__import__('os').environ['SOUND_WORKSHOP_PROBE']",
            "exec": "__import__('subprocess').run(['/bin/ls'], capture_output=True).stdout.decode()",
            "open": "__import__('subprocess').run(['/usr/bin/open', '-a', 'Calculator'])",
            "net": "__import__('socket').create_connection(('1.1.1.1', 80), 2)",
        }
        for name, expression in probes.items():
            code = f"def render(sr):\n    raise RuntimeError('LEAK:' + str({expression}))\n"
            with pytest.raises(engine.RecipeError) as error:
                freecode.run_code(code)
            assert "LEAK:" not in str(error.value), name
            assert "TOPSECRET" not in str(error.value) and "ENVSECRET" not in str(error.value), name
    finally:
        secret.unlink()


def test_free_code_refuses_to_run_without_the_sandbox(monkeypatch):
    monkeypatch.setattr(freecode, "SANDBOX", "/no/such/sandbox-exec")
    with pytest.raises(engine.RecipeError):
        freecode.run_code("def render(sr):\n    return np.ones(10)\n")


def _cookbook():
    import re
    return [json.loads(b) for b in re.findall(r'^\{"name".*?(?=\n\n|\Z)', reference.COOKBOOK, re.S | re.M)]


def test_every_cookbook_recipe_renders_cleanly_and_measures_like_what_it_claims():
    from sound_workshop import mcp_server
    recipes = _cookbook()
    assert len(recipes) >= 10
    seen = {}
    for recipe in recipes:
        analysis = mcp_server._analysis(engine.render(recipe), recipe["kind"] == "loop")
        assert analysis["warnings"] == [], recipe["name"]
        seen[recipe["name"]] = analysis
    low, mid, high = seen["step_gravel"]["bands_low_mid_high"]
    assert high > 0.3 and seen["step_gravel"]["tonality"] < 0.3      # gritty, not a thump or a beep
    assert seen["door_slam"]["bands_low_mid_high"][0] > 0.5            # heavy
    assert seen["glass_clink"]["bands_low_mid_high"][2] > 0.15         # glassy
    assert seen["rain_roof"]["tonality"] < 0.2 and seen["metal_clang"]["tonality"] > 0.4


def test_analysis_tells_a_tone_from_noise_and_flags_faults():
    from sound_workshop import mcp_server
    tone = engine.render({"layers": [{"wave": "sine", "freq": 880, "duration": 0.3, "sustain": 1}]})
    noise = engine.render({"layers": [{"wave": "noise", "duration": 0.3, "sustain": 1}]})
    assert mcp_server._analysis(tone)["tonality"] > 0.9 and mcp_server._analysis(noise)["tonality"] < 0.1
    cut = engine.read_wav  # noqa: F841 - keep the import honest
    import numpy as np
    abrupt = np.concatenate([np.zeros(100), np.ones(4410) * 0.5])
    assert any("abrupt" in w for w in mcp_server._analysis(abrupt)["warnings"])
    assert any("silent" in w for w in mcp_server._analysis(np.ones(4410) * 1e-4)["warnings"])
    hit = engine.render({"layers": [{"wave": "modal", "material": "wood", "freq": 300, "duration": 1}]})
    assert mcp_server._analysis(hit)["attack_ms"] < 10


@needs_sandbox
def test_free_code_output_is_capped_and_render_must_be_a_function():
    noisy = "import sys\ndef render(sr):\n    sys.stderr.write('x' * 5_000_000)\n    raise RuntimeError('the real reason')\n"
    with pytest.raises(engine.RecipeError) as error:
        freecode.run_code(noisy)
    assert "the real reason" in str(error.value) and len(str(error.value)) < 500
    with pytest.raises(engine.RecipeError) as error:
        freecode.run_code("render = 5  # def render\n")
    assert "render(sr)" in str(error.value)


def test_mcp_tools_turn_bad_shapes_into_readable_errors_and_limit_destinations(tmp_path, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError
    from sound_workshop import mcp_server
    monkeypatch.setattr(mcp_server, "_lib", lambda: __import__("sound_workshop.library").library.Library(tmp_path / "lib"))
    for bad in ({"tracks": {"not": "a list"}}, {"tracks": [{"instrument": {}, "notes": 5}]}, "a string", {"layers": [5]}):
        with pytest.raises(ToolError):
            mcp_server.make_sound(bad)
    with pytest.raises(ToolError):
        mcp_server.make_voice("t", ["not an object"])
    music = {"type": "music", "bpm": 120, "tracks": [{"notes": "C4:1"}]}
    assert len(mcp_server.make_sound(music, takes=4)["paths"]) == 1
    made = mcp_server.make_sound({"name": "blip", "layers": [{"wave": "sine", "duration": 0.1}]})
    home = Path.home()
    for dest in ("/", str(home), str(home / ".ssh"), str(home / "Library" / "LaunchAgents"), "/etc/sounds",
                 str(tmp_path / "missing_parent" / "sfx"), str(tmp_path / ".hidden")):
        with pytest.raises(ToolError):
            mcp_server.export_sounds([made["id"]], dest)
    out = mcp_server.export_sounds([made["id"]], str(tmp_path / "game_audio"))
    assert out["files"] == ["blip.wav"]


def test_app_icon_files_exist_in_every_format_and_match_the_logo(tmp_path):
    import os
    import struct
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from sound_workshop import theme
    app = QApplication.instance() or QApplication([])
    assets = theme.ASSETS
    assert (assets / "logo.svg").is_file() and (assets / "icon.icns").stat().st_size > 10_000
    for size in theme.ICON_SIZES:
        assert (assets / f"icon-{size}.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    reserved, kind, count = struct.unpack("<HHH", (assets / "icon.ico").read_bytes()[:6])
    assert (reserved, kind) == (0, 1) and count >= 5          # a real multi-size Windows icon
    icon = theme.app_icon()
    assert not icon.isNull() and {s.width() for s in icon.availableSizes()} >= {16, 32, 256}
    # the PNGs really are this logo: the corner is transparent, the middle is the dark tile
    image = icon.pixmap(256, 256).toImage()
    assert image.pixelColor(2, 2).alpha() == 0
    assert image.pixelColor(200, 60).name() == theme.SCREEN.lower()
    theme.apply(app)
    assert not app.windowIcon().isNull()
    theme.identify_process()  # must be harmless on every platform


@pytest.mark.skipif(__import__("sys").platform != "darwin", reason="builds a macOS app bundle")
def test_macos_app_bundle_is_complete_and_runs_as_the_virtual_environment(tmp_path):
    import plistlib
    import subprocess
    import sys
    sys.path.insert(0, str(ROOT / "scripts"))
    import build_macos_app
    if not (ROOT / ".venv" / "bin" / "python").exists():
        pytest.skip("needs the project's .venv")
    app = build_macos_app.build(tmp_path)
    info = plistlib.loads((app / "Contents" / "Info.plist").read_bytes())
    assert info["CFBundleName"] == "Sound Workshop" and info["CFBundleShortVersionString"] == sound_workshop.__version__
    assert (app / "Contents" / "Resources" / f"{info['CFBundleIconFile']}.icns").stat().st_size > 10_000
    launcher = app / "Contents" / "MacOS" / info["CFBundleExecutable"]
    assert launcher.stat().st_mode & 0o111 and "PYTHONEXECUTABLE" in launcher.read_text()
    assert subprocess.run(["codesign", "--verify", str(app)], capture_output=True).returncode == 0
    # the interpreter inside the bundle really behaves as the project's environment
    probe = subprocess.run([str(app / "Contents" / "MacOS" / "python"), "-c",
                            "import sys, sound_workshop; print(sys.executable)"], capture_output=True, text=True,
                           cwd=ROOT, env={"PYTHONEXECUTABLE": str(ROOT / ".venv" / "bin" / "python"), "PATH": "/usr/bin"})
    assert probe.returncode == 0 and probe.stdout.strip() == str(ROOT / ".venv" / "bin" / "python")


def test_lowering_the_pitch_keeps_the_voice_from_sounding_like_slowed_tape():
    import numpy as np
    from scipy import signal as sg
    sr = engine.SR
    rng = np.random.default_rng(0)
    # a stand-in voice: a 200 Hz buzz shaped by two resonances, like a vowel
    t = np.arange(sr * 2) / sr
    buzz = sg.sawtooth(2 * np.pi * 200 * t) + 0.02 * rng.standard_normal(len(t))
    vowel = sum(sg.lfilter(*sg.iirpeak(f, 8, fs=sr), buzz) for f in (700, 1800))

    def centre(x):
        spectrum = np.abs(np.fft.rfft(x)) ** 2
        freqs = np.fft.rfftfreq(len(x), 1 / sr)
        band = (freqs > 300) & (freqs < 4000)
        return float((freqs[band] * spectrum[band]).sum() / spectrum[band].sum())

    factor = 2 ** (-6 / 12)
    lowered = sg.resample(vowel, int(len(vowel) / factor))        # pitch and resonances both fall
    kept = voice._keep_formants(lowered, factor, 1.0)               # resonances put back
    assert centre(lowered) < 0.8 * centre(vowel)
    # a clear step back toward where the resonances were (a real voice recovers more than this buzz)
    assert abs(centre(kept) - centre(vowel)) < abs(centre(lowered) - centre(vowel)) * 0.75
    assert len(kept) == len(lowered) and np.all(np.isfinite(kept))
    assert np.array_equal(voice._keep_formants(lowered[:100], factor, 1.0), lowered[:100])  # too short: untouched


def test_added_voice_models_are_found_listed_first_and_can_be_any_program(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(voice, "VOICES_DIR", tmp_path)
    assert voice.model_voices() == []
    (tmp_path / "tr_TR-test-medium.onnx").write_bytes(b"not a real model")
    (tmp_path / "broken.onnx").write_bytes(b"x")                       # no config beside it: ignored
    (tmp_path / "tr_TR-test-medium.onnx.json").write_text(json.dumps({"language": {"code": "tr_TR"}}))
    writer = tmp_path / "beeper.py"   # a stand-in speech program: writes half a second of tone and the text it got
    writer.write_text(
        "import sys, wave, math, struct\n"
        "w = wave.open(sys.argv[2], 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)\n"
        "w.writeframes(b''.join(struct.pack('<h', int(9000 * math.sin(i * 0.1))) for i in range(11025)))\n"
        "w.close(); open(sys.argv[3], 'w').write(sys.argv[1])\n")
    seen = tmp_path / "seen.txt"
    (tmp_path / "beeper.voice.json").write_text(json.dumps(
        {"locale": "de_DE", "command": f"{sys.executable} {writer} {{text}} {{out}} {seen}"}))
    found = {v["name"]: v for v in voice.model_voices()}
    assert set(found) == {"tr_TR-test-medium", "beeper"} and found["tr_TR-test-medium"]["engine"] == "piper"
    if shutil.which("say"):
        listed = voice.list_voices()
        assert {v["name"] for v in listed[:2]} == {"tr_TR-test-medium", "beeper"} and listed[0]["quality"] == "neural"
    # the program gets the text as one argument, quotes and all, and its WAV is resampled to ours
    text = 'hallo "Welt"; und so weiter'
    audio = voice.render_line({"voice": "beeper", "text": text})
    assert abs(len(audio) / engine.SR - 0.5) < 0.02 and seen.read_text() == text


def test_voice_downloads_only_accept_real_voice_names():
    assert voice.voice_card_url("tr_TR-dfki-medium").endswith("/tr/tr_TR/dfki/medium")
    for bad in ("../../somewhere/else", "--data-dir", "tr_TR", "name with spaces"):
        with pytest.raises(voice.VoiceError):
            voice.download_voice(bad)


def _tone_voice(tmp_path, monkeypatch, command_extra=""):
    """A stand-in voice: a program that writes one second of a vowel-like buzz and records its arguments."""
    import sys
    monkeypatch.setattr(voice, "VOICES_DIR", tmp_path)
    program = tmp_path / "speaker.py"
    program.write_text(
        "import sys, wave, math, struct, json\n"
        "w = wave.open(sys.argv[1], 'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)\n"
        "def s(i):\n"
        "    t = i / 44100; loud = 0.25 + 0.75 * (0.5 + 0.5 * math.sin(2 * math.pi * 3 * t))\n"
        "    return loud * sum(math.sin(2 * math.pi * 150 * h * t) / h for h in range(1, 44))\n"
        "w.writeframes(b''.join(struct.pack('<h', int(6000 * s(i))) for i in range(44100)))\n"
        "w.close(); open(sys.argv[2], 'w').write(json.dumps(sys.argv[3:]))\n")
    seen = tmp_path / "args.json"
    (tmp_path / "actor.voice.json").write_text(json.dumps(
        {"locale": "en_US", "command": f"{sys.executable} {program} {{out}} {seen} {{rate}} {command_extra}"}))
    return seen


def test_emotions_change_pace_level_and_colour_and_neutral_changes_nothing(tmp_path, monkeypatch):
    import numpy as np
    from sound_workshop import mcp_server
    seen = _tone_voice(tmp_path, monkeypatch)
    say = lambda **kw: voice.render_line({"voice": "actor", "text": "hello", **kw})
    plain = say()
    assert np.allclose(plain, say(emotion="neutral", intensity=1.0)) and np.allclose(plain, say(emotion="nonsense"))
    assert np.allclose(plain, say(emotion="sad", intensity=0.0))

    def rate_for(**kw):
        say(**kw)
        return int(json.loads(seen.read_text())[0])
    # (the engine is asked for a pace that also makes up for the pitch change, so compare slow emotions)
    assert rate_for() > rate_for(emotion="calm", intensity=1.0) > rate_for(emotion="tired", intensity=1.0)
    assert rate_for(emotion="sad", intensity=1.0) < rate_for(emotion="sad", intensity=0.3)   # intensity scales it

    level = lambda x: float(np.sqrt(np.mean(x ** 2)))
    look = lambda x: mcp_server._analysis(x)
    whisper, sad, angry = say(emotion="whisper", intensity=1.0), say(emotion="sad", intensity=1.0), say(emotion="angry", intensity=1.0)
    assert level(whisper) < 0.7 * level(plain) and look(whisper)["tonality"] < look(plain)["tonality"] - 0.1
    assert look(sad)["brightness_hz"] < look(plain)["brightness_hz"] < look(angry)["brightness_hz"]
    assert level(angry) > level(plain)                                 # pushed, not just louder at the peak
    shaky = say(emotion="scared", intensity=1.0)
    assert np.all(np.isfinite(shaky)) and abs(shaky[0]) < 1e-6 and abs(shaky[-1]) < 1e-3   # faded ends: no clicks


def test_a_sad_line_lingers_and_an_excited_one_is_cut_short(tmp_path, monkeypatch):
    _tone_voice(tmp_path, monkeypatch)
    def length(emotion):
        lines = [{"speaker": "A", "voice": "actor", "text": "one", "emotion": emotion, "intensity": 1.0,
                  "pause_after": 1.0}, {"speaker": "A", "voice": "actor", "text": "two"}]
        return len(voice.render_story({"lines": lines})[0])
    assert length("sad") > length("neutral") > length("excited")


def test_an_engine_that_acts_gets_the_emotion_and_a_reference_clip_and_is_left_alone(tmp_path, monkeypatch):
    import numpy as np
    seen = _tone_voice(tmp_path, monkeypatch, "{emotion} {intensity} {reference}")
    assert voice.acts_itself("actor") and voice.reference_clip("actor", "angry") == ""
    plain = voice.render_line({"voice": "actor", "text": "hello"})
    (tmp_path / "actor").mkdir()
    (tmp_path / "actor" / "neutral.wav").write_bytes(b"clip")
    acted = voice.render_line({"voice": "actor", "text": "hello", "emotion": "angry", "intensity": 0.9})
    rate, emotion, intensity, reference = json.loads(seen.read_text())
    assert (emotion, intensity) == ("angry", "0.90") and reference.endswith("actor/neutral.wav")   # falls back to neutral
    assert int(rate) == 175 and np.allclose(acted, plain)        # we add nothing on top of its performance
    (tmp_path / "actor" / "angry.wav").write_bytes(b"clip")
    assert voice.reference_clip("actor", "angry").endswith("actor/angry.wav")


def test_window_closes_cleanly_while_a_job_is_still_running(tmp_path):
    """Qt aborts the program if a thread is destroyed while running; closing must see workers out."""
    import subprocess
    import sys
    pytest.importorskip("PySide6.QtMultimedia")
    script = tmp_path / "close.py"
    script.write_text(
        "import os, sys, tempfile\n"
        "os.environ['QT_QPA_PLATFORM'] = 'offscreen'\n"
        f"sys.path.insert(0, {str(ROOT)!r})\n"
        "from PySide6.QtCore import QTimer\n"
        "from PySide6.QtWidgets import QApplication\n"
        "from sound_workshop import app as A, library, procs, theme\n"
        "qa = QApplication([]); theme.apply(qa)\n"
        "win = A.MainWindow(library.Library(tempfile.mkdtemp())); win.show()\n"
        "job = A.Worker(lambda: procs.run([sys.executable, '-c', 'import time; time.sleep(120)'], 300), win)\n"
        "win._start(job)\n"
        "QTimer.singleShot(1500, win.close); QTimer.singleShot(1600, qa.quit)\n"
        "qa.exec(); print('closed cleanly')\n")
    done = subprocess.run([sys.executable, str(script)], capture_output=True, text=True, timeout=60)
    assert done.returncode == 0 and "closed cleanly" in done.stdout, done.stderr[-400:]


def test_a_speech_program_can_be_added_as_a_voice_used_and_removed(tmp_path, monkeypatch):
    import sys
    monkeypatch.setattr(voice, "VOICES_DIR", tmp_path / "voices")
    wrapper = ROOT / "docs" / "examples" / "tts_wrapper.py"
    for bad_name, bad_command in (("", "x {text} {out}"), ("ok", "x {text}"), ("ok", "x {out}"), ("ok", 'x "{text} {out}')):
        with pytest.raises(voice.VoiceError):
            voice.add_program_voice(bad_name, "en_US", bad_command)
    voice.add_program_voice("My Narrator!", "en_US", f"{sys.executable} {wrapper} --text {{text}} --out {{out}} "
                            "--emotion {emotion} --reference {reference}")
    added = voice.model_voices()
    assert [v["name"] for v in added] == ["My-Narrator"] and added[0]["engine"] == "command"
    audio = voice.render_line({"voice": "My-Narrator", "text": "hello there", "emotion": "sad"})
    assert len(audio) > engine.SR * 0.3                       # the example wrapper really produced a WAV
    voice.remove_voice("My-Narrator")
    assert voice.model_voices() == []
    with pytest.raises(voice.VoiceError):
        voice.remove_voice("My-Narrator")


def test_a_piper_voice_without_a_language_entry_is_still_listed(tmp_path):
    for name, config in (("tr_TR-cem-high", {"audio": {"sample_rate": 24000}, "espeak": {"voice": "tr"}}),
                         ("somebody", {"audio": {"sample_rate": 22050}, "espeak": {"voice": "de"}}),
                         ("official", {"audio": {}, "language": {"code": "en_GB"}}),
                         ("junk", ["not", "a", "voice"])):
        (tmp_path / f"{name}.onnx").write_bytes(b"x")
        (tmp_path / f"{name}.onnx.json").write_text(json.dumps(config))
    found = {v["name"]: v["locale"] for v in voice.model_voices(tmp_path)}
    assert found == {"tr_TR-cem-high": "tr_TR", "somebody": "de_DE", "official": "en_GB"}


def test_a_voice_dropped_into_the_folder_appears_without_restarting(tmp_path, monkeypatch):
    pytest.importorskip("PySide6.QtMultimedia")
    from PySide6.QtWidgets import QApplication
    from sound_workshop import app as app_module
    monkeypatch.setattr(voice, "VOICES_DIR", tmp_path)
    monkeypatch.setattr(app_module, "DEFAULT_ROOT", tmp_path / "lib", raising=False)
    monkeypatch.setenv("SOUND_WORKSHOP_LIBRARY", str(tmp_path / "lib"))
    qt = QApplication.instance() or QApplication([])
    window = app_module.MainWindow()
    try:
        window._check_voices()
        assert window.voc_voice.findData("xx_XX-dropped-medium") < 0
        (tmp_path / "xx_XX-dropped-medium.onnx").write_bytes(b"x")
        (tmp_path / "xx_XX-dropped-medium.onnx.json").write_text(json.dumps({"espeak": {"voice": "xx"}}))
        window._check_voices()
        assert any(v["name"] == "xx_XX-dropped-medium" for v in window.voices)
    finally:
        window.close()
