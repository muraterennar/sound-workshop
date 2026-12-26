---
name: add-mcp-tool
description: Add, rename or change a tool on the Ses Atölyesi MCP server (ses_atolyesi/mcp_server.py), or debug why another Claude session can't see or use one. Use whenever the request is to expose something to other sessions ("MCP'ye ekle", "başka oturumdan da yapabileyim", "add a tool"), when a tool returns an unhelpful error, or after changing a tool's parameters. A tool lives in four places (server, app's MCP tab, user-facing skill, smoke test) and the smoke script is how you prove it works over real stdio.
---

# Adding or changing an MCP tool

The server lets *another* Claude session design sounds: that Claude writes the
recipe and calls these tools. So a tool's docstring and its error messages are
prompts — they are all the calling model knows.

## Where a tool lives

1. `ses_atolyesi/mcp_server.py` — the tool itself.
2. `ses_atolyesi/mcp_setup.py` → `TOOLS` — the list shown in the app's MCP tab
   (Turkish, one line each, written for the person, not the model).
3. `skills/ses-atolyesi/SKILL.md` — the tools table and, if the tool changes how
   work should be done, the workflow.
4. `scripts/mcp_smoke.py` — one successful call, plus one failing call if the tool
   validates anything.

## Writing the tool

```python
@tool
def trim_sound(sound_id: str, start_s: float = 0.0, end_s: float = 0.0) -> dict:
    """Cut silence or unwanted audio from the ends of a library sound, in place.

    start_s / end_s: seconds to remove from the start / end. Returns the updated
    sound with a fresh analysis."""
```

- Use `@tool`, not `@server.tool()`. The wrapper turns `RecipeError`,
  `VoiceError`, `ValueError`, `RuntimeError` and `OSError` into `ToolError`, so
  the message reaches the caller. Without it the model only sees "Error executing
  tool" and cannot fix its own input.
- Type every parameter; the schema the client sees is generated from the
  signature. Use `dict[str, Any]` for recipes.
- Docstring: first line says what it does and when to reach for it; then each
  parameter with units and limits. Mention the neighbouring tool when there is
  one ("use update_sound to iterate instead of piling up near-duplicates").
- Raise `ValueError` with the fix in the message: `"Voices not installed: X. Call
  list_voices."`
- Return `_summary(item, audios)` for anything that makes or changes a sound: the
  caller cannot hear, and `analysis` (duration, brightness, level over time) is
  how it checks its own work.
- Reuse `engine`, `voice`, `freecode` and `Library`; the app uses the same
  functions and the library is shared, so the two must not drift.
- Never print to stdout — on stdio transport stdout *is* the protocol. Capture
  subprocess output.
- Anything destructive or outward-facing (delete, overwrite files outside the
  library, play audio) gets "Only when the user asks" in its docstring.

## Verify

```bash
.venv/bin/python scripts/mcp_smoke.py     # real stdio client, temp library, no audio played
.venv/bin/python -m pytest
```

Then, for a change in behaviour rather than plumbing, ask a fresh session to use
it and read what it did:

```bash
cd "$(mktemp -d)" && claude -p "…a request that needs the new tool…" --model sonnet \
  --no-session-persistence --allowedTools "mcp__ses-atolyesi__*,Skill" \
  --disallowedTools "mcp__ses-atolyesi__play_sound,mcp__ses-atolyesi__delete_sound,mcp__ses-atolyesi__open_app"
```

That run writes into the real library; delete what it made afterwards.

## After shipping

A running Claude session keeps the old server process. Tell the user to start a
new session (or `/mcp` → reconnect) to see the change. If `skills/ses-atolyesi/`
changed, the installed copy in `~/.claude/skills/` is now outdated: the app's MCP
tab shows this and offers "Skill'i kur".
