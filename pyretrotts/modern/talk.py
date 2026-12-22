"""ModernTalk: Klatt parameter frames generated from IPA features.

`DECtalkEngine.say_ipa` maps each IPA symbol to a DECtalk phoneme. ModernTalk
writes the parameter frames itself and hands them to DECtalk's vocal tract model,
so a sound that English lacks does not need an English stand-in.
"""
from __future__ import annotations

import struct

from ..api import pcm_to_wav
from ..dectalk import consts as C
from ..dectalk.engine import synthesize_frames
from ..dectalk.voices import SPEAKERS, VOICE_NAMES
from ..engines import _upsample_2x
from ..ipa import Stress, parse_ipa
from .features import Features, Manner, segments
from .prosody import coarticulate, plan_clause, reduce_vowel

# Source amplitudes in dB.
_AV_VOWEL = 60
_AV_UNSTRESSED = 57
_AV_APPROXIMANT = 56
_AV_MURMUR = 52
_AV_VOICE_BAR = 38
_AP_RELEASE = 58
_BURST_DROP = 4

#: place -> F3 in Hz and frication amplitudes in dB. AB is unfiltered noise; A2-A6
#: excite the parallel formants.
_NOISE: dict[str, tuple[int, dict[int, int]]] = {
    "bilabial": (2500, {C.OUT_AB: 48}),
    "labiodental": (2500, {C.OUT_AB: 52}),
    "dental": (2500, {C.OUT_AB: 46, C.OUT_A6: 40}),
    "alveolar": (2500, {C.OUT_A6: 58, C.OUT_A5: 50}),
    "postalveolar": (2500, {C.OUT_A5: 56, C.OUT_A4: 54, C.OUT_A3: 48}),
    "alveolopalatal": (2800, {C.OUT_A5: 54, C.OUT_A4: 56, C.OUT_A3: 50}),
    "retroflex": (2100, {C.OUT_A4: 52, C.OUT_A3: 56}),
    "palatal": (3000, {C.OUT_A4: 46, C.OUT_A3: 50}),
    "velar": (1900, {C.OUT_A2: 52, C.OUT_A3: 54, C.OUT_AB: 46}),
    "uvular": (1600, {C.OUT_A2: 54, C.OUT_A3: 50, C.OUT_AB: 40}),
    "pharyngeal": (2400, {C.OUT_A2: 52}),
    "glottal": (2500, {C.OUT_AP: _AP_RELEASE}),
}


def _silence() -> list[int]:
    f = [0] * 20
    f[C.OUT_F1], f[C.OUT_F2], f[C.OUT_F3] = 500, 1500, 2500
    f[C.OUT_B1], f[C.OUT_B2], f[C.OUT_B3] = 60, 90, 150
    f[C.OUT_FZ] = 290
    f[C.OUT_TLT] = 8
    f[C.OUT_DU] = 1
    f[C.OUT_T0] = 328  # a zero pitch period stops the glottal source for good
    return f


def _sounding(x: Features) -> list[int]:
    f = _silence()
    f[C.OUT_F1], f[C.OUT_F2], f[C.OUT_F3] = x.f1, x.f2, x.f3
    f[C.OUT_PH] = f[C.OUT_PH2] = 0x1E11  # nonzero: the model does not fade to silence
    return f


def _voiced(x: Features, av: int) -> list[int]:
    f = _sounding(x)
    f[C.OUT_AV] = av if x.voiced else 0
    if not x.voiced:
        f[C.OUT_AP] = _AP_RELEASE
    if x.nasal:
        f[C.OUT_FZ] = 250
        f[C.OUT_B1] = 120
    if x.manner is Manner.LATERAL:
        f[C.OUT_B3] = 250
    return f


def _noise(x: Features, drop: int = 0) -> list[int]:
    f = _sounding(x)
    f[C.OUT_F3], amplitudes = _NOISE[x.place]
    for slot, level in amplitudes.items():
        f[slot] = level - drop
    return f


def _fricative(x: Features, count: int) -> list[list[int]]:
    f = _noise(x)
    if x.voiced:
        f[C.OUT_AV] = _AV_MURMUR
        f[C.OUT_F1] = 300
    return [list(f) for _ in range(count)]


def _stop(x: Features, count: int) -> list[list[int]]:
    closure = _silence()
    if x.voiced:
        closure = _voiced(x, _AV_VOICE_BAR)
        closure[C.OUT_F1] = 220
    out = [list(closure) for _ in range(count)]
    burst = _noise(x, _BURST_DROP)
    if x.voiced:
        return [*out, burst]
    burst[C.OUT_AP] = _AP_RELEASE
    release = _sounding(x)
    release[C.OUT_AP] = _AP_RELEASE - 8
    return [*out, burst, release]


def _render(x: Features, stress: Stress, count: int) -> tuple[list[list[int]], bool]:
    """The frames of one segment, and whether they are crisp (not smoothed)."""
    if x.manner is Manner.VOWEL:
        if stress is Stress.NONE and not x.long:
            return [_voiced(reduce_vowel(x), _AV_UNSTRESSED) for _ in range(count)], False
        return [_voiced(x, _AV_VOWEL) for _ in range(count)], False
    if x.manner is Manner.STOP:
        return _stop(x, count), True
    if x.manner is Manner.AFFRICATE:
        return _stop(x, count) + _fricative(x, 5), True
    if x.manner is Manner.FRICATIVE:
        return _fricative(x, count), x.place == "glottal"
    if x.manner is Manner.TRILL:
        levels = (_AV_APPROXIMANT, _AV_VOICE_BAR)
        return [_voiced(x, levels[i % 2]) for i in range(count)], True
    level = _AV_MURMUR if x.manner is Manner.NASAL else _AV_APPROXIMANT
    return [_voiced(x, level) for _ in range(count)], False


class ModernTalkEngine:
    """Speaks IPA, English or not, through DECtalk's vocal tract model.

    Experimental: on English it is much harder to understand than the other
    engines. See docs/modern-engines.md.
    """

    #: voice name -> base pitch in Hz
    _BASE_F0 = {
        "Perfect Paul": 122, "Beautiful Betty": 210, "Huge Harry": 90,
        "Frail Frank": 105, "Doctor Dennis": 110, "Kit the Kid": 260,
        "Uppity Ursula": 200, "Rough Rita": 190, "Whispering Wendy": 200,
        "Variable Val": 130,
    }

    voices = VOICE_NAMES
    sample_rate = C.SAMPLE_RATE_HZ * 2

    def say_ipa(
        self, ipa: str, voice: str = "Perfect Paul", path: str | None = None
    ) -> bytes:
        """Render `ipa` as 22050 Hz 16-bit mono PCM, and to a WAV file at `path`.

        Raises `ValueError` for an IPA symbol outside the feature tables.
        """
        frames, _ = self._frames(ipa, self._BASE_F0[voice])
        samples = synthesize_frames(SPEAKERS[VOICE_NAMES.index(voice)], frames)
        pcm = _upsample_2x(struct.pack(f"<{len(samples)}h", *samples))
        if path is not None:
            pcm_to_wav(pcm, path, self.sample_rate)
        return pcm

    def _frames(
        self, ipa: str, base_f0: float
    ) -> tuple[list[list[int]], list[tuple[str, int, int]]]:
        """The frames, and the `(symbol, first frame, end frame)` of each phone."""
        frames: list[list[int]] = []
        spans: list[tuple[str, int, int]] = []
        crisp: list[bool] = []
        segment: list[int] = []
        length: list[int] = []
        anchors: list[tuple[int, float]] = []  # (frame, pitch in Hz)

        def emit(new: list[list[int]], is_crisp: bool) -> None:
            index = segment[-1] + 1 if segment else 0
            frames.extend(new)
            crisp.extend([is_crisp] * len(new))
            segment.extend([index] * len(new))
            length.extend([len(new)] * len(new))

        emit([_silence() for _ in range(3)], True)
        clauses = parse_ipa(ipa)
        for clause in clauses:
            parts = [segments(p.symbol) for p in clause.phones]
            nuclei = [next((x for x in xs if x.is_vowel), xs[0]) for xs in parts]
            plans = plan_clause(clause, nuclei, base_f0, clause is clauses[-1])
            for phone, xs, plan in zip(clause.phones, parts, plans, strict=True):
                count = max(3, plan.frames // len(xs)) if len(xs) > 1 else plan.frames
                start = len(frames)
                for x in xs:
                    new, is_crisp = _render(x, phone.stress, count)
                    if x.voiced:
                        anchors.append((len(frames) + len(new) // 2, plan.f0_hz))
                    emit(new, is_crisp)
                spans.append((phone.symbol, start, len(frames)))
                if plan.word_final:
                    emit([_silence()], True)
            emit([_silence() for _ in range(4)], True)

        _set_pitch(frames, anchors)
        coarticulate(frames, crisp, segment, length)
        return frames, spans


def _set_pitch(frames: list[list[int]], anchors: list[tuple[int, float]]) -> None:
    """Write the pitch period of each voiced frame, linear between `anchors`."""
    i = 0
    for k, f in enumerate(frames):
        if f[C.OUT_AV] <= 0:
            continue
        while i + 1 < len(anchors) and anchors[i + 1][0] <= k:
            i += 1
        x0, y0 = anchors[i]
        hz = y0
        if k > x0 and i + 1 < len(anchors):
            x1, y1 = anchors[i + 1]
            hz += (y1 - y0) * (k - x0) / (x1 - x0)
        f[C.OUT_T0] = round(40000 / hz)
