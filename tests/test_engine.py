import numpy as np
import pytest

from sound_workshop import engine
from sound_workshop.engine import SR

COIN = {
    "name": "coin", "kind": "one-shot",
    "layers": [
        {"wave": "square", "freq": 988, "duration": 0.08, "decay": 0.05, "sustain": 0.5, "release": 0.02},
        {"wave": "square", "freq": 1319, "start": 0.07, "duration": 0.3, "decay": 0.25, "sustain": 0,
         "release": 0.03},
    ],
}
MUSIC = {
    "type": "music", "bpm": 120, "kind": "loop",
    "tracks": [
        {"name": "lead", "instrument": {"wave": "square", "release": 0.3}, "notes": "C4:1 E4:1 [C4 G4]:2"},
        {"name": "drums", "type": "drums", "patterns": {"kick": "x---x---", "hat": "x-x-x-x-"}},
    ],
    "effects": {"reverb": 0.3},
}


def test_sfx_has_expected_length_and_level():
    x = engine.render(COIN)
    assert 0.3 < len(x) / SR <= 0.37  # the silent tail is trimmed
    assert 0.5 < np.max(np.abs(x)) <= 1.0


def test_short_percussive_layer_with_default_envelope_is_audible():
    x = engine.render({"layers": [{"wave": "sine", "freq": 880, "duration": 0.1, "sustain": 0}]})
    assert len(x) / SR > 0.05


def test_same_seed_same_sound_other_seed_differs():
    r = {"layers": [{"wave": "noise", "duration": 0.2}]}
    assert np.array_equal(engine.render(r, 3), engine.render(r, 3))
    assert not np.array_equal(engine.render(r, 3), engine.render(r, 4))


def test_transpose_raises_pitch_an_octave():
    def dominant(x):
        return np.argmax(np.abs(np.fft.rfft(x))) * SR / len(x)
    r = {"layers": [{"wave": "sine", "freq": 220, "duration": 0.5, "sustain": 1}]}
    assert abs(dominant(engine.render(r)) - 220) < 5
    assert abs(dominant(engine.render({**r, "transpose": 12})) - 440) < 5


def test_time_scale_stretches_duration():
    assert abs(len(engine.render({**COIN, "time_scale": 2})) / len(engine.render(COIN)) - 2) < 0.1


def test_loop_joins_without_a_jump():
    r = {"kind": "loop", "layers": [{"wave": "brown", "duration": 3, "attack": 0, "sustain": 1,
                                     "release": 0, "decay": 0, "filter": "lowpass", "cutoff": 400}]}
    x = engine.render(r)
    typical = np.percentile(np.abs(np.diff(x)), 99)
    assert abs(x[0] - x[-1]) < typical * 3


def test_every_wave_and_filter_renders():
    for w in engine.WAVES:
        for f in ("none", "lowpass", "highpass", "bandpass"):
            x = engine.render({"layers": [{"wave": w, "freq": 300, "duration": 0.1, "filter": f,
                                           "cutoff": 800, "cutoff_end": 3000}]})
            assert np.all(np.isfinite(x)) and np.max(np.abs(x)) > 0.1


def test_effects_stay_finite_and_extend_the_tail():
    fx = {"distortion": 0.5, "bitcrush": 0.5, "delay_time": 0.1, "delay_mix": 0.4, "reverb": 0.5}
    dry, wet = engine.render(COIN), engine.render({**COIN, "effects": fx})
    assert np.all(np.isfinite(wet)) and len(wet) > len(dry)


def test_parse_notes():
    notes = engine.parse_notes("A4:0.5 - [C4 E4]:2 F#3")
    assert [b for _, b in notes] == [0.5, 1.0, 2.0, 1.0]
    assert abs(notes[0][0][0] - 440) < 0.01 and notes[1][0] == [] and len(notes[2][0]) == 2
    assert abs(engine.note_to_freq("Bb3") - 233.08) < 0.1


def test_music_loop_is_exactly_its_bars():
    x = engine.render(MUSIC)
    assert abs(len(x) - 4 * 0.5 * SR) <= 1  # 4 beats at 120 bpm
    assert np.max(np.abs(x)) > 0.3


def test_vary_is_deterministic_and_keeps_the_original():
    a, b = engine.vary(COIN, 7), engine.vary(COIN, 7)
    assert a == b and a != COIN and COIN["layers"][0]["freq"] == 988


@pytest.mark.parametrize("bad", [{}, {"layers": []}, {"layers": [{"wave": "kazoo"}]},
                                 {"layers": [{"wave": "sine", "volume": 0}]},
                                 {"tracks": [{"notes": "H9"}]}, "nope"])
def test_broken_recipes_raise(bad):
    with pytest.raises(engine.RecipeError):
        engine.render(bad)


def test_wav_roundtrip(tmp_path):
    x = engine.render(COIN)
    y = engine.read_wav(engine.write_wav(tmp_path / "a" / "coin.wav", x))
    assert len(y) == len(x) and np.max(np.abs(x - y)) < 1e-3


def _partials(x, count):
    spectrum = np.abs(np.fft.rfft(x * np.hanning(len(x))))
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    found = []
    for _ in range(count):
        i = int(np.argmax(spectrum))
        found.append(freqs[i])
        spectrum[max(0, i - 60):i + 60] = 0
    return sorted(found)


def test_modal_rings_at_the_materials_partials_and_metal_outlasts_wood():
    metal = engine.render({"layers": [{"wave": "modal", "material": "metal", "freq": 400, "duration": 3}]})
    wood = engine.render({"layers": [{"wave": "modal", "material": "wood", "freq": 400, "duration": 3}]})
    low, second = _partials(metal, 2)
    assert abs(low - 400) < 8 and abs(second / low - 2.76) < 0.05  # inharmonic, like a real bar
    assert len(metal) > 5 * len(wood)
    longer = engine.render({"layers": [{"wave": "modal", "material": "wood", "freq": 400, "ring": 1.0,
                                        "duration": 3}]})
    assert len(longer) > 3 * len(wood)


def test_pluck_is_pitched_and_dies_away():
    x = engine.render({"layers": [{"wave": "pluck", "freq": 220, "ring": 1.0, "duration": 2}]})
    spectrum = np.abs(np.fft.rfft(x))
    peak = np.argmax(spectrum) * SR / len(x)
    assert min(abs(peak - 220 * k) for k in (1, 2, 3, 4)) < 6  # a harmonic of the string
    third = len(x) // 3
    assert np.sqrt(np.mean(x[:third] ** 2)) > 4 * np.sqrt(np.mean(x[-third:] ** 2))


def test_grains_get_denser_with_density_and_stay_near_their_frequency():
    def energy(density):
        x = engine.render({"layers": [{"wave": "grains", "freq": 3000, "spread": 1, "density": density,
                                       "grain_ms": 5, "duration": 2, "sustain": 1}]}, seed=1)
        return np.sqrt(np.mean(x ** 2)), x
    sparse, _ = energy(10)
    dense, x = energy(600)
    assert dense > 2 * sparse
    spectrum = np.abs(np.fft.rfft(x)) ** 2
    freqs = np.fft.rfftfreq(len(x), 1 / SR)
    assert spectrum[(freqs > 1500) & (freqs < 6000)].sum() > 0.8 * spectrum.sum()


def test_models_work_as_music_instruments_and_reject_unknown_materials():
    x = engine.render({"type": "music", "bpm": 120, "tracks": [
        {"name": "harp", "instrument": {"wave": "pluck", "ring": 1.0}, "notes": "E3:1 G3:1 B3:2"},
        {"name": "chime", "instrument": {"wave": "modal", "material": "bell"}, "notes": "E5:2 B5:2"}]})
    assert abs(len(x) / SR - 2.0) < 0.01
    with pytest.raises(engine.RecipeError):
        engine.render({"layers": [{"wave": "modal", "material": "cheese", "duration": 1}]})


def test_empty_music_tracks_give_a_recipe_error_not_a_crash():
    with pytest.raises(engine.RecipeError):
        engine.render({"tracks": [{"notes": ""}]})
    with pytest.raises(engine.RecipeError):
        engine.render({"tracks": [{"name": "a", "notes": "C4"}] * (engine.MAX_TRACKS + 1)})
    x = engine.render({"type": "music", "bpm": 120, "beats": -8, "tracks": [{"notes": "C4:2"}]})
    assert abs(len(x) / SR - 1.0) < 0.01  # a nonsense length falls back to the tracks'


def test_recipes_cannot_ask_for_unbounded_work():
    layer = {"wave": "sine", "duration": 0.01}
    engine.render({"layers": [layer] * engine.MAX_LAYERS})
    with pytest.raises(engine.RecipeError):
        engine.render({"layers": [layer] * (engine.MAX_LAYERS + 1)})
    with pytest.raises(engine.RecipeError):
        engine.render({"tracks": [{"notes": " ".join(["C4:0.01"] * (engine.MAX_EVENTS + 1))}]})
