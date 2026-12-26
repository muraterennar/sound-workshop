"""Child programs the app starts: speech engines, assistants, installers, sandboxed code.

They are run through here so that closing the window can stop them. A worker
thread blocked on a child that takes minutes (an assistant handling a request)
would otherwise still be running when Qt destroys it, and Qt aborts the whole
program for that.
"""
from __future__ import annotations

import subprocess
import threading

_live: set[subprocess.Popen] = set()
_lock = threading.Lock()
_cancelled = False


def run(cmd: list[str], timeout: float, **kwargs) -> subprocess.CompletedProcess:
    """subprocess.run, but the child can be stopped from another thread with stop_all()."""
    kwargs.setdefault("stdin", subprocess.DEVNULL)
    with _lock:
        if _cancelled:
            raise OSError("shutting down")
        proc = subprocess.Popen(cmd, **kwargs)
        _live.add(proc)
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.communicate()
        raise
    finally:
        with _lock:
            _live.discard(proc)
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


def stop_all() -> None:
    """Stop every running child and refuse new ones: the app is closing."""
    global _cancelled
    with _lock:
        _cancelled = True
        children = list(_live)
    for proc in children:
        try:
            proc.terminate()
        except OSError:
            pass


def cancelled() -> bool:
    return _cancelled


def reset() -> None:
    global _cancelled
    with _lock:
        _cancelled = False
