import json
import shutil
import tomllib
from pathlib import Path

import pytest

import sound_workshop
from sound_workshop import engine, freecode, mcp_setup, reference, voice

ROOT = Path(sound_workshop.__file__).parent.parent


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
    for topic in ("workflow", "sfx", "music", "voice", "code"):
        assert len(reference.text(topic)) > 300
    for wave in engine.WAVES:
        assert wave in reference.ENGINE
    for drum in engine.DRUMS:
        assert drum in reference.MUSIC
    for effect in voice.EFFECTS:
        assert effect in reference.VOICE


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
    assert voices and all(v["name"] and "(" not in v["name"] for v in voices)
    name = next((v["name"] for v in voices if v["locale"].startswith("en_")), voices[0]["name"])
    story = {"lines": [{"speaker": "A", "voice": name, "text": "Hello.", "pause_after": 0.5},
                       {"speaker": "B", "voice": name, "text": "Hi.", "pitch": -4, "effect": "radio"}]}
    mix, clips = voice.render_story(story)
    assert len(clips) == 2 and len(mix) == len(clips[0]) + len(clips[1]) + int(0.5 * engine.SR)
    with pytest.raises(voice.VoiceError):
        voice.render_story({"lines": []})


@pytest.mark.skipif(not shutil.which("sandbox-exec"), reason="needs the macOS sandbox")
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
