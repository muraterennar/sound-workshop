"""Speech providers: the system voices stay the default, and external ones plug in."""
import base64
import json
import shutil
import sys
import threading
import wave
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import pytest

from sound_workshop import engine, library, tts, voice

needs_say = pytest.mark.skipif(not shutil.which("say"), reason="needs the macOS say command")


def _wav_bytes(seconds: float = 0.5, rate: int = 22050) -> bytes:
    import io
    out = io.BytesIO()
    with wave.open(out, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        tone = (np.sin(np.arange(int(rate * seconds)) * 0.1) * 9000).astype("<i2")
        w.writeframes(tone.tobytes())
    return out.getvalue()


@pytest.fixture
def service():
    """A stand-in speech service: answers POST /tts with a WAV and remembers what it was asked."""
    seen = []

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            seen.append(body)
            if body["text"] == "boom":
                self.send_error(500, "model not loaded")
            elif self.path == "/json":
                data = json.dumps({"audio_base64": base64.b64encode(_wav_bytes()).decode()}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(data)
            else:
                self.send_response(200)
                self.send_header("Content-Type", "audio/wav")
                self.end_headers()
                self.wfile.write(_wav_bytes())

        def log_message(self, *args):
            pass

    class Quick(HTTPServer):
        def server_bind(self):  # skip HTTPServer's host-name lookup, which can take half a minute
            import socketserver
            socketserver.TCPServer.server_bind(self)
            self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    server = Quick(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}", seen
    server.shutdown()


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """Point the provider settings and the voices folder at an empty place."""
    monkeypatch.setattr(tts, "CONFIG", tmp_path / "tts_providers.json")
    monkeypatch.setattr(voice, "VOICES_DIR", tmp_path / "voices")
    monkeypatch.delenv("SOUND_WORKSHOP_TTS_URL", raising=False)
    voice.take_warnings()

    def write(*providers):
        (tmp_path / "tts_providers.json").write_text(json.dumps({"providers": list(providers)}))
    return write


def test_without_settings_only_the_built_in_providers_exist(settings):
    assert [p.name for p in tts.providers()] == ["piper", "system"]
    assert isinstance(tts.find("", "")[0], tts.SystemProvider)          # no voice named: the Mac's default
    with pytest.raises(voice.VoiceError):
        tts.find("x", "nobody")


def test_an_http_service_reads_lines_and_receives_the_whole_request(settings, service):
    url, seen = service
    settings({"name": "studio", "type": "http", "url": f"{url}/tts", "performs_emotion": True,
              "voices": [{"name": "anna", "locale": "de_DE"}]})
    listed = [v for v in voice.list_voices() if v["provider"] == "studio"]
    assert listed == [{"name": "studio:anna", "locale": "de_DE", "quality": "neural", "engine": "http",
                       "provider": "studio"}]
    for line in ({"voice": "studio:anna"}, {"provider": "studio", "voice": "anna"}, {"provider": "studio"}):
        audio = voice.render_line({"text": "Guten Tag", "emotion": "angry", "intensity": 0.8, **line})
        assert abs(len(audio) / engine.SR - 0.5) < 0.02              # resampled from the service's 22.05 kHz
    asked = seen[-1]
    assert asked["text"] == "Guten Tag" and asked["voice"] == "anna" and asked["language"] == "de_DE"
    assert asked["emotion"] == "angry" and asked["intensity"] == 0.8 and asked["rate"] == 175
    assert asked["reference_audio"] is None and voice.take_warnings() == []


def test_a_service_may_answer_with_base64_json_and_gets_the_reference_clip(settings, service, tmp_path):
    url, seen = service
    settings({"name": "studio", "type": "http", "url": f"{url}/json", "voices": [{"name": "anna"}]})
    clip = tmp_path / "anna_angry.wav"
    clip.write_bytes(_wav_bytes(0.1))
    audio = voice.render_line({"text": "hi", "voice": "studio:anna", "ref_audio": str(clip)})
    assert len(audio) > 1000 and seen[-1]["reference_audio"] == str(clip)


@needs_say
def test_a_service_that_is_down_falls_back_to_the_system_voice_with_a_note(settings, service):
    url, _ = service
    settings({"name": "down", "type": "http", "url": "http://127.0.0.1:9/tts", "fallback": True, "timeout": 2,
              "voices": [{"name": "x", "locale": "en_US"}]},
             {"name": "broken", "type": "http", "url": f"{url}/tts", "fallback": True, "voices": [{"name": "x"}]})
    audio = voice.render_line({"text": "Hello there.", "voice": "down:x"})
    notes = voice.take_warnings()
    assert len(audio) > engine.SR * 0.3 and len(notes) == 1 and "down" in notes[0]
    voice.render_line({"text": "boom", "voice": "broken:x"})          # the service itself reports an error
    assert "500" in voice.take_warnings()[0]


def test_without_fallback_a_failure_is_an_error_that_names_the_service(settings):
    settings({"name": "strict", "type": "http", "url": "http://127.0.0.1:9/tts", "fallback": False, "timeout": 2,
              "voices": [{"name": "x"}]})
    with pytest.raises(voice.VoiceError) as error:
        voice.render_line({"text": "Hello", "voice": "strict:x"})
    assert "strict" in str(error.value) and "127.0.0.1:9" in str(error.value)


def test_a_command_provider_from_settings_gets_its_own_voice_id(settings, tmp_path):
    wrapper = Path(__file__).resolve().parent.parent / "docs" / "examples" / "tts_wrapper.py"
    seen = tmp_path / "voice.txt"
    script = tmp_path / "say.py"
    script.write_text(f"import sys, runpy\nopen({str(seen)!r}, 'w').write(sys.argv[1])\n"
                      f"sys.argv = [sys.argv[0]] + sys.argv[2:]\nrunpy.run_path({str(wrapper)!r}, run_name='__main__')\n")
    settings({"name": "script", "type": "command", "voices": [{"name": "narrator", "locale": "tr_TR"}],
              "command": f"{sys.executable} {script} {{voice}} --text {{text}} --out {{out}}"})
    audio = voice.render_line({"text": "merhaba", "voice": "script:narrator"})
    assert len(audio) > 1000 and seen.read_text() == "narrator"


def test_bad_settings_are_reported_not_fatal(settings, tmp_path):
    settings({"name": "", "type": "http", "url": "http://x"}, {"name": "ftp", "type": "http", "url": "ftp://x"},
             {"name": "odd", "type": "carrier-pigeon"}, {"name": "system", "type": "http", "url": "http://x"})
    assert [p.name for p in tts.providers()] == ["piper", "system"]
    assert len(voice.take_warnings()) == 3      # two of them are the same complaint, said once
    (tmp_path / "tts_providers.json").write_text("{ not json")
    assert [p.name for p in tts.providers()] == ["piper", "system"] and "tts_providers.json" in voice.take_warnings()[0]


def test_one_service_can_be_tried_with_an_environment_variable(settings, service, monkeypatch):
    url, _ = service
    monkeypatch.setenv("SOUND_WORKSHOP_TTS_URL", f"{url}/tts")
    assert any(v["name"] == "external:default" for v in voice.list_voices())


def test_the_example_settings_file_is_valid(settings, tmp_path):
    example = json.loads(tts.EXAMPLE.read_text())
    (tmp_path / "tts_providers.json").write_text(json.dumps(example))
    names = [p.name for p in tts.providers()]
    assert names[:2] == ["my-service", "my-script"] and voice.take_warnings() == []


def test_a_wav_made_elsewhere_can_be_imported_played_and_exported(tmp_path):
    lib = library.Library(tmp_path / "lib")
    outside = tmp_path / "Narration Take 1.wav"
    outside.write_bytes(_wav_bytes(1.0, 48000))
    item = lib.import_audio(outside, group="kiosk", gain=0.5, lines=[{"speaker": "Narrator", "text": "Once."}],
                            request="from my other tool")
    assert item["type"] == "import" and item["name"] == "narration_take_1" and item["group"] == "kiosk"
    audio = engine.read_wav(item["files"][0])
    assert abs(len(audio) / engine.SR - 1.0) < 0.01 and abs(np.max(np.abs(audio)) - 0.475) < 0.01
    assert lib.get(item["id"])["recipe"]["lines"][0]["text"] == "Once."
    second = lib.import_audio(outside, into=item["id"])
    assert len(second["files"]) == 2
    out = tmp_path / "game"
    manifest = json.loads(lib.export([lib.get(item["id"])], out, "wav").read_text())
    assert manifest["narration_take_1"]["files"] == ["narration_take_1_1.wav", "narration_take_1_2.wav"]
    for bad in ("relative.wav", str(tmp_path / "missing.wav"), str(tmp_path)):
        with pytest.raises(RuntimeError):
            lib.import_audio(bad)
    (tmp_path / "notes.txt").write_text("x")
    silent = tmp_path / "silent.wav"
    with wave.open(str(silent), "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100); w.writeframes(b"\0\0" * 4410)
    for bad in (tmp_path / "notes.txt", silent):
        with pytest.raises(RuntimeError):
            lib.import_audio(bad)
    sfx = lib.add("sfx", {"name": "blip", "layers": []}, [np.ones(100) * 0.1])
    with pytest.raises(RuntimeError):
        lib.import_audio(outside, into=sfx["id"])


def test_mcp_import_tool_and_speech_warnings(settings, tmp_path, monkeypatch):
    from mcp.server.mcpserver.exceptions import ToolError
    from sound_workshop import mcp_server
    monkeypatch.setattr(mcp_server, "_lib", lambda: library.Library(tmp_path / "lib"))
    outside = tmp_path / "line.wav"
    outside.write_bytes(_wav_bytes())
    made = mcp_server.import_voice_take(str(outside), name="guard_line", group="kiosk", gain=0.8,
                                        lines=[{"speaker": "Guard", "text": "Halt."}])
    assert made["type"] == "import" and made["name"] == "guard_line" and made["analysis"]["duration_s"] == 0.5
    more = mcp_server.import_voice_take(str(outside), sound_id=made["id"])
    assert len(more["paths"]) == 2
    with pytest.raises(ToolError):
        mcp_server.import_voice_take("not/absolute.wav")
    with pytest.raises(ToolError):
        mcp_server.update_sound(made["id"], {"title": "x", "lines": []})
    with pytest.raises(ToolError):
        mcp_server.make_voice("t", [{"speaker": "A", "provider": "nobody", "voice": "x", "text": "hi"}])
    if shutil.which("say"):
        settings({"name": "down", "type": "http", "url": "http://127.0.0.1:9/tts", "fallback": True, "timeout": 2,
                  "voices": [{"name": "x", "locale": "en_US"}]})
        spoken = mcp_server.make_voice("t", [{"speaker": "A", "voice": "down:x", "text": "Hello there."}])
        assert spoken["warnings"] and "down" in spoken["warnings"][0]


def test_other_providers_still_list_their_voices_when_the_system_has_none(settings, monkeypatch):
    def no_say():
        raise voice.VoiceError("no say here")
    monkeypatch.setattr(voice, "system_voices", no_say)
    settings({"name": "studio", "type": "http", "url": "http://127.0.0.1:9/tts", "voices": [{"name": "anna"}]})
    assert [v["name"] for v in voice.list_voices()] == ["studio:anna"]
