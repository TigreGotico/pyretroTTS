"""A blind listening test: prepare it, let people take it, then count.

    python -m tools.evaluation.listening prepare words.tsv kit/ --seed 1
    python -m tools.evaluation.listening score kit/key.csv answers_*.csv

`words.tsv` has one trial on a line: the word to say, a tab, the same word in IPA,
a tab, and the words to choose from, separated by spaces. No word list ships here;
the Diagnostic Rhyme Test and the Modified Rhyme Test are the usual ones.
`--natural FOLDER` adds recordings of a person, one `<word>.wav` each. Without that
control a low score can be the room, the headphones or the list.
"""
from __future__ import annotations

import argparse
import csv
import random
import shutil
import wave
from collections import defaultdict
from pathlib import Path

from .classifier import wilson
from .tracks import ENGINES, RATE


def prepare(words: Path, kit: Path, seed: int, natural: Path | None) -> int:
    """Write numbered sounds, one answer sheet and the key; return the trial count."""
    trials = []
    for line in words.read_text(encoding="utf-8").splitlines():
        word, ipa, choices = line.split("\t")
        if word not in choices.split():
            raise ValueError(f"{word!r} is not among its choices")
        trials += [(system, word, ipa, choices) for system in ENGINES]
        if natural:
            trials.append(("natural", word, ipa, choices))
    random.Random(seed).shuffle(trials)
    kit.mkdir(parents=True)
    with (open(kit / "answers.csv", "w", newline="", encoding="utf-8") as sheet_file,
          open(kit / "key.csv", "w", newline="", encoding="utf-8") as key_file):
        sheet, key = csv.writer(sheet_file), csv.writer(key_file)
        sheet.writerow(("trial", "choices", "answer"))
        key.writerow(("trial", "system", "word", "choices"))
        for number, (system, word, ipa, choices) in enumerate(trials, 1):
            target = kit / f"{number:04d}.wav"
            if system == "natural":
                shutil.copyfile(natural / f"{word}.wav", target)
            else:
                track, voice, _ = ENGINES[system]
                samples = track(ipa, voice).samples
                with wave.open(str(target), "wb") as out:
                    out.setparams((1, 2, RATE, 0, "NONE", ""))
                    out.writeframes(b"".join(s.to_bytes(2, "little", signed=True)
                                             for s in samples))
            sheet.writerow((number, choices, ""))
            key.writerow((number, system, word, choices))
    return len(trials)


def score(key: Path, answers: list[Path]) -> dict[str, dict]:
    """Per system: the share correct, its 95% interval, and that share less guessing."""
    with open(key, newline="", encoding="utf-8") as f:
        trials = {row["trial"]: row for row in csv.DictReader(f)}
    right: dict[str, int] = defaultdict(int)
    total: dict[str, int] = defaultdict(int)
    options: dict[str, int] = defaultdict(int)
    for path in answers:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                trial = trials[row["trial"]]
                system = trial["system"]
                total[system] += 1
                right[system] += row["answer"].strip().lower() == trial["word"].lower()
                options[system] += len(trial["choices"].split())
    out = {}
    for system, n in total.items():
        share, choices = right[system] / n, options[system] / n
        out[system] = {
            "listeners": len(answers), "trials": n, "correct": share,
            "interval": wilson(right[system], n),
            "corrected_for_guessing": share - (1 - share) / (choices - 1)}
    return out


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tools.evaluation.listening",
                                     description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    jobs = parser.add_subparsers(dest="job", required=True)
    make = jobs.add_parser("prepare")
    make.add_argument("words", type=Path)
    make.add_argument("kit", type=Path)
    make.add_argument("--seed", type=int, default=0)
    make.add_argument("--natural", type=Path)
    count = jobs.add_parser("score")
    count.add_argument("key", type=Path)
    count.add_argument("answers", type=Path, nargs="+")
    args = parser.parse_args()
    if args.job == "prepare":
        print(prepare(args.words, args.kit, args.seed, args.natural), "trials in", args.kit)
        print("Keep key.csv away from the listeners.")
        return
    for system, row in score(args.key, args.answers).items():
        low, high = row["interval"]
        print(f"{system:10} {row['correct']:6.1%}  [{low:.1%}, {high:.1%}]  "
              f"less guessing {row['corrected_for_guessing']:6.1%}  "
              f"{row['trials']} answers, {row['listeners']} listeners")
    print("The interval treats answers as independent, so it is too narrow for few listeners.")


if __name__ == "__main__":
    main()
