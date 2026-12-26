"""MCP sunucusunu Claude Code'a (ve başka istemcilere) bağlamak için bilgiler."""
from __future__ import annotations

import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from . import claude_bridge

NAME = "ses-atolyesi"
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "mcp_server.py"
CLAUDE_CONFIG = Path.home() / ".claude.json"
SKILL = Path.home() / ".claude" / "skills" / NAME / "SKILL.md"
SKILL_SOURCE = ROOT / "skills" / NAME
TOOLS = [
    ("recipe_reference", "Tarif biçimini okur (efekt, müzik, seslendirme, kod)"),
    ("make_sound", "Efekt, ambiyans döngüsü ya da müzik üretir"),
    ("make_voice", "Replikleri Mac'in sesleriyle okur"),
    ("make_sound_from_code", "Tarifin yetmediği sesi Python koduyla üretir"),
    ("update_sound", "Var olan sesi yerinde yeniden üretir"),
    ("list_sounds / get_sound", "Kütüphanede arar, tarifi getirir"),
    ("list_voices", "Kurulu konuşma seslerini listeler"),
    ("play_sound / stop_playback", "Sesi hoparlörden çalar / durdurur"),
    ("export_sounds", "Sesleri oyun klasörüne kopyalar, manifest yazar"),
    ("delete_sound", "Sesi kütüphaneden siler"),
    ("open_app", "Bu pencereyi açar"),
]


def server_command() -> list[str]:
    return [sys.executable, str(SCRIPT)]


def add_command() -> str:
    """Terminale yapıştırılacak bağlama komutu."""
    return f"claude mcp add --scope user {NAME} -- " + " ".join(shlex.quote(p) for p in server_command())


def json_config() -> str:
    """Claude Desktop, Cursor gibi istemcilerin ayar dosyasına eklenecek bölüm."""
    cmd = server_command()
    return json.dumps({"mcpServers": {NAME: {"command": cmd[0], "args": cmd[1:]}}}, indent=2,
                      ensure_ascii=False)


def status(config: Path = CLAUDE_CONFIG) -> tuple[str, str]:
    """('connected' | 'stale' | 'missing', açıklama). Claude Code'un ayar dosyasını okur."""
    try:
        entry = (json.loads(config.read_text(encoding="utf-8")).get("mcpServers") or {}).get(NAME)
    except (OSError, json.JSONDecodeError):
        entry = None
    if not entry:
        return "missing", "Claude Code'a bağlı değil."
    current = [entry.get("command", ""), *(entry.get("args") or [])]
    if current != server_command():
        return "stale", "Bağlı ama eski bir yolu gösteriyor (klasör taşınmış olabilir). Yeniden bağla."
    return "connected", "Claude Code'a bağlı: bütün oturumlarında kullanılabilir."


def skill_status(installed: Path = SKILL) -> tuple[str, str]:
    """('installed' | 'outdated' | 'missing', açıklama). Kurulu skill'i projedekiyle karşılaştırır."""
    source = SKILL_SOURCE / "SKILL.md"
    if not installed.is_file():
        return "missing", "Skill kurulu değil."
    if source.is_file() and installed.read_text(encoding="utf-8") != source.read_text(encoding="utf-8"):
        return "outdated", "Skill kurulu ama projedeki sürümden farklı. Yeniden kur."
    return "installed", f"Skill kurulu: {installed}"


def install_skill(installed: Path = SKILL) -> str:
    """Projedeki skill klasörünü ~/.claude/skills altına kopyalar."""
    if not (SKILL_SOURCE / "SKILL.md").is_file():
        raise claude_bridge.ClaudeError(f"Skill kaynağı bulunamadı: {SKILL_SOURCE}")
    try:
        shutil.copytree(SKILL_SOURCE, installed.parent, dirs_exist_ok=True)
    except OSError as e:
        raise claude_bridge.ClaudeError(f"Skill kurulamadı: {e}")
    return "Skill kuruldu. Yeni Claude Code oturumlarında hazır."


def connect() -> str:
    """Sunucuyu kullanıcı kapsamında kaydeder; eski kayıt varsa yenisiyle değiştirir."""
    claude = claude_bridge.find_claude()
    if not claude:
        raise claude_bridge.ClaudeError("`claude` komutu bulunamadı. Claude Code kurulu olmalı.")
    try:
        if status()[0] != "missing":
            subprocess.run([claude, "mcp", "remove", NAME, "-s", "user"], capture_output=True,
                           text=True, timeout=60)
        proc = subprocess.run([claude, "mcp", "add", "--scope", "user", NAME, "--", *server_command()],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise claude_bridge.ClaudeError(f"Bağlanamadı: {e}")
    if proc.returncode != 0:
        raise claude_bridge.ClaudeError(f"Bağlanamadı: {(proc.stderr or proc.stdout).strip()[-300:]}")
    install_skill()
    return "Bağlandı ve skill kuruldu. Yeni açacağın Claude Code oturumlarında hazır."
