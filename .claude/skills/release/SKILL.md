---
name: release
description: Cut a new version of Sound Workshop — bump the version, update the changelog, tag and publish a GitHub release. Use when asked to release, publish, tag, or when a batch of changes is finished and should be shipped. Also use to decide what the next version number should be.
---

# Releasing

The version lives in two files that a test keeps equal
(`tests/test_setup.py::test_version_is_consistent`):

- `sound_workshop/__init__.py` → `__version__`
- `pyproject.toml` → `[project] version`

`CHANGELOG.md` must have a `## <version>` heading for it.

## Choosing the number

Semantic versioning, read from the point of view of someone with a library full
of sounds and a session using the MCP tools:

- **Patch** (0.1.0 → 0.1.1): fixes; nothing a recipe or a tool call relies on
  changed.
- **Minor** (0.1.0 → 0.2.0): new recipe fields, tools, tabs. Old recipes render
  the same; old tool calls still work.
- **Major**: an existing recipe renders differently, a tool or parameter was
  removed or renamed, or the library layout changed. While the version is 0.x,
  put these in a minor release and say so at the top of its changelog entry.

## Steps

1. `git status` clean, on `main`, and `.venv/bin/python -m pytest` passes.
   `.venv/bin/python scripts/mcp_smoke.py` and
   `.venv/bin/python scripts/i18n_keys.py` pass.
2. Move the "Unreleased" entries in `CHANGELOG.md` under
   `## <version> — <YYYY-MM-DD>`, written for users (what they can now do, what
   behaves differently), not as a commit list. Leave an empty "Unreleased".
3. Set the version in both files; run the tests again.
4. Commit `Release <version>`, then `git tag v<version>`.
5. Pushing and publishing are visible to everyone: show the user the changelog
   entry and get a yes before `git push origin main --tags` and
   `gh release create v<version> --title "v<version>" --notes "<the changelog entry>"`.
6. If `skills/sound-workshop/` changed in this release, remind the user that the
   installed skill is updated from the window's Connect tab.

## Before anything is pushed

`library/` holds the user's own sounds and is git-ignored — check it is not
staged. Check no absolute home paths, tokens or screenshots of the Connect tab are in
the diff: `git diff --cached | grep -n "/Users/"` should print nothing.
