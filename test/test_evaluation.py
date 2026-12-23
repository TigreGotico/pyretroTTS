"""The evaluation harness, on data with a known answer."""
import csv
import json
import math
import random
import struct
import sys
import wave
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent.parent))

from pyretrotts import DECtalkEngine, MacInTalkEngine, SAMEngine
from pyretrotts.modern import ModernTalkEngine
from tools.evaluation import acoustics, klatt_durations, listening, measure, tracks
from tools.evaluation.classifier import Classifier, wilson

FOLDER = Path(tracks.__file__).parent


def _tone(hz, rate, seconds=0.2):
    return [round(9000 * math.sin(2 * math.pi * hz * k / rate)) for k in range(int(rate * seconds))]


# -- acoustics

def test_bark_of_1000_hz():
    # Traunmüller 1990: 26.81 / (1 + 1960/1000) - 0.53
    assert acoustics.bark(1000) == pytest.approx(8.527, abs=0.001)


@pytest.mark.parametrize("rate", [16000, 22050])
def test_spectral_mean_of_a_tone_is_its_frequency(rate):
    mean, deviation, _, _ = acoustics.moments(
        acoustics.power_spectrum(_tone(2000, rate), rate, 0.1, 0.04))
    assert mean == pytest.approx(2000, abs=2)
    assert deviation < 40


def test_level_does_not_depend_on_the_sampling_rate():
    low, high = (acoustics.decibels(acoustics.power_spectrum(_tone(1000, r), r, 0.1, 0.04))
                 for r in (16000, 22050))
    assert low == pytest.approx(high, abs=0.1)


def test_vowel_onset_finds_where_a_tone_starts():
    rate = 16000
    samples = [0] * 1600 + _tone(500, rate)
    assert acoustics.vowel_onset(samples, rate, 0.12) == pytest.approx(0.1, abs=0.006)


# -- classifier

def _cloud(centre, seed, n=400):
    r = random.Random(seed)
    return [[r.gauss(c, 1) for c in centre] for _ in range(n)]


def test_separation_is_in_natural_standard_deviations():
    tokens = [("a", x) for x in _cloud((0, 0), 1)] + [("b", x) for x in _cloud((3, 4), 2)]
    model = Classifier.fit(tokens)
    assert model.separation([0, 0], [3, 4]) == pytest.approx(5, rel=0.06)
    assert model.classify([2.6, 3.9]) == "b"
    # 95% of a two-dimensional normal cloud is within sqrt(5.991).
    assert model.limit == pytest.approx(math.sqrt(5.991), rel=0.06)
    assert not model.is_natural([3, 4], "a")


def test_wilson_interval():
    # Wilson 1927 score interval for 8 of 10, without continuity correction
    assert wilson(8, 10) == pytest.approx((0.4902, 0.9433), abs=0.0005)


# -- tracks

@pytest.mark.parametrize(("name", "engine"), [
    ("macintalk", MacInTalkEngine), ("dectalk", DECtalkEngine),
    ("sam", SAMEngine), ("modern", ModernTalkEngine)])
def test_a_track_belongs_to_the_sound_that_the_engine_makes(name, engine):
    track, voice, _ = tracks.ENGINES[name]
    made = track("əˈsɑ", voice)
    assert struct.pack(f"<{len(made.samples)}h", *made.samples) == \
        engine().say_ipa("əˈsɑ", voice)
    assert [s.symbol for s in made.spans] == ["ə", "s", "ɑ"]


@pytest.mark.parametrize("name", tracks.ENGINES)
def test_the_track_shows_the_noise_of_s_and_the_voice_of_a(name):
    track, voice, _ = tracks.ENGINES[name]
    made = track("əˈsɑ", voice)
    s, a = (made.at((x.start + x.end) / 2) for x in made.spans[1:])
    assert s.noise > 0 and s.av < a.av / 8
    assert a.f1 > 600


def test_sam_formants_are_the_ones_that_sound():
    """SAM states no unit, so compare the track with the spectrum of the sound."""
    made = tracks.sam("ˈhɑd")
    span = measure._stressed_vowel(made)
    middle = (span.start + span.end) / 2
    frame = made.at(middle)
    spectrum = acoustics.power_spectrum(made.samples, tracks.RATE, middle, 0.04)
    peak = max((p, f) for f, p in spectrum if 450 < f < 850)[1]
    assert abs(peak - frame.f1) < frame.f0


# -- tests

def test_klatt_rules():
    # /ɛ/ 150 (70) ms, accented 1.4: final 0.7 + 0.3 * 1.2, medial 0.6 * 1.2
    assert klatt_durations.stressed("ɛ", "d", True) == pytest.approx(188.72)
    assert klatt_durations.stressed("ɛ", "d", False) == pytest.approx(150.64)
    # before /t/ the factor 1.2 becomes 0.7
    assert klatt_durations.stressed("ɛ", "t", True) == pytest.approx(171.92)


def test_vowel_area_of_a_square():
    corners = [("x", [0, 0, 0, f1, f2, 0]) for f1 in (3, 7) for f2 in (8, 12)]
    assert measure.vowel_area([*corners, ("x", [0, 0, 0, 5, 10, 0])]) == 16


def test_natural_floor():
    # mean 0.8, deviation 0.1, n 3: 0.8 - 2.920 * 0.1 * sqrt(4/3)
    assert measure.natural_floor([0.7, 0.8, 0.9]) == pytest.approx(0.4628, abs=0.0001)


def test_an_engine_does_not_differ_from_itself():
    say = tracks.dectalk
    row = measure._difference(say("ˈhɛd"), say("ˈhɛd"), *[measure._stressed_vowel(say("ˈhɛd"))] * 2)
    assert row == {"f1_bark": [0] * 3, "f2_bark": [0] * 3, "f3_bark": [0] * 3,
                   "duration_ratio": [1], "f0_semitones": [0] * 3}


# -- results in the repository

def _json(name):
    return json.loads((FOLDER / name).read_text(encoding="utf-8"))


def test_the_harness_passes_speech_and_fails_a_broken_engine():
    result = _json("self_test.json")
    assert all(row["passes"] for row in result["natural_consonants"].values())
    vowels = result["natural_vowels"]
    assert vowels["speakers_at_or_above_floor"] >= 0.85 * vowels["speakers"]
    floor = result["floor"]
    assert result["natural_vowels_with_shuffled_names"] < floor["vowels"]
    one_vowel = result["broken_dectalk"]["every vowel is ʌ"]
    h = result["broken_dectalk"]["every consonant is h"]
    # Only the phone that stands for all others can be right: 1 of 12 and 5 of 109.
    assert one_vowel["vowels"] == pytest.approx(1 / 12, abs=1e-4)
    assert h["consonants"] == pytest.approx(5 / 109, abs=1e-4)
    assert one_vowel["vowels"] < floor["vowels"] and h["consonants"] < floor["consonants"]
    assert result["dectalk"]["consonants"] > floor["consonants"]


def test_the_ports_stand_for_the_originals():
    for rows in _json("originals.json").values():
        assert all(row["equal"] for row in rows.values())


@pytest.mark.parametrize("row", ["macintalk: Fred", "dectalk: Perfect Paul", "sam: Sam",
                                 "modern: Perfect Paul"])
def test_the_baseline_describes_the_engines_as_they_are(row):
    """After a change of an engine, run `python -m tools.evaluation engines` again."""
    engine, voice = row.split(": ")
    track = tracks.ENGINES[engine][0]
    for ipa, digest in _json("baseline.json")[row]["sound_sha256"].items():
        assert measure.digest(track(ipa, voice)) == digest


# -- listening test

def test_listening_kit_is_blind_and_scores(tmp_path):
    words = tmp_path / "words.tsv"
    words.write_text("bad\tˈbæd\tbad dad\nseat\tˈsit\tseat sheet\n", encoding="utf-8")
    kit = tmp_path / "kit"
    assert listening.prepare(words, kit, 1, None) == 8
    sheet = (kit / "answers.csv").read_text(encoding="utf-8")
    assert not any(engine in sheet for engine in tracks.ENGINES)
    with wave.open(str(kit / "0001.wav")) as w:
        assert w.getframerate() == tracks.RATE and w.getnframes() > 2000

    with open(kit / "key.csv", newline="", encoding="utf-8") as f:
        key = list(csv.DictReader(f))
    filled = tmp_path / "filled.csv"
    with open(filled, "w", newline="", encoding="utf-8") as f:
        out = csv.writer(f)
        out.writerow(("trial", "choices", "answer"))
        for row in key:
            wrong = row["choices"].split()[1]
            out.writerow((row["trial"], row["choices"],
                          wrong if row["system"] == "sam" else row["word"]))
    result = listening.score(kit / "key.csv", [filled])
    assert result["dectalk"]["correct"] == 1
    assert result["sam"]["correct"] == 0
    assert result["dectalk"]["corrected_for_guessing"] == 1
    assert result["sam"]["corrected_for_guessing"] == -1
