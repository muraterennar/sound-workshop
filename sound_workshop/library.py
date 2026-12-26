"""The on-disk library of generated sounds, and export into a game folder.

Each sound has its own folder: item.json (recipe, request, type) plus WAV files.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import time
import uuid
from pathlib import Path

import numpy as np

from . import engine
from .i18n import tr

# file names are ASCII: fold the Turkish and German letters people will type
_FOLD = str.maketrans({**dict(zip("çğıöşüÇĞİÖŞÜäÄ", "cgiosuCGIOSUaA")), "ß": "ss"})
# The library defaults to the project's own library/ folder (git-ignored); set
# SOUND_WORKSHOP_LIBRARY to keep it somewhere else.
DEFAULT_ROOT = Path(os.environ.get("SOUND_WORKSHOP_LIBRARY")
                    or Path(__file__).resolve().parent.parent / "library")


_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{0,63}")


def slug(name: str, fallback: str = "sound") -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(name).translate(_FOLD).lower()).strip("_")
    return s[:48] or fallback


class Library:
    def __init__(self, root: str | Path = DEFAULT_ROOT):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    # ---------------------------------------------------------- reading
    def get(self, item_id: str) -> dict | None:
        # Ids come from MCP callers: only a plain folder name may reach the filesystem.
        if not isinstance(item_id, str) or not _ID.fullmatch(item_id):
            return None
        path = self.root / item_id / "item.json"
        try:
            item = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(item, dict) or item.get("id") != item_id:
            return None  # the folder name is the id; anything else is not one of ours
        # A library folder can be copied from elsewhere, so the fields that reach the
        # filesystem are re-derived here instead of believed: the name becomes a plain
        # file stem and only audio that really lives in this sound's folder is kept.
        folder = path.parent.resolve()
        item["name"] = slug(item.get("name") or item_id)
        item["type"] = item.get("type") if item.get("type") in ("sfx", "music", "voice", "code") else "sfx"
        # Only the file names are taken from the record; the folder is this sound's own.
        # That keeps a tampered item from pointing elsewhere, and it keeps a library
        # working after the project (and so every stored absolute path) has moved.
        files = item.get("files") if isinstance(item.get("files"), list) else []
        names = [Path(f).name for f in files if isinstance(f, str) and f.endswith(".wav")]
        item["files"] = [str(folder / n) for n in names
                         if (folder / n).is_file() and not (folder / n).is_symlink()]
        if not isinstance(item.get("recipe"), dict):
            item["recipe"] = {}
        return item

    def items(self) -> list[dict]:
        found = [self.get(p.name) for p in self.root.iterdir() if p.is_dir()]
        return sorted((i for i in found if i), key=lambda i: i.get("created", 0), reverse=True)

    # ---------------------------------------------------------- writing
    def _write(self, item: dict, audios: list[np.ndarray]) -> dict:
        folder = self.root / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.wav"):
            old.unlink()
        item["rev"] = item.get("rev", 0) + 1  # a new file name, so players do not serve a cached take
        item["files"] = [str(engine.write_wav(folder / f"take{item['rev']}_{n}.wav", a))
                         for n, a in enumerate(audios, start=1)]
        item["duration"] = round(len(audios[0]) / engine.SR, 3) if audios else 0
        (folder / "item.json").write_text(json.dumps(item, ensure_ascii=False, indent=1),
                                          encoding="utf-8")
        return item

    def add(self, kind_of: str, recipe: dict, audios: list[np.ndarray], *, request: str = "",
            group: str = "", extra: dict | None = None) -> dict:
        item = {
            "id": time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:6],
            "type": kind_of,  # sfx | music | voice | code
            "name": slug(recipe.get("name") or recipe.get("title") or kind_of),
            "description": str(recipe.get("description") or recipe.get("title") or ""),
            "recipe": recipe, "request": request, "group": group,
            "created": time.time(), **(extra or {}),
        }
        return self._write(item, audios)

    def update(self, item: dict, recipe: dict, audios: list[np.ndarray]) -> dict:
        item["recipe"] = recipe
        item["name"] = slug(recipe.get("name") or recipe.get("title") or item["name"])
        item["description"] = str(recipe.get("description") or recipe.get("title")
                                  or item.get("description", ""))
        return self._write(item, audios)

    def delete(self, item_id: str) -> None:
        if self.get(item_id) is None:  # also rejects anything that is not a plain id
            return
        folder = self.root / item_id
        if folder.parent == self.root:
            shutil.rmtree(folder)

    # ----------------------------------------------------------- export
    def export(self, items: list[dict], dest: str | Path, fmt: str = "wav") -> Path:
        """Copy sounds into a game folder and write manifest.json next to them.

        The manifest is merged into an existing one and has the shape
        {id: {files: [...], kind, gain}}.

        Only audio that belongs to the library is copied, and a file that already
        exists in the folder is replaced only if an earlier export created it.
        """
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        dest = dest.resolve()
        manifest_path = dest / "manifest.json"
        manifest = _read_manifest(manifest_path)
        ours = {f for entry in manifest.values() for f in entry["files"]}

        # Plan everything and check it before a single file is written, so a
        # refusal leaves the folder exactly as it was.
        root = self.root.resolve()
        used: set[str] = set()
        plan = []  # (name, item, [(source, target), ...])
        for item in items:
            base = slug(item["name"])  # a plain file stem: it can never leave the folder
            name, n = base, 2
            while name in used:
                name, n = f"{base}_{n}", n + 1
            used.add(name)
            sources = item.get("files") or []
            pairs = []
            for i, src in enumerate(sources, start=1):
                target = dest / f"{name if len(sources) == 1 else f'{name}_{i}'}.{fmt}"
                source = Path(src).resolve()
                if source.suffix != ".wav" or root not in source.parents or target.parent != dest:
                    raise RuntimeError(tr("Not exported: {file} is not part of the library.", file=source.name))
                if (target.exists() or target.is_symlink()) and target.name not in ours:
                    raise RuntimeError(tr("Not exported: {file} already exists there and was not made by "
                                          "Sound Workshop. Move it or choose another folder.", file=target.name))
                pairs.append((source, target))
            plan.append((name, item, pairs))

        written: list[Path] = []
        try:
            for name, item, pairs in plan:
                for source, target in pairs:
                    if target.is_symlink():
                        target.unlink()  # never write through a link to somewhere else
                    fresh = not target.exists()
                    if fmt == "wav":
                        shutil.copyfile(source, target)
                    else:
                        _convert(str(source), target)
                    if fresh:
                        written.append(target)
                recipe = item.get("recipe") or {}
                kind = recipe.get("kind") or ("loop" if item["type"] == "music" else "one-shot")
                gain = recipe.get("gain")
                manifest[name] = {"files": [t.name for _, t in pairs], "kind": "set" if len(pairs) > 1 else kind,
                                  "gain": round(float(gain), 2) if isinstance(gain, (int, float)) else 0.8}
            manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        except BaseException:
            for path in written:  # a half-finished export would block the retry
                path.unlink(missing_ok=True)
            raise
        return manifest_path


def _read_manifest(path: Path) -> dict:
    """An existing Sound Workshop manifest, or {} when there is none.

    Other tools also call their file manifest.json (web apps, browser
    extensions). One that does not have our shape is left alone: we refuse
    rather than rewrite somebody else's file.
    """
    if not path.exists() and not path.is_symlink():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        ok = (not path.is_symlink() and isinstance(data, dict) and all(
            isinstance(v, dict) and isinstance(v.get("files"), list) and all(isinstance(f, str) for f in v["files"])
            and "kind" in v for v in data.values()))
    except (OSError, ValueError):
        ok = False
    if not ok:
        raise RuntimeError(tr("Not exported: the manifest.json in that folder was not made by Sound Workshop. "
                              "Choose another folder."))
    return data


def _convert(src: str, target: Path) -> None:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    # Unity and Godot want OGG as Vorbis. Not every ffmpeg build has libvorbis;
    # without it we fall back to ffmpeg's own Vorbis encoder (stereo only).
    codecs = {"ogg": [["-codec:a", "libvorbis", "-q:a", "5"],
                      ["-ac", "2", "-codec:a", "vorbis", "-strict", "-2", "-q:a", "5"]],
              "mp3": [["-codec:a", "libmp3lame", "-q:a", "3"]]}
    error = ""
    for args in codecs.get(target.suffix[1:], [[]]):
        try:
            proc = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", src, *args, str(target)],
                                  capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(tr("ffmpeg failed: {error}", error=e)) from e
        if proc.returncode == 0:
            return
        error = proc.stderr.strip()[-200:]
    target.unlink(missing_ok=True)
    raise RuntimeError(tr("Conversion to {format} failed: {error}", format=target.suffix[1:], error=error))
