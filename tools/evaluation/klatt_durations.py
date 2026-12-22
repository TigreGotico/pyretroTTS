"""Vowel durations by Klatt's rules, as the Festival system states them.

The numbers and rules come from `lib/klatt_durs.scm` and
`src/modules/Duration/Klatt.cc` of Festival, whose table is for British English.
Only the rules that reach the vowels of the test words are here.

    Centre for Speech Technology Research, University of Edinburgh, UK
    Copyright (c) 1996,1997. All Rights Reserved.

    Permission is hereby granted, free of charge, to use and distribute this
    software and its documentation without restriction, including without
    limitation the rights to use, copy, modify, merge, publish, distribute,
    sublicense, and/or sell copies of this work, and to permit persons to whom
    this work is furnished to do so, subject to the following conditions:
     1. The code must retain the above copyright notice, this list of conditions
        and the following disclaimer.
     2. Any modifications must be clearly marked as such.
     3. Original authors' names are not deleted.
     4. The authors' names are not used to endorse or promote products derived
        from this software without specific prior written permission.

    THE UNIVERSITY OF EDINBURGH AND THE CONTRIBUTORS TO THIS WORK DISCLAIM ALL
    WARRANTIES WITH REGARD TO THIS SOFTWARE, INCLUDING ALL IMPLIED WARRANTIES OF
    MERCHANTABILITY AND FITNESS, IN NO EVENT SHALL THE UNIVERSITY OF EDINBURGH NOR
    THE CONTRIBUTORS BE LIABLE FOR ANY SPECIAL, INDIRECT OR CONSEQUENTIAL DAMAGES
    OR ANY DAMAGES WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER
    IN AN ACTION OF CONTRACT, NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF
    OR IN CONNECTION WITH THE USE OR PERFORMANCE OF THIS SOFTWARE.

This is a modification: a table and rules rewritten in Python.
"""

#: vowel -> (inherent, minimum) duration in ms
_VOWELS = {
    "i": (155, 55), "ɪ": (135, 40), "eɪ": (180, 100), "ɛ": (150, 70), "æ": (230, 80),
    "ɑ": (240, 100), "ɔ": (240, 130), "oʊ": (220, 80), "ʊ": (210, 70), "u": (230, 150),
    "ʌ": (160, 60), "ɝ": (180, 80), "ə": (120, 60),
}
#: rule 9: factor of the consonant after the vowel in the same syllable
_CODA = {"": 1.2, "d": 1.2, "t": 0.7}


def stressed(vowel: str, coda: str, phrase_final: bool) -> float:
    """Milliseconds of the vowel of an accented one-syllable word."""
    inherent, minimum = _VOWELS[vowel]
    factor = 1.4  # rule 8, an accented vowel
    if phrase_final:
        factor *= 0.7 + 0.3 * _CODA[coda]
    else:
        factor *= 0.6 * _CODA[coda]  # rule 3
    return minimum + (inherent - minimum) * factor


def unstressed_initial(vowel: str) -> float:
    """Milliseconds of an unstressed vowel that is the first syllable of two."""
    inherent, minimum = _VOWELS[vowel]
    # Rules 3, 4, 5, 7 and 9; rule 7 also halves the minimum.
    factor = 0.6 * 0.85 * 0.8 * 0.7 * 1.2
    return minimum / 2 + (inherent - minimum / 2) * factor
