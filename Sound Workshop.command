#!/bin/zsh
# Double-click to open Sound Workshop.
cd "$(dirname "$0")" || exit 1
exec .venv/bin/python -m sound_workshop
