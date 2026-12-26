"""Üretilen seslerin diskteki kütüphanesi ve oyun klasörüne aktarımı.

Her ses kendi klasöründe durur: item.json (tarif, istek, tür) + WAV dosyaları.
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

_TR = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
# Kütüphane varsayılan olarak projenin içindeki library/ klasörüdür (git dışı);
# SES_ATOLYESI_LIBRARY ortam değişkeniyle başka bir yere alınabilir.
DEFAULT_ROOT = Path(os.environ.get("SES_ATOLYESI_LIBRARY")
                    or Path(__file__).resolve().parent.parent / "library")


def slug(name: str, fallback: str = "ses") -> str:
    s = re.sub(r"[^a-z0-9]+", "_", str(name).translate(_TR).lower()).strip("_")
    return s[:48] or fallback


class Library:
    def __init__(self, root: str | Path = DEFAULT_ROOT):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------ okuma
    def get(self, item_id: str) -> dict | None:
        path = self.root / item_id / "item.json"
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    def items(self) -> list[dict]:
        found = [self.get(p.name) for p in self.root.iterdir() if p.is_dir()]
        return sorted((i for i in found if i), key=lambda i: i.get("created", 0), reverse=True)

    # ------------------------------------------------------------ yazma
    def _write(self, item: dict, audios: list[np.ndarray]) -> dict:
        folder = self.root / item["id"]
        folder.mkdir(parents=True, exist_ok=True)
        for old in folder.glob("*.wav"):
            old.unlink()
        item["rev"] = item.get("rev", 0) + 1  # yeni dosya adı: oynatıcı eskiyi çalmasın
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
        folder = self.root / item_id
        if folder.parent == self.root and (folder / "item.json").is_file():
            shutil.rmtree(folder)

    # ---------------------------------------------------------- aktarım
    def export(self, items: list[dict], dest: str | Path, fmt: str = "wav") -> Path:
        """Sesleri oyun klasörüne kopyalar, yanına manifest.json yazar.

        Manifest biçimi soundbox-sound-pass skill'indekiyle aynıdır:
        {id: {files: [...], kind, gain}}. Var olan manifest'e eklenir.
        """
        dest = Path(dest)
        dest.mkdir(parents=True, exist_ok=True)
        manifest_path = dest / "manifest.json"
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            manifest = {}
        used: set[str] = set()
        for item in items:
            name, n = item["name"], 2
            while name in used:
                name, n = f"{item['name']}_{n}", n + 1
            used.add(name)
            files = []
            for i, src in enumerate(item.get("files") or [], start=1):
                stem = name if len(item["files"]) == 1 else f"{name}_{i}"
                target = dest / f"{stem}.{fmt}"
                if fmt == "wav":
                    shutil.copyfile(src, target)
                else:
                    _convert(src, target)
                files.append(target.name)
            recipe = item.get("recipe") or {}
            kind = recipe.get("kind") or ("loop" if item["type"] == "music" else "one-shot")
            if len(files) > 1:
                kind = "set"
            gain = recipe.get("gain")
            manifest[name] = {"files": files, "kind": kind,
                              "gain": round(float(gain), 2) if isinstance(gain, (int, float)) else 0.8}
        manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        return manifest_path


def _convert(src: str, target: Path) -> None:
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    # Unity ve Godot OGG'yi Vorbis olarak ister. Her ffmpeg'de libvorbis olmaz;
    # yoksa ffmpeg'in kendi Vorbis kodlayıcısı kullanılır (yalnızca stereo yazar).
    codecs = {"ogg": [["-codec:a", "libvorbis", "-q:a", "5"],
                      ["-ac", "2", "-codec:a", "vorbis", "-strict", "-2", "-q:a", "5"]],
              "mp3": [["-codec:a", "libmp3lame", "-q:a", "3"]]}
    error = ""
    for args in codecs.get(target.suffix[1:], [[]]):
        try:
            proc = subprocess.run([ffmpeg, "-y", "-loglevel", "error", "-i", src, *args, str(target)],
                                  capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.TimeoutExpired) as e:
            raise RuntimeError(f"ffmpeg çalışmadı: {e}") from e
        if proc.returncode == 0:
            return
        error = proc.stderr.strip()[-200:]
    target.unlink(missing_ok=True)
    raise RuntimeError(f"{target.suffix[1:]} dönüşümü başarısız: {error}")
