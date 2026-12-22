"""Natural speech: measured consonants of CMU ARCTIC and the Hillenbrand vowels.

ARCTIC may be copied and changed with its notice, so `arctic_consonants.json` holds
statistics derived from it. The Hillenbrand table states no licence: the reader
points at an own copy, and nothing from it is stored here.
"""
from __future__ import annotations

import hashlib
import wave
from collections.abc import Sequence
from pathlib import Path

from .acoustics import bark, bark_cepstrum, decibels, moments, power_spectrum, vowel_onset

#: ARCTIC label -> IPA, for every consonant that can start an English syllable
CONSONANTS = {
    "p": "p", "t": "t", "k": "k", "b": "b", "d": "d", "g": "ɡ", "ch": "tʃ", "jh": "dʒ",
    "f": "f", "th": "θ", "s": "s", "sh": "ʃ", "hh": "h", "v": "v", "dh": "ð", "z": "z",
    "m": "m", "n": "n", "l": "l", "r": "ɹ", "w": "w", "y": "j",
}
_VOWELS = frozenset("aa ae ah ao aw ax ay eh er ey ih iy ow oy uh uw".split())
SPEAKERS = ("bdl", "rms", "jmk", "slt", "clb")

#: Hillenbrand's vowel code -> IPA
HILLENBRAND = {
    "iy": "i", "ih": "ɪ", "ei": "eɪ", "eh": "ɛ", "ae": "æ", "ah": "ɑ", "aw": "ɔ",
    "oa": "oʊ", "oo": "ʊ", "uw": "u", "uh": "ʌ", "er": "ɝ",
}
_HILLENBRAND_SHA256 = "05a4a69e2c6b0f444077245b1427d12bc86f8d7a32ae7a4b63f7e06e5712e4b1"


def consonant_vector(
    samples: Sequence[int], rate: int, start: float, vowel: float
) -> list[float]:
    """Three spectral shapes of a consonant that starts at `start` before a vowel.

    The middle of the consonant (40 ms window), the 25 ms that end at the vowel
    onset, which hold a burst or the end of a noise, and the 25 ms after it, which
    hold the formant transition. Levels are relative to the vowel 60 ms in.
    """
    onset = vowel_onset(samples, rate, vowel)
    reference = decibels(power_spectrum(samples, rate, onset + 0.06, 0.04))
    windows = (((start + onset) / 2, 0.04), (onset - 0.0125, 0.025), (onset + 0.0125, 0.025))
    return [value for centre, width in windows
            for value in bark_cepstrum(power_spectrum(samples, rate, centre, width), reference)]


def noise_moments(samples: Sequence[int], rate: int, start: float, end: float) -> list[float]:
    """The four spectral moments of the middle 40 ms of a consonant."""
    return list(moments(power_spectrum(samples, rate, (start + end) / 2, 0.04)))


def _labels(path: Path) -> list[tuple[str, float, float]]:
    """`(phone, start, end)`; a line holds the end time, a colour and the phone."""
    rows, start = [], 0.0
    for line in path.read_text().splitlines():
        fields = line.split()
        if len(fields) == 3:
            end = float(fields[0])
            rows.append((fields[2], start, end))
            start = end
    return rows


def arctic_consonants(
    folder: Path, limit: int
) -> dict[str, list[tuple[str, list[float], list[float]]]]:
    """`(consonant, vector, moments)` of consonants between two vowels, by speaker.

    Up to `limit` tokens of each consonant, spread evenly over the recordings.
    """
    measured = {}
    for speaker in SPEAKERS:
        root = folder / speaker / f"cmu_us_{speaker}_arctic"
        found: dict[str, list[tuple[Path, float, float]]] = {c: [] for c in CONSONANTS}
        for path in sorted((root / "lab").glob("*.lab")):
            rows = _labels(path)
            for before, (phone, start, end), after in zip(rows, rows[1:], rows[2:], strict=False):
                if phone in found and before[0] in _VOWELS and after[0] in _VOWELS:
                    found[phone].append((path, start, end))
        tokens = []
        for phone, places in found.items():
            step = max(1.0, len(places) / limit)
            for path, start, end in (places[int(k * step)]
                                     for k in range(min(limit, len(places)))):
                with wave.open(str(root / "wav" / f"{path.stem}.wav")) as w:
                    rate = w.getframerate()
                    first = max(0, round((start - 0.1) * rate))
                    w.setpos(first)
                    raw = w.readframes(round((end - start + 0.35) * rate))
                samples = memoryview(raw).cast("h")
                offset = first / rate
                place = (samples, rate, start - offset, end - offset)
                tokens.append((CONSONANTS[phone], consonant_vector(*place),
                               noise_moments(*place)))
        measured[speaker] = tokens
    return measured


def hillenbrand_vowels(path: Path, group: str) -> dict[str, list[tuple[str, list[float]]]]:
    """F1-F3 in Bark at 20, 50 and 80% of each /hVd/ vowel, for each speaker.

    `group` is "m" for men or "w" for women. A token with an unmeasurable formant is
    left out.
    """
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != _HILLENBRAND_SHA256:
        raise ValueError(f"{path} is not the vowdata.dat that this harness was checked with")
    speakers: dict[str, list[tuple[str, list[float]]]] = {}
    for line in raw.decode("ascii", "replace").splitlines():
        fields = line.split()
        if len(fields) != 16 or fields[0][0] != group or fields[0][3:] not in HILLENBRAND:
            continue
        hz = [int(v) for v in fields[7:]]
        if all(hz):
            speakers.setdefault(fields[0][:3], []).append(
                (HILLENBRAND[fields[0][3:]], [bark(v) for v in hz]))
    return speakers
