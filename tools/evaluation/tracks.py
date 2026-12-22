"""What each engine told its synthesizer, in one form: formants in Hz over time.

These are the control values themselves, so they carry no formant-tracking error.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, replace
from unittest import mock

from pyretrotts import SAMEngine, _backend, _data
from pyretrotts.api import synthesize_plan
from pyretrotts.dectalk import consts as C
from pyretrotts.dectalk.allophones import GEN_SIL
from pyretrotts.dectalk.engine import synthesize_frames
from pyretrotts.dectalk.phclause import PH_SPEAKERS, _front_end, synthesize_clauses
from pyretrotts.dectalk.voices import SPEAKERS, VOICE_NAMES
from pyretrotts.engines import _upsample_2x
from pyretrotts.ipa import _is_vowel, ipa_to_native, native_to_ipa, parse_ipa
from pyretrotts.modern import ModernTalkEngine
from pyretrotts.sam import sam as sam_driver
from pyretrotts.sam.phonemes import mnemonic
from pyretrotts.sam.render import Renderer

RATE = 22050
#: one DECtalk frame in samples at `RATE`
_DECTALK_FRAME = C.SAMPLES_PER_FRAME * 2


@dataclass(frozen=True)
class Frame:
    """`av` and `noise` are the voicing and noise controls, in engine units.

    SAM has no bandwidths: it adds plain waves instead of filtering a source.
    """

    start: float  # seconds
    f1: float
    f2: float
    f3: float
    f0: float
    av: float
    noise: float
    bandwidths: tuple[float, ...] = ()


@dataclass(frozen=True)
class Span:
    """One phone. `symbol` is the engine's own name for it, in IPA."""

    symbol: str
    start: float
    end: float

    @property
    def seconds(self) -> float:
        return self.end - self.start


@dataclass(frozen=True)
class Track:
    samples: tuple[int, ...]
    frames: tuple[Frame, ...]
    spans: tuple[Span, ...]

    def at(self, seconds: float) -> Frame:
        """The frame that sounds at a time."""
        return max((f for f in self.frames if f.start <= seconds),
                   key=lambda f: f.start, default=self.frames[0])


def _unpack(pcm: bytes) -> tuple[int, ...]:
    return struct.unpack(f"<{len(pcm) // 2}h", pcm)


def _klatt_track(voice: int, raw: list[list[int]], spans: list[tuple[str, int, int]]) -> Track:
    speaker = SPEAKERS[voice]
    scale = speaker.fnscal / 4096
    samples = synthesize_frames(speaker, raw)
    step = _DECTALK_FRAME / RATE
    noise = (C.OUT_AP, C.OUT_A2, C.OUT_A3, C.OUT_A4, C.OUT_A5, C.OUT_A6, C.OUT_AB)
    frames = tuple(
        Frame(
            i * step,
            # The offsets are the ones `vtm.process_frame` adds.
            f[C.OUT_F1] * scale + (4096 - speaker.fnscal) / 16,
            f[C.OUT_F2] * scale + (4096 - speaker.fnscal) / 8,
            f[C.OUT_F3] * scale,
            40000 / f[C.OUT_T0] if f[C.OUT_T0] else 0.0,
            f[C.OUT_AV],
            max(f[slot] for slot in noise),
            (f[C.OUT_B1], f[C.OUT_B2], f[C.OUT_B3]),
        )
        for i, f in enumerate(raw)
    )
    return Track(
        _unpack(_upsample_2x(struct.pack(f"<{len(samples)}h", *samples))), frames,
        tuple(Span(s, a * step, b * step) for s, a, b in spans))


def modern(ipa: str, voice: str = "Perfect Paul") -> Track:
    raw, spans = ModernTalkEngine()._frames(ipa, ModernTalkEngine._BASE_F0[voice])
    return _klatt_track(VOICE_NAMES.index(voice), raw, spans)


def dectalk(ipa: str, voice: str = "Perfect Paul") -> Track:
    index = VOICE_NAMES.index(voice)
    clauses, _ = ipa_to_native("dectalk", parse_ipa(ipa))
    spans, position = [], 0
    for clause in clauses:
        stream = _front_end(clause, PH_SPEAKERS[index], 180)
        for phone, frames in zip(stream.allophons, stream.allodurs, strict=False):
            if phone != GEN_SIL and frames:
                name, = native_to_ipa("dectalk", [phone]) or ("",)
                spans.append((name, position, position + frames))
            position += frames
    return _klatt_track(index, synthesize_clauses(index, clauses), spans)


def macintalk(ipa: str, voice: str = "Fred") -> Track:
    frames: list[Frame] = []
    owners: list[int] = []
    step = 0.005

    def record(vv) -> None:
        zz = vv.synthVars
        # `synth_speak_phon` swaps the buffers before it calls the hook.
        f = zz.frameBuf2 if zz.curFrameBuf == _backend.kFrame1 else zz.frameBuf1
        hz = [_backend.pitch_to_hz(vv, value) for value in (
            f.f1 + zz.voiceF1Gain, f.f2 + zz.voiceF2Gain, f.f3 + zz.voiceF3Gain, f.f0)]
        noise = max(f.a2, f.a3, f.a4, f.a5, f.a6, f.AB, f.Af)
        frames.append(Frame(len(frames) * step, *hz, f.Av, noise, (f.bw1, f.bw2, f.bw3)))
        owners.append(vv.cur_PhonBuf_Index_CF)

    plans, _ = ipa_to_native("macintalk", parse_ipa(ipa))
    pcm, spans = bytearray(), []
    with mock.patch.object(_backend, "post_frame_hook", record):
        for plan in plans:
            first = len(frames)
            pcm += synthesize_plan(getattr(_data, f"{voice}_Voice"), plan)
            for i, phone in enumerate(plan.phonemes):
                name = native_to_ipa("macintalk", [phone])
                own = [k for k in range(first, len(frames)) if owners[k] == i]
                if name and own:
                    spans.append(Span(name[0], own[0] * step, (own[-1] + 1) * step))
    return Track(_unpack(bytes(pcm)), tuple(frames), tuple(spans))


class _Recorder(Renderer):
    """SAM's renderer, noting when each of its frames starts to sound."""

    #: samples for one step of the oscillators, and the steps in 256 phases
    STEP = 162 / 50

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self.frames: list[Frame] = []
        self.spans: list[Span] = []
        self._seen: dict[int, float] = {}

    def _note(self, y: int, noise: float) -> None:
        if y in self._seen:
            if noise and self.frames[-1].start == self._seen[y]:
                self.frames[-1] = replace(self.frames[-1], noise=noise)
            return
        start = self._seen[y] = self.bufferpos / 50 / RATE
        hz = RATE / self.STEP / 256
        self.frames.append(Frame(
            start, self.frequency1[y] * hz, self.frequency2[y] * hz,
            self.frequency3[y] * hz, RATE / self.STEP / max(1, self.pitches[y]),
            # A noise that starts a frame replaces the voice; a later one joins it.
            0 if noise else self.amplitude1[y], noise))

    def _combine_glottal_and_formants(self, phase1, phase2, phase3, y) -> None:
        self._note(y, 0)
        super()._combine_glottal_and_formants(phase1, phase2, phase3, y)

    def _render_sample(self, mem66, consonant_flag, mem49) -> int:
        self._note(mem49, 15)
        return super()._render_sample(mem66, consonant_flag, mem49)

    def render(self, phonemes, stress, lengths) -> None:
        self._seen = {}
        super().render(phonemes, stress, lengths)
        end = self.bufferpos / 50 / RATE
        position = 0
        for phoneme, length in zip(phonemes, lengths, strict=True):
            if phoneme == 255:
                break
            name = mnemonic(phoneme).strip(" *")
            starts = [t for y, t in self._seen.items() if y >= position]
            start = min(starts, default=end)
            position += length
            stop = min((t for y, t in self._seen.items() if y >= position), default=end)
            ipa = native_to_ipa("sam", [phoneme]) if name else []
            if ipa:
                self.spans.append(Span(ipa[0], start, stop))
            elif self.spans and self.spans[-1].end == start:
                # An unnamed phoneme is the release of the stop before it.
                self.spans[-1] = Span(self.spans[-1].symbol, self.spans[-1].start, stop)


def sam(ipa: str, voice: str = "Sam") -> Track:
    made: list[_Recorder] = []

    def recorder(*args) -> _Recorder:
        made.append(_Recorder(*args))
        return made[-1]

    with mock.patch.object(sam_driver, "Renderer", recorder):
        pcm = SAMEngine().say_ipa(ipa, voice)
    return Track(_unpack(pcm), tuple(made[0].frames), tuple(_join_offglides(made[0].spans)))


def _join_offglides(spans: list[Span]) -> list[Span]:
    """SAM ends a diphthong with a glide phoneme of its own; make them one phone."""
    out: list[Span] = []
    for i, span in enumerate(spans):
        after = spans[i + 1].symbol if i + 1 < len(spans) else ""
        if (span.symbol in "jw" and out and _is_vowel(out[-1].symbol)
                and not (after and _is_vowel(after))):
            out[-1] = Span(out[-1].symbol, out[-1].start, span.end)
        else:
            out.append(span)
    return out


#: name in the reports -> (function, male voice, female voice)
ENGINES = {
    "macintalk": (macintalk, "Fred", "Kathy"),
    "dectalk": (dectalk, "Perfect Paul", "Beautiful Betty"),
    "sam": (sam, "Sam", None),
    "modern": (modern, "Perfect Paul", "Beautiful Betty"),
}
