"""Everything needed to connect the MCP server to an MCP client.

Any client works with the JSON block from `json_config`. Claude Code gets a
one-click path (`connect`) and a skill, because it has a CLI to register servers.
"""
from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

from .i18n import N_, tr

NAME = "sound-workshop"
ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "mcp_server.py"
CLAUDE_CONFIG = Path.home() / ".claude.json"
SKILL = Path.home() / ".claude" / "skills" / NAME / "SKILL.md"
SKILL_SOURCE = ROOT / "skills" / NAME


class SetupError(RuntimeError):
    pass


def find_claude() -> str | None:
    """Path of the Claude Code CLI, if it is installed. It is optional."""
    found = shutil.which("claude")
    if found:
        return found
    for cand in (Path.home() / ".local/bin/claude", Path("/opt/homebrew/bin/claude"),
                 Path("/usr/local/bin/claude")):
        if cand.is_file() and os.access(cand, os.X_OK):
            return str(cand)
    return None
# (tool, what it does) - English source, translated where shown
TOOLS = [
    ("recipe_reference", N_("Reads the recipe format (effect, music, voice, code)")),
    ("make_sound", N_("Makes an effect, an ambience loop or music")),
    ("make_voice", N_("Reads lines aloud with the Mac's voices")),
    ("make_sound_from_code", N_("Makes a sound from Python code when a recipe is not enough")),
    ("update_sound", N_("Re-renders an existing sound in place")),
    ("list_sounds / get_sound", N_("Searches the library, fetches a recipe")),
    ("list_voices", N_("Lists the installed speech voices")),
    ("play_sound / stop_playback", N_("Plays a sound on the speakers / stops it")),
    ("export_sounds", N_("Copies sounds into a game folder and writes the manifest")),
    ("delete_sound", N_("Deletes a sound from the library")),
    ("import_voice_take", N_("Brings a WAV made elsewhere into the library")),
    ("wait_for_request / finish_request", N_("Picks up requests you send from this window")),
    ("open_app", N_("Opens this window")),
]


def server_command() -> list[str]:
    return [sys.executable, str(SCRIPT)]


def add_command() -> str:
    """The command to paste into a terminal to connect Claude Code."""
    return f"claude mcp add --scope user {NAME} -- " + " ".join(shlex.quote(p) for p in server_command())


def json_config() -> str:
    """The block to add to the config file of clients such as Claude Desktop or Cursor."""
    cmd = server_command()
    return json.dumps({"mcpServers": {NAME: {"command": cmd[0], "args": cmd[1:]}}}, indent=2,
                      ensure_ascii=False)


def status(config: Path = CLAUDE_CONFIG) -> tuple[str, str]:
    """('connected' | 'stale' | 'missing', message). Reads Claude Code's config file."""
    try:
        entry = (json.loads(config.read_text(encoding="utf-8")).get("mcpServers") or {}).get(NAME)
    except (OSError, json.JSONDecodeError):
        entry = None
    if not entry:
        return "missing", tr("Not connected to Claude Code.")
    current = [entry.get("command", ""), *(entry.get("args") or [])]
    if current != server_command():
        return "stale", tr("Connected, but pointing at an old path (the folder may have moved). Reconnect.")
    return "connected", tr("Connected to Claude Code: available in all your sessions.")


def skill_status(installed: Path = SKILL) -> tuple[str, str]:
    """('installed' | 'outdated' | 'missing', message). Compares the installed skill with the project's."""
    source = SKILL_SOURCE / "SKILL.md"
    if not installed.is_file():
        return "missing", tr("The skill is not installed.")
    if source.is_file() and installed.read_text(encoding="utf-8") != source.read_text(encoding="utf-8"):
        return "outdated", tr("The skill is installed but differs from this version. Install it again.")
    return "installed", tr("Skill installed: {path}", path=installed)


def install_skill(installed: Path = SKILL) -> str:
    """Copy the project's skill folder into ~/.claude/skills."""
    if not (SKILL_SOURCE / "SKILL.md").is_file():
        raise SetupError(tr("Skill source not found: {path}", path=SKILL_SOURCE))
    try:
        shutil.copytree(SKILL_SOURCE, installed.parent, dirs_exist_ok=True)
    except OSError as e:
        raise SetupError(tr("Could not install the skill: {error}", error=e))
    return tr("Skill installed. It is ready in new Claude Code sessions.")


def connect() -> str:
    """Register the server at user scope, replacing an existing entry."""
    claude = find_claude()
    if not claude:
        raise SetupError(tr("The `claude` command was not found. For other clients, copy the settings below."))
    try:
        if status()[0] != "missing":
            subprocess.run([claude, "mcp", "remove", NAME, "-s", "user"], capture_output=True,
                           text=True, timeout=60)
        proc = subprocess.run([claude, "mcp", "add", "--scope", "user", NAME, "--", *server_command()],
                              capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise SetupError(tr("Could not connect: {error}", error=e))
    if proc.returncode != 0:
        raise SetupError(tr("Could not connect: {error}",
                                           error=(proc.stderr or proc.stdout).strip()[-300:]))
    install_skill()
    return tr("Connected and skill installed. Ready in new Claude Code sessions.")
