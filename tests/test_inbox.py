import os
import sys
import threading

import pytest

from sound_workshop import inbox, mcp_setup, runner


def test_requests_are_claimed_once_in_order_and_finished(tmp_path):
    box = inbox.Inbox(tmp_path)
    assert box.wait(0.1) is None
    first = box.add("jump sound", "sound effect", "Turkish")
    threading.Timer(0.2, lambda: box.add("second")).start()
    assert box.wait(2)["id"] == first["id"]
    assert box.wait(2)["text"] == "second" and box.claim() is None
    box.finish(first["id"], ["abc"], "made it")
    done = box.get(first["id"])
    assert done["status"] == inbox.DONE and done["sound_ids"] == ["abc"] and done["note"] == "made it"
    with pytest.raises(ValueError):
        box.finish("nope")


def test_a_claim_nobody_finished_becomes_available_again(tmp_path, monkeypatch):
    box = inbox.Inbox(tmp_path)
    req = box.add("x")
    assert box.claim()["id"] == req["id"] and box.claim() is None
    monkeypatch.setattr(inbox, "STALE_AFTER", 0)
    assert box.claim()["id"] == req["id"]


def test_prompt_tells_the_assistant_what_to_do_and_how_to_report():
    new = inbox.prompt_for({"id": "r1", "text": "a door", "kind": "sound effect", "language": "German"})
    assert "a door" in new and "German" in new and 'request_id "r1"' in new and "finish_request" in new
    change = inbox.prompt_for({"id": "r2", "text": "fuller", "sound_id": "s9", "sound_name": "jump"})
    assert "update_sound" in change and "s9" in change


def test_command_template_gets_the_prompt_without_a_shell():
    nasty = 'x"; rm -rf ~ #'
    assert runner.build_command("agent --prompt {prompt} --fast", nasty) == ["agent", "--prompt", nasty, "--fast"]
    assert runner.build_command("agent", "p") == ["agent", "p"]
    with pytest.raises(mcp_setup.SetupError):
        runner.build_command("   ", "p")


def test_runner_marks_a_silent_assistant_as_failed_and_keeps_a_report(tmp_path):
    box = inbox.Inbox(tmp_path)
    silent = box.claim(box.add("one")["id"])
    assert runner.run([sys.executable, "-c", "pass", "{prompt}"], silent, box)["status"] == inbox.FAILED
    crashed = box.claim(box.add("two")["id"])
    final = runner.run([sys.executable, "-c", "import sys; sys.exit('boom')", "{prompt}"], crashed, box)
    assert final["status"] == inbox.FAILED and "boom" in final["note"]
    missing = box.claim(box.add("three")["id"])
    assert runner.run(["/no/such/assistant"], missing, box)["status"] == inbox.FAILED
    reported = box.claim(box.add("four")["id"])
    script = ("import sys; sys.path.insert(0, sys.argv[1]); from sound_workshop.inbox import Inbox; "
              "Inbox(sys.argv[2]).finish(sys.argv[3], ['s1'], 'ok')")
    root = str(__import__("pathlib").Path(inbox.__file__).parent.parent)
    final = runner.run([sys.executable, "-c", script, root, str(tmp_path), reported["id"]], reported, box)
    assert final["status"] == inbox.DONE and final["sound_ids"] == ["s1"]


def test_only_one_of_many_simultaneous_claimers_gets_a_request(tmp_path):
    box = inbox.Inbox(tmp_path)
    box.add("only one")
    results = []
    threads = [threading.Thread(target=lambda: results.append(inbox.Inbox(tmp_path).claim())) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len([r for r in results if r]) == 1


def test_runner_does_not_fail_a_request_someone_else_took_over(tmp_path, monkeypatch):
    box = inbox.Inbox(tmp_path)
    ours = box.claim(box.add("slow")["id"])
    monkeypatch.setattr(inbox, "STALE_AFTER", 0)
    theirs = box.claim()  # went stale, another assistant took it
    assert theirs["claim"] != ours["claim"]
    final = runner.run([sys.executable, "-c", "pass", "{prompt}"], ours, box)
    assert final["status"] == inbox.WORKING
    assert inbox.STALE_AFTER == 0 and runner.TIMEOUT * 2 <= 45 * 60


def test_only_one_process_takes_over_a_stale_claim(tmp_path, monkeypatch):
    import json
    box = inbox.Inbox(tmp_path)
    abandoned = box.claim(box.add("abandoned")["id"])
    path = box._path(abandoned["id"])   # claimed long ago and never finished
    path.write_text(json.dumps({**abandoned, "updated": abandoned["updated"] - inbox.STALE_AFTER - 60}))
    results = []
    threads = [threading.Thread(target=lambda: results.append(inbox.Inbox(tmp_path).claim())) for _ in range(12)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len([r for r in results if r]) == 1


def test_options_and_a_project_folder_reach_the_assistant(tmp_path):
    box = inbox.Inbox(tmp_path)
    req = box.add("a door", "sound effect", "Turkish", options={"style": "Dark / horror", "takes": 3, "empty": ""})
    prompt = inbox.prompt_for(req)
    assert "Make this sound effect: a door" in prompt and "style = Dark / horror" in prompt and "takes = 3" in prompt
    assert "empty" not in prompt
    game = box.add("Do a sound pass.", options={"at_most_sounds": 8}, folder="/games/kiosk")
    prompt = inbox.prompt_for(game)
    assert "/games/kiosk" in prompt and "read-only" in prompt and "at_most_sounds = 8" in prompt


def test_claude_may_read_files_only_for_a_project_request(monkeypatch):
    monkeypatch.setattr(mcp_setup, "find_claude", lambda: "/usr/local/bin/claude")
    plain, project = runner.claude_command(), runner.claude_command(read_project=True)
    assert "Read" not in plain[-1] and "Bash" not in project[-1] and "Write" not in project[-1]
    assert project[-1].endswith("Read,Glob,Grep") and plain[2] == "{prompt}"


def test_a_project_request_runs_inside_the_project(tmp_path):
    box = inbox.Inbox(tmp_path / "lib")
    game = tmp_path / "game"
    game.mkdir()
    req = box.claim(box.add("pass", folder=str(game))["id"])
    marker = tmp_path / "cwd.txt"
    code = f"import os; open({str(marker)!r}, 'w').write(os.getcwd())"
    runner.run([sys.executable, "-c", code, "{prompt}"], req, box)
    assert os.path.realpath(marker.read_text()) == os.path.realpath(game)


def test_closing_stops_a_running_assistant_at_once_and_says_why(tmp_path):
    import time
    from sound_workshop import procs
    procs.reset()
    box = inbox.Inbox(tmp_path)
    req = box.claim(box.add("slow")["id"])
    result = {}
    worker = threading.Thread(target=lambda: result.update(runner.run(
        [sys.executable, "-c", "import time; time.sleep(60)", "{prompt}"], req, box)))
    started = time.time()
    worker.start()
    time.sleep(0.8)
    procs.stop_all()
    worker.join(10)
    try:
        assert not worker.is_alive() and time.time() - started < 8
        assert result["status"] == inbox.FAILED and "closed" in result["note"]
        with pytest.raises(OSError):
            procs.run([sys.executable, "-c", "pass"], 5)          # nothing new starts while closing
    finally:
        procs.reset()
    assert procs.run([sys.executable, "-c", "pass"], 5).returncode == 0
