"""IPA segments as the articulatory quantities a formant synthesizer needs.

The formant values are hand-set approximations for a male voice. The English
vowels sit near the steady targets of DECtalk's Perfect Paul, because those are
the regions this synthesizer renders well.
"""
from __future__ import annotations

import unicodedata
from dataclasses import dataclass, replace
from enum import Enum

from .. import ipa
from ..ipa import IpaClause


class Manner(Enum):
    VOWEL = "vowel"
    STOP = "stop"
    FRICATIVE = "fricative"
    AFFRICATE = "affricate"
    NASAL = "nasal"
    APPROXIMANT = "approximant"
    LATERAL = "lateral"
    TRILL = "trill"
    TAP = "tap"


@dataclass(frozen=True)
class Features:
    """One IPA segment.

    For a vowel `f1`/`f2`/`f3` are the steady formants in Hz. For a consonant
    they are the locus that a neighbouring vowel bends toward.
    """

    manner: Manner
    f1: int
    f2: int
    f3: int
    voiced: bool = True
    place: str = ""
    nasal: bool = False
    long: bool = False

    @property
    def is_vowel(self) -> bool:
        return self.manner is Manner.VOWEL


#: F1, F2, F3 in Hz
_VOWELS: dict[str, tuple[int, int, int]] = {
    "i": (300, 2200, 2600), "y": (300, 1800, 2300),
    "ɪ": (480, 1700, 2500), "ʏ": (450, 1600, 2200),
    "e": (450, 1950, 2500), "ø": (430, 1550, 2400),
    "ɛ": (620, 1650, 2500), "œ": (560, 1450, 2400),
    "æ": (680, 1650, 2500), "a": (750, 1500, 2500),
    "ɶ": (750, 1350, 2400),
    "ɨ": (320, 1650, 2400), "ʉ": (320, 1400, 2200),
    "ɘ": (450, 1500, 2500), "ɵ": (470, 1400, 2300),
    "ə": (550, 1300, 2550), "ɜ": (560, 1400, 2500),
    "ɞ": (560, 1450, 2400), "ɐ": (650, 1400, 2500),
    "ʌ": (620, 1200, 2550), "ɑ": (780, 1150, 2600),
    "ɒ": (700, 1000, 2500), "ɔ": (650, 1000, 2500),
    "o": (500, 900, 2450), "ɤ": (460, 1300, 2450),
    "ʊ": (480, 1100, 2450), "u": (350, 900, 2300),
    "ɯ": (320, 1350, 2300),
    "ɚ": (550, 1300, 1500), "ɝ": (550, 1300, 1500),
}

#: F2 locus in Hz per place of articulation
_F2_LOCUS = {
    "bilabial": 1000, "labiodental": 1100, "dental": 1400, "alveolar": 1700,
    "postalveolar": 1800, "alveolopalatal": 2000, "retroflex": 1600,
    "palatal": 2100, "velar": 1600, "uvular": 1050, "pharyngeal": 1000,
    "glottal": 1500,
}

#: (place, manner) -> voiceless symbols, voiced symbols
_CHART: dict[tuple[str, Manner], tuple[str, str]] = {
    ("bilabial", Manner.STOP): ("p", "b"),
    ("alveolar", Manner.STOP): ("t", "d"),
    ("retroflex", Manner.STOP): ("ʈ", "ɖ"),
    ("palatal", Manner.STOP): ("c", "ɟ"),
    ("velar", Manner.STOP): ("k", "gɡ"),  # ASCII g and IPA U+0261
    ("uvular", Manner.STOP): ("q", "ɢ"),
    ("glottal", Manner.STOP): ("ʔ", ""),
    ("bilabial", Manner.FRICATIVE): ("ɸ", "β"),
    ("labiodental", Manner.FRICATIVE): ("f", "v"),
    ("dental", Manner.FRICATIVE): ("θ", "ð"),
    ("alveolar", Manner.FRICATIVE): ("s", "z"),
    ("postalveolar", Manner.FRICATIVE): ("ʃ", "ʒ"),
    ("alveolopalatal", Manner.FRICATIVE): ("ɕ", "ʑ"),
    ("retroflex", Manner.FRICATIVE): ("ʂ", "ʐ"),
    ("palatal", Manner.FRICATIVE): ("ç", "ʝ"),
    ("velar", Manner.FRICATIVE): ("x", "ɣ"),
    ("uvular", Manner.FRICATIVE): ("χ", "ʁ"),
    ("pharyngeal", Manner.FRICATIVE): ("ħ", "ʕ"),
    ("glottal", Manner.FRICATIVE): ("h", "ɦ"),
    ("postalveolar", Manner.AFFRICATE): ("ʧ", "ʤ"),
    ("bilabial", Manner.NASAL): ("", "m"),
    ("labiodental", Manner.NASAL): ("", "ɱ"),
    ("alveolar", Manner.NASAL): ("", "n"),
    ("retroflex", Manner.NASAL): ("", "ɳ"),
    ("palatal", Manner.NASAL): ("", "ɲ"),
    ("velar", Manner.NASAL): ("", "ŋ"),
    ("uvular", Manner.NASAL): ("", "ɴ"),
    ("labiodental", Manner.APPROXIMANT): ("", "ʋ"),
    ("alveolar", Manner.APPROXIMANT): ("", "ɹ"),
    ("retroflex", Manner.APPROXIMANT): ("", "ɻ"),
    ("palatal", Manner.APPROXIMANT): ("", "jɥ"),
    ("velar", Manner.APPROXIMANT): ("", "ɰw"),
    ("alveolar", Manner.LATERAL): ("", "l"),
    ("velar", Manner.LATERAL): ("", "ɫʟ"),
    ("retroflex", Manner.LATERAL): ("", "ɭ"),
    ("palatal", Manner.LATERAL): ("", "ʎ"),
    ("alveolar", Manner.TRILL): ("", "r"),
    ("uvular", Manner.TRILL): ("", "ʀ"),
    ("bilabial", Manner.TRILL): ("", "ʙ"),
    ("alveolar", Manner.TAP): ("", "ɾ"),
    ("retroflex", Manner.TAP): ("", "ɽ"),
}


def _consonant(place: str, manner: Manner, voiced: bool) -> Features:
    return Features(
        manner,
        f1=280 if manner in (Manner.NASAL, Manner.STOP) else 400,
        f2=_F2_LOCUS[place],
        f3=1600 if place == "retroflex" else 2500,
        voiced=voiced,
        place=place,
        nasal=manner is Manner.NASAL,
    )


_SEGMENTS: dict[str, Features] = {
    symbol: Features(Manner.VOWEL, *formants) for symbol, formants in _VOWELS.items()
}
for (_place, _manner), _pair in _CHART.items():
    for _voiced, _symbols in enumerate(_pair):
        for _symbol in _symbols:
            _SEGMENTS[_symbol] = _consonant(_place, _manner, bool(_voiced))
_SEGMENTS["tʃ"] = _SEGMENTS["ʧ"]
_SEGMENTS["dʒ"] = _SEGMENTS["ʤ"]
# The low F3 is what makes these two rhotic.
_SEGMENTS["ɹ"] = _SEGMENTS["ɻ"] = replace(_SEGMENTS["ɹ"], f2=1100, f3=1400)
# /w/ and /j/ are the glide forms of /u/ and /i/.
_SEGMENTS["w"] = replace(_SEGMENTS["w"], f1=300, f2=700)
_SEGMENTS["j"] = replace(_SEGMENTS["j"], f1=300, f2=2200)
_SEGMENTS["ɥ"] = replace(_SEGMENTS["ɥ"], f1=300, f2=1800)

#: multigraphs `parse_ipa` returns as one phone, split so the formants glide
_GLIDES = frozenset({
    "eɪ", "aɪ", "ɔɪ", "aʊ", "oʊ", "ju", "ɪɚ", "ɛɚ", "ɑɚ", "ɔɚ", "ʊɚ",
})

_NASAL, _LONG = "\u0303", "ː"
_VOICELESS = "\u0325\u030a"  # ring below, ring above
#: aspiration, syllabic, non-syllabic, dental: accepted, with no audible effect
_NO_EFFECT = "ʰ\u0329\u032f\u032a"
_MARKS = frozenset(_NASAL + _LONG + _VOICELESS + _NO_EFFECT + "˞ʲʷˠˤ")
_TIE_BARS = str.maketrans("", "", "\u0361\u035c")


def _apply_mark(f: Features, mark: str) -> Features:
    if mark == _LONG:
        return replace(f, long=True)
    if mark == _NASAL:
        return replace(f, nasal=True)
    if mark in _VOICELESS:
        return replace(f, voiced=False)
    if mark == "˞":
        return replace(f, f3=1600)
    if mark == "ʲ":
        return replace(f, f2=min(2400, f.f2 + 400))
    if mark == "ʷ":
        return replace(f, f2=max(700, f.f2 - 300), f3=max(1800, f.f3 - 200))
    if mark == "ˠ":
        return replace(f, f2=max(700, f.f2 - 250))
    if mark == "ˤ":
        return replace(f, f1=min(900, f.f1 + 120), f2=max(700, f.f2 - 250))
    return f


def parse(text: str) -> list[IpaClause]:
    """`parse_ipa` for the whole chart: every vowel takes stress, marks attach."""
    text = unicodedata.normalize("NFD", text).replace("c\u0327", "ç")
    return ipa.parse_ipa(text.translate(_TIE_BARS), ipa._VOWELS | set(_VOWELS), _MARKS)


def segments(symbol: str) -> list[Features]:
    """The segment, or the two halves of a diphthong, that `symbol` names.

    Raises `ValueError` for a symbol outside the tables, such as a click.
    """
    base = symbol.rstrip("".join(_MARKS))
    marks = symbol[len(base):]
    out = []
    for part in base if base in _GLIDES else (base,):
        if part not in _SEGMENTS:
            raise ValueError(f"unsupported IPA symbol {symbol!r}")
        features = _SEGMENTS[part]
        for mark in marks:
            features = _apply_mark(features, mark)
        out.append(features)
    return out
