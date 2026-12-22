# ModernTalk: speech from articulatory features

ModernTalk is an experimental engine that speaks IPA. It accepts sounds that English does not have.

```python
from pyretrotts.modern import ModernTalkEngine

ModernTalkEngine().say_ipa("bɔ̃ʒuʁ", path="bonjour.wav")
ModernTalkEngine().say_ipa("ˈkaʎe", voice="Beautiful Betty", path="calle.wav")
```

`say_ipa(ipa, voice="Perfect Paul", path=None)` returns 16-bit mono PCM at 22050 Hz. The voices are the ten DECtalk voices. ModernTalk has no text front end, so plain text is not an input.

## When to use it

The other engines map each IPA symbol to one of their English phonemes. A symbol outside that map, such as `y`, `ʁ` or `ɲ`, becomes a schwa (see [IPA input](ipa.md)). ModernTalk gives each of these symbols its own sound.

For English, use one of the other engines. ModernTalk is much harder to understand than they are.

## How it works

1. `features.py` turns each IPA symbol into formant targets, a place, a manner and voicing.
2. `prosody.py` sets the duration and the pitch of each segment. Stress, word breaks and clause punctuation control both.
3. `talk.py` writes the Klatt parameter frames. DECtalk's vocal tract model in `pyretrotts/dectalk/` turns the frames into sound.

The formants, amplitudes and prosody constants are hand-set. The vocal tract model is not covered by the MIT licence of this project (see [`NOTICE`](../NOTICE)).

## Input

| Input | Effect |
| :--- | :--- |
| `ˈ` `ˌ` | Stress on the next vowel, English or not |
| `ː` | Longer segment |
| Combining tilde | Nasal segment |
| `˞` | Lower third formant |
| `ʲ` `ʷ` `ˠ` `ˤ` | Shifted formants |
| Voiceless ring | No voicing |
| Tie bar | Ignored: `t͡ʃ` is `tʃ` |
| `ʰ`, syllabic, non-syllabic and dental marks | Accepted, with no effect on the sound |
| `.` `!` `,` `?` | End of a clause, with its own final pitch |

A symbol outside the tables raises `ValueError`. Clicks, implosives and tone marks are not supported.

## Limits

- These pairs have the same sound: `œ` and `ɞ`, `ɚ` and `ɝ`, `ɹ` and `ɻ`, `ɫ` and `ʟ`.
- A trill is an approximant with a fast change of loudness.
- The vocal tract model has fixed fourth and fifth formants for each voice.
