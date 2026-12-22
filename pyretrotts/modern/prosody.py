"""Duration, pitch and formant transitions by rule for ModernTalk.

The rules follow the shape of Klatt's durational rules, where each segment has an
inherent and a minimum duration and context scales only the difference, and of a
declining pitch baseline with a rise on each accented vowel. The constants are
hand-set. Durations are in synthesizer frames of about 6.44 ms.
"""
from __future__ import annotations

from dataclasses import dataclass, replace

from ..dectalk import consts as C
from ..ipa import IpaClause, Stress
from .features import Features, Manner

#: manner -> (inherent, minimum) duration
_DURATION = {
    Manner.VOWEL: (13, 6),
    Manner.STOP: (5, 3),  # closure only
    Manner.FRICATIVE: (10, 6),
    Manner.AFFRICATE: (9, 5),
    Manner.NASAL: (8, 4),
    Manner.APPROXIMANT: (7, 3),
    Manner.LATERAL: (7, 3),
    Manner.TRILL: (8, 4),
    Manner.TAP: (3, 2),
}
_STRESS_STRETCH = {Stress.NONE: 0.70, Stress.SECONDARY: 0.85, Stress.PRIMARY: 1.15}
_STRESS_PITCH = {Stress.NONE: 1.0, Stress.SECONDARY: 1.06, Stress.PRIMARY: 1.12}
#: pitch factor on the last vowel by clause terminator
_BOUNDARY_PITCH = {"?": 1.20, ",": 1.06}
_FINAL_FALL = 0.90
_DECLINATION = 0.18

_SCHWA = (550, 1300, 2550)
_REDUCTION = 0.12


@dataclass(frozen=True)
class SegmentPlan:
    frames: int
    f0_hz: float
    #: a word boundary follows inside the clause
    word_final: bool


def plan_clause(
    clause: IpaClause, nuclei: list[Features], base_f0: float, is_last: bool
) -> list[SegmentPlan]:
    """Duration and pitch for each phone; `nuclei` holds one `Features` per phone."""
    n = len(nuclei)
    last_vowel = max((i for i, f in enumerate(nuclei) if f.is_vowel), default=n - 1)
    boundary = _BOUNDARY_PITCH.get(clause.terminator, _FINAL_FALL if is_last else 1.0)
    plans = []
    for i, (phone, f) in enumerate(zip(clause.phones, nuclei, strict=True)):
        clause_final = i == n - 1
        word_final = i + 1 in clause.word_breaks
        inherent, minimum = _DURATION[f.manner]
        if f.long:
            inherent *= 1.6

        if f.is_vowel:
            stretch = _STRESS_STRETCH[phone.stress]
            if clause_final:
                stretch *= 1.35
            if clause_final or word_final or nuclei[i + 1].is_vowel:
                stretch *= 1.10
        else:
            neighbours = nuclei[max(0, i - 1):i] + nuclei[i + 1:i + 2]
            stretch = 1.0 if all(x.is_vowel for x in neighbours) else 0.85
        if (clause_final or word_final) and n > 3:
            stretch *= 1.12
        frames = minimum + (inherent - minimum) * stretch
        if clause_final:
            frames += 2.5

        f0 = base_f0 * (1 - _DECLINATION * i / n) * _STRESS_PITCH[phone.stress]
        if i >= last_vowel:
            f0 *= boundary
        plans.append(SegmentPlan(max(2, round(frames)), f0, word_final))
    return plans


def reduce_vowel(f: Features) -> Features:
    """An unstressed vowel, moved slightly toward schwa."""
    f1, f2, f3 = (
        round(v + (s - v) * _REDUCTION)
        for v, s in zip((f.f1, f.f2, f.f3), _SCHWA, strict=True)
    )
    return replace(f, f1=f1, f2=f2, f3=f3)


def coarticulate(
    frames: list[list[int]], crisp: list[bool], segment: list[int], length: list[int]
) -> None:
    """Glide F1-F3 across segment boundaries, in place.

    `segment[k]` is the index of the segment frame `k` belongs to and `length[k]`
    that segment's frame count. Each frame becomes a weighted mean of its own
    target and the targets of voiced frames up to three frames away in the
    neighbouring segments. Crisp frames, stop closures and bursts, neither move
    nor pull.
    """
    n = len(frames)
    for slot in (C.OUT_F1, C.OUT_F2, C.OUT_F3):
        target = [f[slot] for f in frames]
        for k in range(n):
            if crisp[k]:
                continue
            total, weights = float(target[k]), 1.0
            for step in (-1, 1):
                for dist in range(1, 4):
                    j = k + step * dist
                    if not 0 <= j < n:
                        break
                    if segment[j] == segment[k]:
                        continue
                    if crisp[j] or frames[j][C.OUT_AV] <= 0:
                        break
                    weight = 1 - (dist - 0.5) / (3.5 - min(2.0, length[j] / 4))
                    if weight <= 0:
                        break
                    total += target[j] * weight
                    weights += weight
            frames[k][slot] = round(total / weights)
