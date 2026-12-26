"""Serbest mod: Claude'un yazdığı `render(sr)` işlevini ayrı bir süreçte çalıştırır.

Kod, ağ erişimi olmayan ve yalnızca kendi geçici klasörüne yazabilen bir macOS
kum havuzunda (sandbox-exec) koşar; süre sınırı vardır.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np

from .engine import SR, RecipeError, _finalize, _trim_tail

_RUNNER = """\
import sys
import numpy as np
import scipy
import scipy.signal
ns = {"np": np, "numpy": np, "scipy": scipy}
exec(compile(open(sys.argv[1], encoding="utf-8").read(), "ses_kodu", "exec"), ns)
x = np.asarray(ns["render"](int(sys.argv[3])), dtype=np.float64)
if x.ndim > 1:
    x = x.mean(axis=0 if x.shape[0] < x.shape[-1] else -1)
np.save(sys.argv[2], x)
"""
_PROFILE = """\
(version 1)
(allow default)
(deny network*)
(deny file-write*)
(allow file-write* (subpath "{job}") (literal "/dev/null"))
"""


def run_code(code: str, kind: str = "one-shot", gain: float = 0.85, timeout: float = 60) -> np.ndarray:
    if "def render" not in code:
        raise RecipeError("Kodda `render(sr)` işlevi yok.")
    job = Path(os.path.realpath(tempfile.mkdtemp(prefix="ses_kodu_")))
    try:
        (job / "sound.py").write_text(code, encoding="utf-8")
        (job / "runner.py").write_text(_RUNNER, encoding="utf-8")
        cmd = [sys.executable, "-I", str(job / "runner.py"), str(job / "sound.py"),
               str(job / "out.npy"), str(SR)]
        if shutil.which("sandbox-exec"):
            cmd = ["sandbox-exec", "-p", _PROFILE.format(job=job)] + cmd
        try:
            proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=job)
        except subprocess.TimeoutExpired:
            raise RecipeError(f"Kod {int(timeout)} saniyede bitmedi.")
        if proc.returncode != 0 or not (job / "out.npy").exists():
            last = (proc.stderr.strip().splitlines() or ["bilinmeyen hata"])[-1]
            raise RecipeError(f"Kod çalışmadı: {last}")
        x = np.load(job / "out.npy")
    finally:
        shutil.rmtree(job, ignore_errors=True)
    if x.ndim != 1 or len(x) == 0 or not np.all(np.isfinite(x)):
        raise RecipeError("Kod geçerli bir ses dizisi döndürmedi.")
    x = x[:int(SR * 60)]
    loop = kind == "loop"
    return _finalize(x if loop else _trim_tail(x), gain, loop)
