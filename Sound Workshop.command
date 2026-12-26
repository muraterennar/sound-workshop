#!/bin/zsh
# Double-click to open Sound Workshop.
cd "$(dirname "$0")" || exit 1
if [ ! -d "Sound Workshop.app" ]; then
  # First run: build the app bundle, so macOS shows the name and icon instead of "Python".
  .venv/bin/python scripts/build_macos_app.py || exec .venv/bin/python -m sound_workshop
fi
exec open "Sound Workshop.app"
