import json
import shutil

import numpy as np
import pytest

from ses_atolyesi import claude_bridge, engine, freecode, library, prompts, voice


def test_parse_output_prefers_structured_output():
    out = claude_bridge.parse_output(json.dumps({"is_error": False, "structured_output": {"a": 1}}))
    assert out == {"a": 1}
    out = claude_bridge.parse_output(json.dumps({"result": '{"b": 2}'}))
    assert out == {"b": 2}


@pytest.mark.parametrize("stdout", ["", "not json", json.dumps({"is_error": True, "result": "x"}),
                                    json.dumps({"result": "sorry"})])
def test_parse_output_errors(stdout):
    with pytest.raises(claude_bridge.ClaudeError):
        claude_bridge.parse_output(stdout, "boom", 1)


def test_command_isolates_the_call_and_keeps_tools_last():
    cmd = claude_bridge.build_command("claude", "SYS", {"type": "object"}, "sonnet", "Read,Glob")
    assert cmd[-2:] == ["--tools", "Read,Glob"] and "--safe-mode" in cmd
    assert cmd[cmd.index("--system-prompt") + 1] == "SYS"


def test_system_prompts_carry_the_skills_and_never_ask_for_mirli_calls():
    for mode in prompts.MODE_SKILLS:
        text = prompts.system_prompt(mode)
        assert "NOT available" in text
        for skill in prompts.MODE_SKILLS[mode]:
            if prompts.skill_status(skill):
                assert f"--- {skill}/SKILL.md ---" in text


def test_user_prompt_includes_options_and_current_version():
    p = prompts.user_prompt("daha tok olsun", {"Stil": "8-bit", "Süre": "Otomatik"}, {"name": "x"})
    assert "Stil: 8-bit" in p and "Süre" not in p and '"name": "x"' in p and p.endswith("daha tok olsun")


def test_freecode_runs_and_blocks_writes_outside(tmp_path):
    good = "def render(sr):\n    t = np.arange(int(sr*0.2))/sr\n    return np.sin(2*np.pi*440*t)\n"
    x = freecode.run_code(good)
    assert 0.15 < len(x) / engine.SR <= 0.2
    target = tmp_path / "leak.txt"
    bad = f"def render(sr):\n    open({str(target)!r}, 'w').write('x')\n    return np.ones(10)\n"
    if shutil.which("sandbox-exec"):
        with pytest.raises(engine.RecipeError):
            freecode.run_code(bad)
        assert not target.exists()
    with pytest.raises(engine.RecipeError):
        freecode.run_code("x = 1")


@pytest.mark.skipif(not shutil.which("say"), reason="macOS say yok")
def test_voice_reads_a_scene():
    voices = voice.list_voices()
    assert voices and all(v["name"] and "(" not in v["name"] for v in voices)
    name = next((v["name"] for v in voices if v["locale"] == "tr_TR"), voices[0]["name"])
    story = {"lines": [{"speaker": "A", "voice": name, "text": "Merhaba.", "pause_after": 0.5},
                       {"speaker": "B", "voice": name, "text": "Selam.", "pitch": -4, "effect": "radio"}]}
    mix, clips = voice.render_story(story)
    assert len(clips) == 2
    assert len(mix) == len(clips[0]) + len(clips[1]) + int(0.5 * engine.SR)
    with pytest.raises(voice.VoiceError):
        voice.render_story({"lines": []})


def test_library_saves_lists_exports_and_deletes(tmp_path):
    lib = library.Library(tmp_path / "lib")
    x = np.sin(np.linspace(0, 100, 4410))
    item = lib.add("sfx", {"name": "Coin Pickup!", "kind": "set", "gain": 0.7, "layers": []},
                   [x, x * 0.5], request="para sesi", group="oyun")
    assert item["name"] == "coin_pickup" and len(item["files"]) == 2
    again = library.Library(tmp_path / "lib").items()
    assert [i["id"] for i in again] == [item["id"]]
    lib.update(item, {"name": "coin", "kind": "set", "gain": 0.7, "layers": []}, [x])
    assert len(lib.get(item["id"])["files"]) == 1

    out = tmp_path / "game" / "sfx"
    manifest = lib.export([lib.get(item["id"])], out, "wav")
    assert (out / "coin.wav").is_file()
    data = json.loads(manifest.read_text())
    assert data["coin"] == {"files": ["coin.wav"], "kind": "set", "gain": 0.7}

    lib.delete(item["id"])
    assert lib.items() == []


def test_mcp_setup_status_and_snippets(tmp_path):
    from ses_atolyesi import mcp_setup
    cfg = tmp_path / "claude.json"
    assert mcp_setup.status(cfg)[0] == "missing"
    cmd = mcp_setup.server_command()
    cfg.write_text(json.dumps({"mcpServers": {"ses-atolyesi": {"command": cmd[0], "args": cmd[1:]}}}))
    assert mcp_setup.status(cfg)[0] == "connected"
    cfg.write_text(json.dumps({"mcpServers": {"ses-atolyesi": {"command": "/old/python", "args": ["x.py"]}}}))
    assert mcp_setup.status(cfg)[0] == "stale"
    assert mcp_setup.add_command().startswith("claude mcp add --scope user ses-atolyesi -- ")
    snippet = json.loads(mcp_setup.json_config())["mcpServers"]["ses-atolyesi"]
    assert [snippet["command"], *snippet["args"]] == cmd and cmd[1].endswith("mcp_server.py")


def test_skill_install_and_status(tmp_path):
    from ses_atolyesi import mcp_setup
    target = tmp_path / "skills" / "ses-atolyesi" / "SKILL.md"
    assert mcp_setup.skill_status(target)[0] == "missing"
    mcp_setup.install_skill(target)
    assert mcp_setup.skill_status(target)[0] == "installed"
    target.write_text("old")
    assert mcp_setup.skill_status(target)[0] == "outdated"


def test_version_is_consistent():
    import tomllib
    from pathlib import Path
    import ses_atolyesi
    root = Path(ses_atolyesi.__file__).parent.parent
    assert tomllib.loads((root / "pyproject.toml").read_text())["project"]["version"] == ses_atolyesi.__version__
    assert f"## {ses_atolyesi.__version__}" in (root / "CHANGELOG.md").read_text()
