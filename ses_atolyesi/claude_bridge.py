"""Claude Code'u arka planda (`claude -p`) çalıştırıp şemaya uygun yanıt alır."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from pathlib import Path

MODELS = {"Hızlı (Sonnet)": "sonnet", "En iyi (Opus)": "opus", "Hesabın varsayılanı": ""}


class ClaudeError(RuntimeError):
    pass


def find_claude() -> str | None:
    found = shutil.which("claude")
    if found:
        return found
    for cand in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"),
                 Path("/usr/local/bin/claude")):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None


def build_command(claude: str, system: str, schema: dict, model: str = "sonnet",
                  tools: str = "") -> list[str]:
    cmd = [claude, "-p", "--output-format", "json",
           # Kullanıcının eklentileri, kancaları ve MCP sunucuları yüklenmesin:
           # istek hızlı başlar ve yalnızca bizim verdiğimiz talimatla çalışır.
           "--safe-mode", "--strict-mcp-config", "--no-session-persistence",
           "--system-prompt", system, "--json-schema", json.dumps(schema)]
    if model:
        cmd += ["--model", model]
    return cmd + ["--tools", tools]


def parse_output(stdout: str, stderr: str = "", returncode: int = 0) -> dict:
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        detail = (stderr or stdout or "").strip()[-400:] or f"çıkış kodu {returncode}"
        raise ClaudeError(f"Claude yanıt vermedi: {detail}")
    if not isinstance(data, dict) or data.get("is_error"):
        raise ClaudeError(f"Claude hata döndürdü: {str((data or {}).get('result', ''))[:400]}")
    out = data.get("structured_output")
    if out is None:  # şema aracı kullanılmadıysa metinden ayıkla
        try:
            out = json.loads(data.get("result") or "")
        except json.JSONDecodeError:
            raise ClaudeError("Claude şemaya uygun yanıt vermedi: " + str(data.get("result", ""))[:400])
    if not isinstance(out, dict):
        raise ClaudeError("Claude'un yanıtı beklenen biçimde değil.")
    return out


def ask(system: str, prompt: str, schema: dict, *, model: str = "sonnet", tools: str = "",
        cwd: str | None = None, timeout: float = 300) -> dict:
    claude = find_claude()
    if not claude:
        raise ClaudeError("`claude` komutu bulunamadı. Claude Code kurulu ve PATH'te olmalı.")
    try:
        proc = subprocess.run(build_command(claude, system, schema, model, tools), input=prompt,
                              text=True, capture_output=True, cwd=cwd, timeout=timeout)
    except subprocess.TimeoutExpired:
        raise ClaudeError(f"Claude {int(timeout)} saniyede yanıt vermedi.")
    except OSError as e:
        raise ClaudeError(f"Claude başlatılamadı: {e}")
    return parse_output(proc.stdout, proc.stderr, proc.returncode)
