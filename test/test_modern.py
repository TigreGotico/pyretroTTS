"""ModernTalk: what the audio carries, measured on the audio itself."""
import math
import struct
import wave

import pytest

from pyretrotts import DECtalkEngine
from pyretrotts.ipa import Stress
from pyretrotts.modern import ModernTalkEngine
from pyretrotts.modern.features import _SEGMENTS, Manner, parse, segments

RATE = 22050
ENGINE = ModernTalkEngine()


def _samples(pcm: bytes) -> tuple[int, ...]:
    return struct.unpack(f"<{len(pcm) // 2}h", pcm)


def _steady(ipa: str, seconds: float = 0.05) -> tuple[int, ...]:
    """A window from the middle of the rendering."""
    x = _samples(ENGINE.say_ipa(ipa))
    half = int(RATE * seconds / 2)
    middle = len(x) // 2
    return x[middle - half:middle + half]


def _power(x: tuple[int, ...], low: int, high: int) -> float:
    """Spectral power of `x` between two frequencies, every 50 Hz."""
    n = len(x)
    total = 0.0
    for hz in range(low, high, 50):
        w = 2 * math.pi * hz / RATE
        window = [v * (0.5 - 0.5 * math.cos(2 * math.pi * k / n)) for k, v in enumerate(x)]
        re = sum(v * math.cos(w * k) for k, v in enumerate(window))
        im = sum(v * math.sin(w * k) for k, v in enumerate(window))
        total += re * re + im * im
    return total


def _pitch(x: tuple[int, ...]) -> float:
    """Pitch in Hz, from the first strong autocorrelation peak above 60 Hz."""
    def score(lag: int) -> float:
        return sum(a * b for a, b in zip(x, x[lag:], strict=False)) / (len(x) - lag)

    scores = {lag: score(lag) for lag in range(RATE // 400, RATE // 60)}
    best = max(scores.values())
    # Multiples of the period score about as high as the period itself.
    first = next(lag for lag, v in scores.items() if v > 0.85 * best)
    return RATE / max(range(first, first + 20), key=score)


@pytest.mark.parametrize("a, b", [("y", "ø"), ("ʁ", "x"), ("ɲ", "ʎ"), ("ɔ̃", "ɔ")])
def test_foreign_sounds_stay_apart(a, b):
    assert ENGINE.say_ipa(f"a{a}a") != ENGINE.say_ipa(f"a{b}a")


def test_dectalk_reads_unknown_symbols_as_schwa():
    """The gap that ModernTalk fills."""
    dectalk = DECtalkEngine()
    schwa = dectalk.say_ipa("aəa")
    assert dectalk.say_ipa("aʁa") == schwa
    assert dectalk.say_ipa("aya") == schwa


def test_front_rounded_vowel_has_a_higher_second_formant_than_u():
    # F2 is near 1800 Hz in /y/ and 900 Hz in /u/.
    def front(x):
        return _power(x, 1500, 2100) / _power(x, 600, 1200)

    assert front(_steady("yː")) > 10 * front(_steady("uː"))


def test_sibilants_and_f_have_different_noise():
    def high_share(ipa):
        x = _steady(ipa)
        return _power(x, 4000, 5500) / _power(x, 1000, 5500)

    assert high_share("sːsː") > 0.8
    assert high_share("ʃːʃː") < 0.3
    assert 0.3 < high_share("fːfː") < 0.8


@pytest.mark.parametrize("voice, hz", [("Perfect Paul", 109.8), ("Beautiful Betty", 189.0)])
def test_statement_pitch(voice, hz):
    # Base pitch 122 and 210 Hz, times 0.90 for the final fall.
    x = _samples(ENGINE.say_ipa("aː", voice))
    middle = len(x) // 2
    assert _pitch(x[middle - 700:middle + 700]) == pytest.approx(hz, rel=0.04)


def test_question_ends_higher_than_statement():
    def last_vowel(ipa):
        return _pitch(_samples(ENGINE.say_ipa(ipa))[-1700:-600])

    # 1.20 against 0.90.
    assert last_vowel("mama?") / last_vowel("mama.") == pytest.approx(4 / 3, rel=0.06)


def test_length_of_one_vowel():
    # 3 frames lead-in, 4 frames tail, and a vowel of
    # 6 + (13 - 6) * 0.70 * 1.35 * 1.10 + 2.5 = 15.8 frames; 71 samples, doubled.
    assert len(ENGINE.say_ipa("a")) // 2 == (3 + 16 + 4) * 71 * 2
    # A primary stress: 6 + 7 * 1.15 * 1.35 * 1.10 + 2.5 = 20.5 frames.
    assert len(ENGINE.say_ipa("ˈa")) // 2 == (3 + 20 + 4) * 71 * 2


def test_stress_lands_on_a_non_english_vowel():
    phones = parse("ˈtyfə")[0].phones
    assert [p.stress for p in phones] == [
        Stress.NONE, Stress.PRIMARY, Stress.NONE, Stress.NONE]


def test_composed_and_combining_spellings_are_equal():
    assert ENGINE.say_ipa("m\u00f5") == ENGINE.say_ipa("mo\u0303")
    assert ENGINE.say_ipa("t\u0361ʃa") == ENGINE.say_ipa("tʃa")


def test_c_cedilla_is_a_fricative():
    for spelling in ("\u00e7", "c\u0327"):
        ((phone,),) = [c.phones for c in parse(spelling)]
        (features,) = segments(phone.symbol)
        assert (features.manner, features.place) == (Manner.FRICATIVE, "palatal")


def test_marks_change_the_features():
    (plain,), (palatalised,) = segments("t"), segments("tʲ")
    assert (plain.f2, palatalised.f2) == (1700, 2100)
    (nasal,) = segments("ɐ\u0303ː")
    assert nasal.nasal and nasal.long
    (devoiced,) = segments("b\u0325")
    assert not devoiced.voiced


def test_unsupported_symbol_is_an_error():
    with pytest.raises(ValueError, match="ǃ"):
        ENGINE.say_ipa("ǃa")


@pytest.mark.parametrize("voice", ENGINE.voices)
def test_every_symbol_sounds_without_clipping(voice):
    chart = list(_SEGMENTS)
    index = ENGINE.voices.index(voice)
    for symbol in chart[index::len(ENGINE.voices)]:
        peak = max(map(abs, _samples(ENGINE.say_ipa(symbol, voice))))
        assert 200 < peak < 32767, symbol


def test_wav_file(tmp_path):
    path = tmp_path / "calle.wav"
    pcm = ENGINE.say_ipa("ˈkaʎe", path=str(path))
    with wave.open(str(path)) as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (RATE, 1, 2)
        assert w.readframes(w.getnframes()) == pcm
