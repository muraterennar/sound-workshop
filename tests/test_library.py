import json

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
    (out / "manifest.json").write_text("[1, 2]")  # a foreign manifest of another shape does not crash us
    with pytest.raises(RuntimeError):
        lib.export([item], out)
    secret = tmp_path / "secret.wav"
    secret.write_text("x")
    with pytest.raises(RuntimeError):
        lib.export([{**item, "name": "leak", "files": [str(secret)]}], tmp_path / "other")
