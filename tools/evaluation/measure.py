"""The four acoustic tests, each a function from an engine to numbers."""
from __future__ import annotations

import hashlib
import math
import struct
from collections.abc import Callable
from statistics import geometric_mean, mean, stdev

from . import klatt_durations
from .acoustics import bark, semitones
from .classifier import Classifier, wilson
from .natural import CONSONANTS, HILLENBRAND, consonant_vector, noise_moments, without_channel
from .tracks import RATE, Frame, Span, Track

#: IPA -> what an engine makes of it
Say = Callable[[str], Track]

VOWELS = tuple(HILLENBRAND.values())
#: the vowels after each consonant, spread over the vowel space
CONTEXTS = ("i", "ɛ", "ɑ", "ʌ", "u")
FRICATIVES = ("f", "θ", "s", "ʃ", "ç", "h")
THIRDS = (0.2, 0.5, 0.8)

#: one-sided 95% quantile of Student's t, by degrees of freedom (30 and up: 1.70)
_T95 = {2: 2.920, 3: 2.353, 4: 2.132}


def natural_floor(scores: list[float]) -> float:
    """The score that a further natural speaker exceeds with 95% probability."""
    n = len(scores)
    return mean(scores) - _T95.get(n - 1, 1.70) * stdev(scores) * math.sqrt(1 + 1 / n)


def digest(track: Track) -> str:
    return hashlib.sha256(struct.pack(f"<{len(track.samples)}h", *track.samples)).hexdigest()


def _stressed_vowel(track: Track) -> Span:
    """The vowel of /hVd/ and /əCV/: the longest span that is voiced in its middle."""
    return max((s for s in track.spans if track.at((s.start + s.end) / 2).av),
               key=lambda s: s.seconds)


def _points(track: Track, span: Span) -> list[Frame]:
    return [track.at(span.start + part * span.seconds) for part in THIRDS]


# -- 1. against an original ---------------------------------------------------

def _difference(ours: Track, theirs: Track, a: Span, b: Span) -> dict[str, list[float]]:
    pairs = list(zip(_points(ours, a), _points(theirs, b), strict=True))
    out = {
        f"{name}_bark": [bark(getattr(x, name)) - bark(getattr(y, name)) for x, y in pairs]
        for name in ("f1", "f2", "f3")
    }
    out["duration_ratio"] = [a.seconds / b.seconds]
    voiced = [(x, y) for x, y in pairs if x.av and y.av and x.f0 and y.f0]
    out["f0_semitones"] = [semitones(x.f0 / y.f0) for x, y in voiced]
    return out


def against(say: Say, original: Say) -> dict:
    """Parameter tracks of the same phones, engine minus original.

    Formants at 20, 50 and 80% of the stressed vowel of /hVd/ and of the consonant
    and the vowel of /əCV/.
    """
    words = [f"ˈh{v}d" for v in VOWELS]
    rows: dict[str, dict] = {}
    for word, vowel in zip(words, VOWELS, strict=True):
        a, b = say(word), original(word)
        rows[vowel] = _difference(a, b, _stressed_vowel(a), _stressed_vowel(b))
    for consonant in CONSONANTS.values():
        a, b = say(f"əˈ{consonant}ɑ"), original(f"əˈ{consonant}ɑ")
        rows[consonant] = _difference(a, b, a.spans[1], b.spans[1])

    def summary(names: tuple[str, ...]) -> dict[str, float]:
        out = {}
        for key in ("f1_bark", "f2_bark", "f3_bark", "f0_semitones"):
            values = [v for n in names for v in rows[n][key]]
            out[f"{key}_mean"] = mean(values) if values else None
            out[f"{key}_rms"] = math.hypot(*values) / math.sqrt(len(values)) if values else None
        out["duration_ratio"] = geometric_mean(rows[n]["duration_ratio"][0] for n in names)
        return out

    return {"vowels": summary(VOWELS), "consonants": summary(tuple(CONSONANTS.values())),
            "phones": rows}


# -- 2. vowels ----------------------------------------------------------------

def _hull_area(points: list[tuple[float, float]]) -> float:
    ordered = sorted(points)

    def half(points):
        chain: list[tuple[float, float]] = []
        for p in points:
            while len(chain) > 1 and (
                (chain[-1][0] - chain[-2][0]) * (p[1] - chain[-2][1])
                <= (chain[-1][1] - chain[-2][1]) * (p[0] - chain[-2][0])
            ):
                chain.pop()
            chain.append(p)
        return chain[:-1]

    hull = half(ordered) + half(ordered[::-1])
    return abs(sum(a[0] * b[1] - b[0] * a[1]
                   for a, b in zip(hull, hull[1:] + hull[:1], strict=True))) / 2


def vowel_area(tokens: list[tuple[str, list[float]]]) -> float:
    """Area of the F1-F2 space at mid vowel, in square Bark."""
    return _hull_area([(x[3], x[4]) for _, x in tokens])


def vowel_tokens(say: Say) -> list[tuple[str, list[float]]]:
    tokens = []
    for vowel in VOWELS:
        track = say(f"ˈh{vowel}d")
        points = _points(track, _stressed_vowel(track))
        tokens.append((vowel, [bark(hz) for p in points for hz in (p.f1, p.f2, p.f3)]))
    return tokens


def _hits(model: Classifier, tokens: list[tuple[str, list[float]]]) -> float:
    return mean(model.classify(x) == name for name, x in tokens)


def leave_one_out(speakers: dict[str, list[tuple[str, list[float]]]]) -> list[float]:
    """The score of each speaker with a classifier that never heard that speaker."""
    return [
        _hits(Classifier.fit([t for k, v in speakers.items() if k != name for t in v]), tokens)
        for name, tokens in speakers.items()
    ]


def score(model: Classifier, tokens: list[tuple[str, list[float]]], floor: float) -> dict:
    """How many phones fall nearest to, and inside, the natural category they name."""
    heard = [(name, model.classify(x)) for name, x in tokens]
    hits = sum(a == b for a, b in heard)
    names = list(dict.fromkeys(name for name, _ in tokens))
    return {
        "tokens": len(tokens),
        "correct": hits,
        "score": hits / len(tokens),
        "interval": wilson(hits, len(tokens)),
        "inside_natural_spread": sum(model.is_natural(x, name) for name, x in tokens),
        "natural_floor": floor,
        "as_good_as_natural": hits / len(tokens) >= floor,
        "phones": {
            name: {
                "distance": mean(model.distance(x, n) for n, x in tokens if n == name),
                "nearest": [b for a, b in heard if a == name],
            }
            for name in names
        },
    }


def vowels(say: Say, speakers: dict[str, list[tuple[str, list[float]]]]) -> dict:
    model = Classifier.fit([t for tokens in speakers.values() for t in tokens])
    natural = leave_one_out(speakers)
    areas = [vowel_area(tokens) for tokens in speakers.values() if len(tokens) == len(VOWELS)]
    tokens = vowel_tokens(say)
    closest = min((model.separation(x, y), a, b)
                  for i, (a, x) in enumerate(tokens) for b, y in tokens[:i])
    return score(model, tokens, natural_floor(natural)) | {
        "natural_score": mean(natural),
        "area_square_bark": vowel_area(tokens),
        "natural_area_mean_sd": (mean(areas), stdev(areas)),
        "closest_pair": closest[1:],
        "closest_pair_distance": closest[0],
    }


# -- 3. consonants ------------------------------------------------------------

def _consonant(track: Track) -> tuple[Span, Span]:
    return track.spans[1], track.spans[2]


def consonant_tokens(say: Say) -> list[tuple[str, list[float]]]:
    tokens = []
    for name in CONSONANTS.values():
        for vowel in CONTEXTS:
            if name + vowel == "ju":
                continue  # one phone in every engine
            track = say(f"əˈ{name}{vowel}")
            c, v = _consonant(track)
            tokens.append((name, consonant_vector(track.samples, RATE, c.start, v.start)))
    return without_channel(tokens)


def voice_onset_ms(track: Track) -> float | None:
    """From the first noise frame of a stop to the first voiced frame after it."""
    consonant, vowel = _consonant(track)
    frames = [f for f in track.frames if consonant.start <= f.start < vowel.end]
    burst = next((i for i, f in enumerate(frames) if f.noise), None)
    if burst is None:
        return None
    voice = next((f for f in frames[burst:] if f.av), frames[-1])
    return 1000 * (voice.start - frames[burst].start)


def fricatives(say: Say, model: Classifier) -> dict:
    """Moments of each noise, and how far apart each two are in natural deviations."""
    measured, vectors = {}, {}
    for name in FRICATIVES:
        track = say(f"əˈ{name}ɑ")
        c, v = _consonant(track)
        measured[name] = noise_moments(track.samples, RATE, c.start, v.start)
        vectors[name] = consonant_vector(track.samples, RATE, c.start, v.start)
    return {
        "moments": measured,
        "separation": {
            f"{a} {b}": model.separation(vectors[a], vectors[b])
            for i, a in enumerate(FRICATIVES) for b in FRICATIVES[i + 1:]
        },
    }


def consonants(say: Say, reference: dict) -> dict:
    model = Classifier(reference["means"], reference["factor"], reference["limit"])
    return score(model, consonant_tokens(say), reference["floor"]) | {
        "natural_score": mean(reference["speakers"].values()),
        "voice_onset_ms": {c: voice_onset_ms(say(f"əˈ{c}ɑ")) for c in "ptkbdɡ"},
        "fricatives": fricatives(say, model),
    }


# -- 4. prosody ---------------------------------------------------------------

def _correlation(xs: list[float], ys: list[float]) -> float | None:
    mx, my = mean(xs), mean(ys)
    spread = math.sqrt(sum((x - mx) ** 2 for x in xs) * sum((y - my) ** 2 for y in ys))
    return sum((x - mx) * (y - my) for x, y in zip(xs, ys, strict=True)) / spread \
        if spread > 1e-9 else None


def _vowel_ms(track: Track, which: int, symbol: str) -> float:
    """Duration of the `which`-th span named `symbol`."""
    return 1000 * [s for s in track.spans if s.symbol == symbol][which].seconds


def prosody(say: Say) -> dict:
    """Vowel durations beside Klatt's rules, via Festival, and the pitch of a phrase."""
    inherent = [1000 * _stressed_vowel(say(f"ˈh{v}d")).seconds for v in VOWELS]
    by_rule = [klatt_durations.stressed(v, "d", True) for v in VOWELS]
    chain = say("ˈdɛd ˈdɛd ˈdɛd.")
    pair = say("ɑˈdɑ")
    effects = {
        "final_lengthening": (
            _vowel_ms(chain, 2, "ɛ") / _vowel_ms(chain, 1, "ɛ"),
            klatt_durations.stressed("ɛ", "d", True) / klatt_durations.stressed("ɛ", "d", False)),
        "before_voiced_over_voiceless": (
            _vowel_ms(say("ˈdɛd"), 0, "ɛ") / _vowel_ms(say("ˈdɛt"), 0, "ɛ"),
            klatt_durations.stressed("ɛ", "d", True) / klatt_durations.stressed("ɛ", "t", True)),
        "stressed_final_over_unstressed_initial": (
            _vowel_ms(pair, 1, "ɑ") / _vowel_ms(pair, 0, "ɑ"),
            klatt_durations.stressed("ɑ", "", True) / klatt_durations.unstressed_initial("ɑ")),
    }
    pitch = {mark: _vowel_pitch(say(f"ˈmɑ ˈmɑ ˈmɑ ˈmɑ ˈmɑ{mark}")) for mark in ".?"}
    times, notes = zip(*pitch["."][:4], strict=True)
    slope = sum((t - mean(times)) * (n - mean(notes)) for t, n in pitch["."][:4]) \
        / sum((t - mean(times)) ** 2 for t in times)
    return {
        "vowel_ms": dict(zip(VOWELS, inherent, strict=True)),
        "vowel_ms_by_klatt": dict(zip(VOWELS, by_rule, strict=True)),
        "vowel_ms_correlation": _correlation(inherent, by_rule),
        "effects": {name: {"engine": e, "klatt": k} for name, (e, k) in effects.items()},
        "declination_semitones_per_second": slope,
        "last_vowel_semitones": {
            mark: points[-1][1] - points[-2][1] for mark, points in pitch.items()},
    }


def _vowel_pitch(track: Track) -> list[tuple[float, float]]:
    """`(time, semitones)` at the middle of each /ɑ/."""
    middles = [(s.start + s.end) / 2 for s in track.spans if s.symbol == "ɑ"]
    return [(t, semitones(track.at(t).f0 / 100)) for t in middles]
