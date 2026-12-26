"""Free mode: runs a model-written `render(sr)` function in a separate process.

The code is untrusted - whoever is on the other end of the MCP connection wrote
it, possibly under prompt injection - so it runs inside a deny-by-default macOS
sandbox (sandbox-exec): it can read the Python runtime and its own temporary
folder and nothing else, write only to that folder, start no other program and
open no network connection. It gets an empty environment and a time limit, and
if the sandbox is unavailable it does not run at all.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

import numpy as np

from .engine import SR, RecipeError, _finalize, _trim_tail
from .i18n import tr

SANDBOX = "/usr/bin/sandbox-exec"
_RUNNER = """\
import sys
import numpy as np
import scipy
import scipy.signal
ns = {"np": np, "numpy": np, "scipy": scipy}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), "sound_code", "exec"), ns)
x = np.asarray(ns["render"](int(sys.argv[3])), dtype=np.float64)
if x.ndim > 1:
    x = x.mean(axis=0 if x.shape[0] < x.shape[-1] else -1)
np.save(sys.argv[2], x)
"""
# What an interpreter needs from the system to start and import numpy/scipy.
_SYSTEM_READS = ["/usr/lib", "/usr/share", "/System/Library", "/Library/Apple", "/private/var/db/dyld",
                 "/private/var/db/timezone"]
_SYSTEM_FILES = ["/", "/dev/null", "/dev/urandom", "/dev/random", "/private/etc/localtime"]


def _quote(path: str) -> str:
    return '"' + path.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _runtime_roots() -> list[str]:
    """Folders that hold the interpreter, the standard library and site-packages."""
    paths = sysconfig.get_paths()
    return sorted({os.path.realpath(p) for p in (sys.prefix, sys.base_prefix, sys.exec_prefix,
                                                 sys.base_exec_prefix, paths["stdlib"], paths["purelib"],
                                                 paths["platlib"])})


def sandbox_profile(job: str) -> str:
    roots = " ".join(f"(subpath {_quote(r)})" for r in _runtime_roots())
    system = " ".join(f"(subpath {_quote(p)})" for p in _SYSTEM_READS)
    files = " ".join(f"(literal {_quote(p)})" for p in _SYSTEM_FILES)
    return f"""(version 1)
(deny default)
(allow process-exec {roots})
(allow file-read-metadata)
(allow file-read* {system} {files} {roots} (subpath {_quote(job)}))
(allow file-write* (subpath {_quote(job)}) (literal "/dev/null"))
(allow sysctl-read)
(allow signal (target self))
"""


def run_code(code: str, kind: str = "one-shot", gain: float = 0.85, timeout: float = 60) -> np.ndarray:
    if "def render" not in code:
        raise RecipeError(tr("The code has no `render(sr)` function."))
    if not os.access(SANDBOX, os.X_OK):
        raise RecipeError(tr("Code cannot run here: the macOS sandbox ({path}) is not available.", path=SANDBOX))
    job = Path(os.path.realpath(tempfile.mkdtemp(prefix="sound_workshop_code_")))
    try:
        (job / "sound.py").write_text(code, encoding="utf-8")
        (job / "runner.py").write_text(_RUNNER, encoding="utf-8")
        cmd = [SANDBOX, "-p", sandbox_profile(str(job)), sys.executable, "-I", str(job / "runner.py"),
               str(job / "sound.py"), str(job / "out.npy"), str(SR)]
        env = {"PATH": "/usr/bin:/bin", "HOME": str(job), "TMPDIR": str(job)}  # nothing inherited
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=job, env=env)
        except subprocess.TimeoutExpired:
            raise RecipeError(tr("The code did not finish in {n} seconds.", n=int(timeout)))
        if proc.returncode != 0 or not (job / "out.npy").exists():
            last = (proc.stderr.strip().splitlines() or [tr("unknown error")])[-1][:300]
            raise RecipeError(tr("The code failed: {error}", error=last))
        x = np.load(job / "out.npy")
    finally:
        shutil.rmtree(job, ignore_errors=True)
    if x.ndim != 1 or len(x) == 0 or not np.all(np.isfinite(x)):
        raise RecipeError(tr("The code did not return a valid audio array."))
    x = x[:int(SR * 60)]
    loop = kind == "loop"
    return _finalize(x if loop else _trim_tail(x), gain, loop)
