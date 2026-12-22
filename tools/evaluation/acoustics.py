"""Spectral measures of a recording. One procedure for natural and synthetic sound.

Everything stops at 5 kHz: the engines have an 11025 Hz core, so the sound above
that is not speech, and a reference must be cut the same way.
"""
from __future__ import annotations

import cmath
import math
from collections.abc import Sequence
from functools import cache

LOW_HZ, HIGH_HZ = 100, 5000


def bark(hz: float) -> float:
    """Critical-band rate (Traunmüller 1990)."""
    return 26.81 / (1 + 1960 / hz) - 0.53


def semitones(ratio: float) -> float:
    return 12 * math.log2(ratio)


@cache
def _twiddles(n: int) -> list[complex]:
    return [cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)]


def _fft(x: list[complex]) -> list[complex]:
    n = len(x)
    if n == 1:
        return x
    even, odd = _fft(x[::2]), _fft(x[1::2])
    turned = [w * v for w, v in zip(_twiddles(n), odd, strict=True)]
    return ([a + b for a, b in zip(even, turned, strict=True)]
            + [a - b for a, b in zip(even, turned, strict=True)])


@cache
def _hamming(n: int) -> list[float]:
    return [0.54 - 0.46 * math.cos(2 * math.pi * k / (n - 1)) for k in range(n)]


def power_spectrum(
    samples: Sequence[int], rate: int, centre: float, window: float
) -> list[tuple[float, float]]:
    """`(Hz, power)` between 100 and 5000 Hz in a Hamming window of `window` seconds.

    The power does not depend on the sampling rate. Time outside the recording is
    silence.
    """
    n = round(window * rate)
    first = round(centre * rate) - n // 2
    shape = _hamming(n)
    size = 1 << (n - 1).bit_length()
    block = [0j] * size
    for k in range(max(0, -first), min(n, len(samples) - first)):
        block[k] = complex(samples[first + k] * shape[k])
    spectrum = _fft(block)
    step = rate / size
    return [(k * step, abs(spectrum[k]) ** 2 / (n * rate) * step)
            for k in range(math.ceil(LOW_HZ / step), int(HIGH_HZ / step) + 1)]


def moments(spectrum: list[tuple[float, float]]) -> tuple[float, float, float, float]:
    """Mean in Hz, standard deviation in Hz, skewness and excess kurtosis.

    The procedure of Forrest et al. 1988 that Jongman, Wayland and Wong 2000 use.
    """
    total = sum(p for _, p in spectrum)
    mean = sum(f * p for f, p in spectrum) / total
    second, third, fourth = (
        sum((f - mean) ** k * p for f, p in spectrum) / total for k in (2, 3, 4))
    return mean, math.sqrt(second), third / second ** 1.5, fourth / second ** 2 - 3


def decibels(spectrum: list[tuple[float, float]]) -> float:
    return 10 * math.log10(sum(p for _, p in spectrum) + 1e-9)


@cache
def _band(hz: float) -> int:
    return int(bark(hz))


#: the critical bands between 100 and 5000 Hz
_BANDS = range(_band(LOW_HZ), _band(HIGH_HZ) + 1)
CEPSTRA = 6


def bark_cepstrum(spectrum: list[tuple[float, float]], reference: float) -> list[float]:
    """The shape of a spectrum in `CEPSTRA` numbers, the first one its level.

    Decibels per critical band, relative to `reference` and floored 45 dB below it
    so that digital silence is no quieter than a silent room, then a cosine
    transform.
    """
    power = dict.fromkeys(_BANDS, 0.0)
    for hz, p in spectrum:
        power[_band(hz)] += p
    levels = [max(-45.0, 10 * math.log10(p + 1e-9) - reference) for p in power.values()]
    n = len(levels)
    return [sum(v * math.cos(math.pi * k * (i + 0.5) / n) for i, v in enumerate(levels)) / n
            for k in range(CEPSTRA)]


def vowel_onset(samples: Sequence[int], rate: int, near: float) -> float:
    """The time of the steepest rise in level between 200 and 1500 Hz.

    It searches from 60 ms before `near` to 90 ms after it. Labels of a corpus and
    phone boundaries of an engine are not defined alike; this makes them so.
    """
    step = 0.005
    times = [near + step * k for k in range(-14, 21)]
    levels = []
    for t in times:
        low = [(f, p) for f, p in power_spectrum(samples, rate, t, 0.0125) if 200 <= f <= 1500]
        levels.append(decibels(low))
    top = max(levels)
    levels = [max(v, top - 45) for v in levels]
    rises = {times[k]: levels[k + 2] - levels[k - 2] for k in range(2, len(times) - 2)}
    return max(rises, key=rises.__getitem__)
