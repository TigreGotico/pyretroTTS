"""Check that the ports still stand for the original C builds.

    DECTALK_DIR=dist/dic python -m tools.evaluation.originals \\
        --dectalk dist/say --macintalk bin/Debug/test_harness

Both programs are builds of your own. The result holds hashes and counts, no sound.
SAM has its own check, test/test_sam_oracle.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import tempfile
import wave
from pathlib import Path
from unittest import mock

from pyretrotts import _backend, _data
from pyretrotts.api import synthesize_text
from pyretrotts.dectalk.sentence_us import sentence_to_pcm
from pyretrotts.engines import _load_native_dict

TEXTS = ("hello world.", "we were away a year ago.", "the boy threw three free throws.")
_FRAME = ("f0", "f1", "f2", "f3", "bw1", "bw2", "bw3",
          "Av", "Af", "a2", "a3", "a4", "a5", "a6", "AB", "FNZ")


def _sha(pcm: bytes) -> str:
    return hashlib.sha256(pcm).hexdigest()


def check_dectalk(say: Path, text: str) -> dict:
    """The sound of the C build and of the port, voice Perfect Paul."""
    home = say.resolve().parent
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / "out.wav"
        subprocess.run(
            [home / say.name, "-e", "1", "-fo", out, "-a", text], check=True, timeout=60,
            capture_output=True,
            env=os.environ | {"DECTALK_DIR": str(home), "LD_LIBRARY_PATH": str(home / "lib")})
        with wave.open(str(out)) as w:
            original = w.readframes(w.getnframes())
    port = sentence_to_pcm(0, text, _load_native_dict())
    return {"original_sha256": _sha(original), "port_sha256": _sha(port),
            "samples": len(port) // 2, "equal": original == port}


def check_macintalk(harness: Path, text: str) -> dict:
    """The parameter frames of the C build and of the port, voice Fred."""
    with tempfile.TemporaryDirectory() as folder:
        printed = subprocess.run(
            [harness.resolve(), text, "-v", "0"], check=True, timeout=60, cwd=folder,
            capture_output=True).stdout.decode("ascii", "replace")
    # "F" frame index, phone index, phone and time in phone come before the values.
    original = [[int(v) for v in line.split()[5:-1]]
                for line in printed.splitlines() if line.startswith("F ")]
    port = []

    def record(vv) -> None:
        zz = vv.synthVars
        frame = zz.frameBuf2 if zz.curFrameBuf == _backend.kFrame1 else zz.frameBuf1
        port.append([getattr(frame, name) for name in _FRAME])

    with mock.patch.object(_backend, "post_frame_hook", record):
        synthesize_text(_data.Fred_Voice, text)
    return {"frames": len(original),
            "equal_frames": sum(a == b for a, b in zip(original, port, strict=False)),
            "equal": original == port}


def main() -> None:
    parser = argparse.ArgumentParser(prog="python -m tools.evaluation.originals",
                                     description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dectalk", type=Path, required=True)
    parser.add_argument("--macintalk", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path(__file__).with_name("originals.json"))
    args = parser.parse_args()
    result = {
        "dectalk": {t: check_dectalk(args.dectalk, t) for t in TEXTS},
        "macintalk": {t: check_macintalk(args.macintalk, t) for t in TEXTS},
    }
    args.out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for engine, rows in result.items():
        print(engine, sum(r["equal"] for r in rows.values()), "of", len(rows), "texts equal")


if __name__ == "__main__":
    main()
