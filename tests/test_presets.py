import numpy as np
import pytest

from sound_workshop import engine, presets


@pytest.mark.parametrize("category", list(presets.CATEGORIES))
def test_every_effect_preset_renders_in_every_style(category):
    for style in ["", *presets.STYLES]:
        x = engine.render(presets.sfx(category, style, seed=1))
        assert np.all(np.isfinite(x)) and len(x) > 500


def test_presets_vary_with_the_seed_and_honour_length_and_kind():
    assert presets.sfx("jump", seed=1) != presets.sfx("jump", seed=2)
    assert presets.sfx("jump", seed=1) == presets.sfx("jump", seed=1)
    x = engine.render(presets.sfx("jump", duration=1.0, kind="loop", seed=3))
    assert presets.sfx("jump", kind="loop")["kind"] == "loop" and 0.6 < len(x) / engine.SR < 1.1


@pytest.mark.parametrize("mood", list(presets.MOODS))
def test_every_mood_makes_music_of_the_requested_length(mood):
    recipe = presets.music(mood, bars=2, bpm=120, seed=4)
    assert abs(len(engine.render(recipe)) / engine.SR - 4.0) < 0.01  # 2 bars of 4 beats at 120 bpm


def test_scene_gives_each_speaker_a_voice_or_a_pitch():
    story = presets.scene("Ann: hi\n\nBob: hello\nAnn: bye\nno speaker", ["V1", "V2"], "radio")
    lines = story["lines"]
    assert [l["speaker"] for l in lines] == ["Ann", "Bob", "Ann", ""]
    assert lines[0]["voice"] == lines[2]["voice"] == "V1" and lines[1]["voice"] == "V2"
    assert (lines[3]["voice"], lines[3]["pitch"]) != (lines[0]["voice"], lines[0]["pitch"])
    assert all(l["effect"] == "radio" for l in lines)
    assert presets.scene("", ["V"])["lines"] == []


def test_scene_reads_an_emotion_written_after_the_speaker_in_any_supported_word():
    story = presets.scene("Ann (angry): go\nBob (Kızgın): git\nCy: hm\nDi (whisper): shh\nEd (made up): eh", ["V"],
                          emotion="sad", emotion_names={"Kızgın": "angry"})
    assert [(l["speaker"], l["emotion"]) for l in story["lines"]] == [
        ("Ann", "angry"), ("Bob", "angry"), ("Cy", "sad"), ("Di", "whisper"), ("Ed", "sad")]
    assert all(l["intensity"] == 0.6 for l in story["lines"]) and story["lines"][0]["text"] == "go"
