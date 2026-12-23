"""Run the acoustic evaluation. See docs/evaluation.md.

    python -m tools.evaluation reference ARCTIC_FOLDER
    python -m tools.evaluation engines vowdata.dat
    python -m tools.evaluation self-test vowdata.dat
    python -m tools.evaluation table baseline.json
"""
from __future__ import annotations

import argparse
import json
import random
import re
from functools import lru_cache, partial
from pathlib import Path
from statistics import mean, stdev

from . import measure
from .classifier import Classifier
from .natural import CONSONANTS, SPEAKERS, arctic_consonants, hillenbrand_vowels, without_channel
from .tracks import ENGINES, Track, dectalk

HERE = Path(__file__).parent
REFERENCE = HERE / "arctic_consonants.json"
BASELINE = HERE / "baseline.json"
SELF_TEST = HERE / "self_test.json"

#: tokens of each consonant for each ARCTIC speaker
TOKENS = 30


def _rounded(value):
    if isinstance(value, float):
        return float(f"{value:.5g}")
    if isinstance(value, dict):
        return {k: _rounded(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_rounded(v) for v in value]
    return value


def _write(path: Path, data: dict) -> None:
    text = json.dumps(_rounded(data), ensure_ascii=False, indent=1)
    path.write_text(text + "\n", encoding="utf-8")
    print(f"wrote {path}")


def build_reference(folder: Path) -> dict:
    measured = arctic_consonants(folder, TOKENS)
    speakers = {s: without_channel([(name, x) for name, x, _ in tokens])
                for s, tokens in measured.items()}
    scores = measure.leave_one_out(speakers)
    model = Classifier.fit([t for tokens in speakers.values() for t in tokens])
    confusions = {c: dict.fromkeys(CONSONANTS.values(), 0) for c in CONSONANTS.values()}
    held_out = {}
    for speaker, tokens in speakers.items():
        others = [t for s, rows in speakers.items() if s != speaker for t in rows]
        rest = {s: rows for s, rows in speakers.items() if s != speaker}
        heard = Classifier.fit(others)
        for name, x in tokens:
            confusions[name][heard.classify(x)] += 1
        held_out[speaker] = measure.natural_floor(measure.leave_one_out(rest))
    moments = {}
    for name in ("f", "θ", "s", "ʃ", "h"):
        by_speaker = [
            [mean(m[k] for n, _, m in tokens if n == name) for k in range(4)]
            for tokens in measured.values()]
        moments[name] = [(mean(c), stdev(c)) for c in zip(*by_speaker, strict=True)]
    return {
        "source": "Statistics derived from CMU ARCTIC 0.95. Copyright (c) 2003, 2004, "
                  "2005 Carnegie Mellon University. See ARCTIC-COPYING.",
        "tokens": {s: len(t) for s, t in speakers.items()},
        "speakers": dict(zip(speakers, scores, strict=True)),
        "floor": measure.natural_floor(scores),
        "floor_without_speaker": held_out,
        "confusions": {a: {b: n for b, n in row.items() if n} for a, row in confusions.items()},
        "fricative_moments_mean_sd": moments,
        "limit": model.limit, "means": model.means, "factor": model.factor,
    }


def evaluate(say: measure.Say, vowels: dict, reference: dict, original: measure.Say) -> dict:
    # Every test asks for some of the same words.
    say = lru_cache(maxsize=None)(say)
    return {
        "sound_sha256": {ipa: measure.digest(say(ipa)) for ipa in ("ˈhɛd", "əˈsɑ")},
        "against_dectalk": measure.against(say, original),
        "vowels": measure.vowels(say, vowels),
        "consonants": measure.consonants(say, reference),
        "prosody": measure.prosody(say),
    }


def swapped(say: measure.Say, table: dict[str, str]) -> measure.Say:
    """An engine that is broken on purpose: it says `table[x]` when asked for `x`."""
    phone = re.compile("|".join(sorted(table, key=len, reverse=True)))

    def broken(ipa: str) -> Track:
        return say(phone.sub(lambda m: table[m[0]], ipa))

    return broken


def self_test(vowdata: Path, reference: dict) -> dict:
    """Natural speech must pass and a broken engine must fail."""
    men = hillenbrand_vowels(vowdata, "m")
    vowel_floor = measure.natural_floor(measure.leave_one_out(men))
    natural = {
        s: {"score": reference["speakers"][s], "floor": reference["floor_without_speaker"][s],
            "passes": reference["speakers"][s] >= reference["floor_without_speaker"][s]}
        for s in SPEAKERS}
    vowel_scores = measure.leave_one_out(men)
    shuffled = {}
    for speaker, tokens in men.items():
        names = [name for name, _ in tokens]
        random.Random(speaker).shuffle(names)
        shuffled[speaker] = list(zip(names, (x for _, x in tokens), strict=True))
    all_men = Classifier.fit([t for tokens in men.values() for t in tokens])
    wrong = mean(all_men.classify(x) == n for tokens in shuffled.values() for n, x in tokens)

    say = lru_cache(maxsize=None)(partial(dectalk, voice="Perfect Paul"))
    model = Classifier(reference["means"], reference["factor"], reference["limit"])
    intact = {"vowels": measure.vowels(say, men)["score"],
              "consonants": measure.score(
                  model, measure.consonant_tokens(say), reference["floor"])["score"]}
    broken = {}
    for name, table in {
        "every vowel is ʌ": dict.fromkeys(measure.VOWELS, "ʌ"),
        "every consonant is h": dict.fromkeys(CONSONANTS.values(), "h"),
    }.items():
        bad = swapped(say, table)
        broken[name] = {
            "vowels": measure.vowels(bad, men)["score"],
            "consonants": measure.score(
                model, measure.consonant_tokens(bad), reference["floor"])["score"]}
    return {
        "natural_consonants": natural,
        "natural_vowels": {"speakers": len(vowel_scores), "score": mean(vowel_scores),
                           "floor": vowel_floor,
                           "speakers_at_or_above_floor": sum(
                               s >= vowel_floor for s in vowel_scores)},
        "natural_vowels_with_shuffled_names": wrong,
        "floor": {"vowels": vowel_floor, "consonants": reference["floor"]},
        "dectalk": intact,
        "broken_dectalk": broken,
    }


def table(baseline: dict, reference: dict, test: dict) -> str:
    """The baseline as a Markdown table."""
    def cell(row: dict) -> str:
        return (f"{row['correct']} of {row['tokens']} ({row['score']:.0%}) | "
                f"{row['inside_natural_spread']}")

    vowels = test["natural_vowels"]
    lines = [
        "| Engine and voice | Vowels in the right category | Vowels inside the natural spread | "
        "Consonants in the right category | Consonants inside the natural spread |",
        "| :--- | ---: | ---: | ---: | ---: |",
        f"| Natural speech | {vowels['score']:.0%} | | "
        f"{mean(reference['speakers'].values()):.0%} | |",
        f"| Lowest score expected of a natural speaker | {vowels['floor']:.0%} | | "
        f"{reference['floor']:.0%} | |",
    ]
    for name, row in baseline.items():
        consonants = cell(row["consonants"]) if "consonants" in row else "|"
        lines.append(f"| {name} | {cell(row['vowels'])} | {consonants} |")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tools.evaluation", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("job", choices=("reference", "engines", "self-test", "table"))
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()

    if args.job == "reference":
        _write(args.out or REFERENCE, build_reference(args.source))
        return
    reference = json.loads(REFERENCE.read_text(encoding="utf-8"))
    if args.job == "self-test":
        _write(args.out or SELF_TEST, self_test(args.source, reference))
        return
    if args.job == "table":
        print(table(json.loads(args.source.read_text(encoding="utf-8")), reference,
                    json.loads(SELF_TEST.read_text(encoding="utf-8"))))
        return
    people = {sex: hillenbrand_vowels(args.source, sex) for sex in "mw"}
    result = {}
    for name, (track, man, woman) in ENGINES.items():
        original = partial(dectalk, voice="Perfect Paul")
        result[f"{name}: {man}"] = evaluate(
            partial(track, voice=man), people["m"], reference, original)
        if woman:
            result[f"{name}: {woman}"] = {
                "vowels": measure.vowels(partial(track, voice=woman), people["w"])}
    _write(args.out or BASELINE, result)


if __name__ == "__main__":
    main()
