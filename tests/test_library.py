import json
from pathlib import Path

import numpy as np

from sound_workshop import library


def test_library_saves_lists_exports_and_deletes(tmp_path):
    lib = library.Library(tmp_path / "lib")
    x = np.sin(np.linspace(0, 100, 4410))
    item = lib.add("sfx", {"name": "Coin Pickup!", "kind": "set", "gain": 0.7, "layers": []},
                   [x, x * 0.5], request="coin sound", group="game")
    assert item["name"] == "coin_pickup" and len(item["files"]) == 2
    assert [i["id"] for i in library.Library(tmp_path / "lib").items()] == [item["id"]]
    lib.update(item, {"name": "coin", "kind": "set", "gain": 0.7, "layers": []}, [x])
    assert len(lib.get(item["id"])["files"]) == 1

    out = tmp_path / "game" / "sfx"
    manifest = lib.export([lib.get(item["id"])], out, "wav")
    assert (out / "coin.wav").is_file()
    assert json.loads(manifest.read_text())["coin"] == {"files": ["coin.wav"], "kind": "set", "gain": 0.7}

    lib.delete(item["id"])
    assert lib.items() == []


def test_names_are_folded_to_ascii():
    assert library.slug("Kapı Gıcırtısı") == "kapi_gicirtisi"
    assert library.slug("Tür öffnen, groß") == "tur_offnen_gross"
    assert library.slug("!!!") == "sound"


def test_request_folder_is_not_listed_as_a_sound(tmp_path):
    from sound_workshop.inbox import Inbox
    lib = library.Library(tmp_path)
    Inbox(tmp_path).add("a request")
    assert lib.items() == []


def test_ids_cannot_reach_outside_the_library(tmp_path):
    import pytest
    lib = library.Library(tmp_path / "lib")
    outside = tmp_path / "elsewhere"
    outside.mkdir()
    (outside / "item.json").write_text(json.dumps({"id": "elsewhere", "name": "x", "type": "sfx", "files": []}))
    (outside / "keep.wav").write_text("not ours")
    for bad in ("../elsewhere", str(outside), "..", "a/b", "", ".", "x" * 80, None):
        assert lib.get(bad) is None
        lib.delete(bad)
    assert (outside / "keep.wav").exists()
    # an item.json whose id is not its folder name is not trusted either
    (lib.root / "real").mkdir()
    (lib.root / "real" / "item.json").write_text(json.dumps({"id": "../elsewhere", "name": "x", "type": "sfx"}))
    assert lib.get("real") is None and lib.items() == []


def test_export_only_copies_library_audio_and_never_clobbers_foreign_files(tmp_path):
    import pytest
    lib = library.Library(tmp_path / "lib")
    x = np.sin(np.linspace(0, 100, 4410))
    item = lib.add("sfx", {"name": "coin", "layers": []}, [x])
    out = tmp_path / "game"
    out.mkdir()
    (out / "coin.wav").write_text("the user's own file")
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    assert (out / "coin.wav").read_text() == "the user's own file"
    (out / "coin.wav").unlink()
    lib.export([item], out)
    lib.export([item], out)  # replacing our own earlier export is fine
    (out / "manifest.json").write_text("[1, 2]")  # a manifest that is not ours is refused, not rewritten
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    assert (out / "manifest.json").read_text() == "[1, 2]"
    (out / "manifest.json").unlink()
    secret = tmp_path / "secret.wav"
    secret.write_text("x")
    with pytest.raises(RuntimeError):
        lib.export([{**item, "name": "leak", "files": [str(secret)]}], tmp_path / "other")


def _sound(lib, name="coin"):
    x = np.sin(np.linspace(0, 100, 4410))
    return lib.add("sfx", {"name": name, "layers": []}, [x])


def test_a_tampered_item_cannot_name_its_way_out_or_point_at_other_files(tmp_path):
    lib = library.Library(tmp_path / "lib")
    item = _sound(lib)
    outside = tmp_path / "private.wav"
    outside.write_text("not library audio")
    path = lib.root / item["id"] / "item.json"
    data = json.loads(path.read_text())
    data.update(name="../../escaped", files=[str(outside), *data["files"], "relative.wav"], recipe="nope")
    path.write_text(json.dumps(data))
    loaded = lib.get(item["id"])
    assert loaded["name"] == "escaped" and loaded["files"] == item["files"] and loaded["recipe"] == {}
    out = tmp_path / "game" / "audio"
    lib.export([loaded], out)
    assert sorted(p.name for p in out.iterdir()) == ["escaped.wav", "manifest.json"]
    assert not (tmp_path / "escaped.wav").exists()


def test_export_does_not_write_through_symlinks(tmp_path):
    import pytest
    lib = library.Library(tmp_path / "lib")
    item = _sound(lib)
    victim = tmp_path / "victim.txt"
    victim.write_text("keep me")
    out = tmp_path / "game"
    out.mkdir()
    (out / "coin.wav").symlink_to(victim)          # a link nobody listed: refuse
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    (out / "coin.wav").unlink()
    (out / "manifest.json").symlink_to(victim)     # a linked manifest is never ours
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    (out / "manifest.json").unlink()
    (out / "manifest.json").write_text(json.dumps({"coin": {"files": ["coin.wav"], "kind": "one-shot"}}))
    (out / "coin.wav").symlink_to(victim)          # listed, but a link: replace the link, not its target
    lib.export([item], out)
    assert victim.read_text() == "keep me" and not (out / "coin.wav").is_symlink()


def test_a_refused_export_leaves_nothing_behind_and_can_be_retried(tmp_path):
    import pytest
    lib = library.Library(tmp_path / "lib")
    first, second = _sound(lib, "alpha"), _sound(lib, "beta")
    out = tmp_path / "game"
    out.mkdir()
    (out / "beta.wav").write_text("the user's own file")
    with pytest.raises(RuntimeError):
        lib.export([first, second], out)
    assert sorted(p.name for p in out.iterdir()) == ["beta.wav"]   # alpha was not left half-exported
    (out / "beta.wav").unlink()
    lib.export([first, second], out)
    assert sorted(p.name for p in out.iterdir()) == ["alpha.wav", "beta.wav", "manifest.json"]


def test_a_foreign_manifest_is_left_alone(tmp_path):
    import pytest
    lib = library.Library(tmp_path / "lib")
    item = _sound(lib)
    out = tmp_path / "webapp"
    out.mkdir()
    foreign = json.dumps({"name": "My PWA", "manifest_version": 3, "icons": []})
    (out / "manifest.json").write_text(foreign)
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    assert (out / "manifest.json").read_text() == foreign and not (out / "coin.wav").exists()


def test_a_library_still_plays_after_its_folder_moves(tmp_path):
    lib = library.Library(tmp_path / "old")
    item = _sound(lib)
    (tmp_path / "old").rename(tmp_path / "new")          # the project was renamed or copied
    moved = library.Library(tmp_path / "new").get(item["id"])
    assert len(moved["files"]) == 1 and Path(moved["files"][0]).is_file()
    assert str(tmp_path / "new") in moved["files"][0]
