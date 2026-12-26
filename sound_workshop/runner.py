"""Optionally launch a command-line assistant to handle one request right away.

This is a convenience on top of the queue in inbox.py. The assistant that is
launched connects to the Sound Workshop MCP server through its own
configuration, does the work with the MCP tools and reports back with
`finish_request`. Nothing here is tied to one vendor: Claude Code is offered
when it is installed, and any other tool can be used through a command template.
"""
from __future__ import annotations

import os
import shlex
import subprocess

from . import mcp_setup, procs
from .inbox import FAILED, WORKING, Inbox, prompt_for
from .i18n import tr

TIMEOUT = 900


def claude_command(read_project: bool = False) -> list[str] | None:
    """Claude Code for one request. It may use this server's tools and nothing else,
    plus read-only file tools when the request is about a game project."""
    claude = mcp_setup.find_claude()
    tools = f"mcp__{mcp_setup.NAME}__*,Skill" + (",Read,Glob,Grep" if read_project else "")
    # {prompt} comes before the tool list: --allowedTools takes every argument after it.
    return [claude, "-p", "{prompt}", "--allowedTools", tools] if claude else None


def build_command(template: str | list[str], prompt: str) -> list[str]:
    """Fill {prompt} into a command. No shell is involved, so the prompt cannot inject anything."""
    parts = shlex.split(template) if isinstance(template, str) else list(template)
    if not parts:
        raise mcp_setup.SetupError(tr("Enter the command that starts your assistant."))
    if not any("{prompt}" in p for p in parts):
        parts.append("{prompt}")
    return [p.replace("{prompt}", prompt) for p in parts]


def run(template: str | list[str], request: dict, inbox: Inbox, timeout: float = TIMEOUT) -> dict:
    """Run the assistant for one request and return the request's final state."""
    command = build_command(template, prompt_for(request))
    folder = request.get("folder") or None  # a project pass runs inside the project
    try:
        proc = procs.run(command, timeout, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                         cwd=folder if folder and os.path.isdir(folder) else None)
        problem = (proc.stderr or proc.stdout or "").strip()[-300:] if proc.returncode else ""
    except subprocess.TimeoutExpired:
        problem = tr("The assistant did not finish within {n} minutes.", n=int(timeout // 60))
    except OSError as e:
        problem = tr("Could not start the assistant: {error}", error=e)
    if procs.cancelled():
        problem = tr("Cancelled: Sound Workshop was closed while the assistant was working.")
    final = inbox.get(request["id"]) or request
    # It ended without calling finish_request - but only fail the request if it is still
    # our claim; if it went stale and someone else took it, their result stands.
    if final.get("status") == WORKING and final.get("claim") == request.get("claim"):
        note = problem or tr("The assistant finished without reporting back. Check that it has the "
                             "sound-workshop MCP server connected.")
        final = inbox.finish(request["id"], note=note, failed=True)
    return final
