"""Requests typed in the app, waiting for an AI assistant to pick them up.

MCP is client-driven: the server cannot push a prompt to a connected assistant.
So the app queues what the user asks for, and an assistant collects it with the
`wait_for_request` tool (it "listens"), or the app launches a command-line
assistant for that one request. Either way the assistant ends with
`finish_request`, and the app shows the outcome.

Requests are small JSON files in `<library>/_requests/`, so the app and the MCP
server (separate processes) share them without a daemon.
"""
from __future__ import annotations

import contextlib
import fcntl
import json
import os
import time
import uuid
from pathlib import Path

from .library import DEFAULT_ROOT

PENDING, WORKING, DONE, FAILED = "pending", "working", "done", "failed"
KEEP = 40                 # finished requests kept for the app's history
STALE_AFTER = 45 * 60     # a claimed request nobody finished goes back to pending;
                          # must stay well above runner.TIMEOUT so a slow run is not taken twice


class Inbox:
    def __init__(self, library_root: str | Path = DEFAULT_ROOT):
        self.root = Path(library_root) / "_requests"
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, request_id: str) -> Path:
        return self.root / f"{Path(request_id).name}.json"

    def _write(self, req: dict) -> dict:
        # a private temp name: the app and several assistants may write the same request at once
        tmp = self._path(req["id"]).with_suffix(f".{uuid.uuid4().hex}.tmp")
        tmp.write_text(json.dumps(req, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self._path(req["id"]))  # atomic: the other process never sees half a file
        return req

    def get(self, request_id: str) -> dict | None:
        try:
            return json.loads(self._path(request_id).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def all(self) -> list[dict]:
        """Every request, oldest first."""
        found = [self.get(p.stem) for p in self.root.glob("*.json")]
        return sorted((r for r in found if isinstance(r, dict) and "id" in r and "status" in r),
                      key=lambda r: r.get("created", 0))

    def add(self, text: str, kind: str = "", language: str = "English", sound_id: str = "",
            sound_name: str = "", options: dict | None = None, folder: str = "") -> dict:
        """Queue a request. `sound_id` means: change this existing sound in place.
        `options` are the hints chosen in the window; `folder` is a game project to read."""
        req = {"id": time.strftime("%H%M%S-") + uuid.uuid4().hex[:6], "text": text.strip(), "kind": kind,
               "language": language, "sound_id": sound_id, "sound_name": sound_name,
               "options": dict(options or {}), "folder": folder, "status": PENDING,
               "created": time.time(), "updated": time.time(), "sound_ids": [], "note": ""}
        self._prune()
        return self._write(req)

    def _prune(self) -> None:
        finished = [r for r in self.all() if r["status"] in (DONE, FAILED)]
        for old in finished[:-KEEP]:
            self._path(old["id"]).unlink(missing_ok=True)

    @contextlib.contextmanager
    def _locked(self):
        """One queue-wide lock (flock works across processes and threads), so that
        reading a request's state and changing it happen as one step."""
        with open(self.root / ".lock", "w") as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            try:
                yield
            finally:
                fcntl.flock(handle, fcntl.LOCK_UN)

    def claim(self, request_id: str | None = None) -> dict | None:
        """Mark the given (or the oldest pending) request as being worked on.

        The app and any number of assistants run in separate processes; under the
        lock exactly one of them sees a request as free and takes it. That also
        covers a claim that went stale: once one caller has taken it over, the
        others read it as freshly claimed.
        """
        with self._locked():
            now = time.time()
            for req in self.all():
                stale = req["status"] == WORKING and now - req.get("updated", 0) > STALE_AFTER
                if request_id not in (None, req["id"]) or not (req["status"] == PENDING or stale):
                    continue
                req.update(status=WORKING, updated=now, claim=uuid.uuid4().hex)
                return self._write(req)
        return None

    def wait(self, timeout: float = 50.0, poll: float = 0.5) -> dict | None:
        """Block until a request is pending (or the timeout passes) and claim it."""
        deadline = time.time() + max(0.0, timeout)
        while True:
            req = self.claim()
            if req or time.time() >= deadline:
                return req
            time.sleep(poll)

    def finish(self, request_id: str, sound_ids: list[str] | None = None, note: str = "",
               failed: bool = False) -> dict:
        with self._locked():
            req = self.get(request_id)
            if req is None:
                raise ValueError(f"No request with id {request_id!r}.")
            req.update(status=FAILED if failed else DONE, sound_ids=list(sound_ids or []), note=note.strip(),
                       updated=time.time())
            return self._write(req)

    def remove(self, request_id: str) -> None:
        self._path(request_id).unlink(missing_ok=True)


def prompt_for(req: dict) -> str:
    """What a command-line assistant is told when the app launches it for one request."""
    kind = f" {req['kind']}" if req.get("kind") else " sound"
    if req.get("sound_id"):
        task = (f"Change the existing sound with id {req['sound_id']} ({req.get('sound_name', '')}) in place "
                f"using get_sound and update_sound. The change the user wants: {req['text']}")
    elif req.get("folder"):
        task = (f"The game project is at {req['folder']} (read-only: do not change its files). {req['text']} "
                "Follow the sound-pass method in recipe_reference(\"workflow\"), but do not wait for approval of "
                "the list: the user reviews the finished sounds in the window.")
    else:
        task = f"Make this{kind}: {req['text']}"
    hints = {k: v for k, v in (req.get("options") or {}).items() if v not in ("", None)}
    if hints:
        task += "\nThe user chose these options; honour them: " + ", ".join(f"{k} = {v}" for k, v in hints.items())
    return (f"Sound Workshop request {req['id']}. Use the sound-workshop MCP tools "
            f"(read recipe_reference first).\n{task}\n"
            f"Write descriptions and notes in {req.get('language', 'English')}. Do not call play_sound: the app "
            f"plays the result. When you are done, call finish_request with request_id \"{req['id']}\", the ids "
            "of the sounds you made or changed, and a one-sentence note for the user. If you cannot do it, "
            "call finish_request with failed=true and say why.")
