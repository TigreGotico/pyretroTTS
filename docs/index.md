# pyretroTTS documentation

pyretroTTS holds standalone Python ports of the classic speech synthesizers, the "robot voices" of 1980s and 1990s computing.

| Page | Contents |
| :--- | :--- |
| [The three engines, compared](engines.md) | How MacinTalk, DECtalk and SAM turn English into sound with small tables and integer arithmetic. |
| [Two synthesizers, one ancestor](history.md) | The common research origin of the two formant synthesizers. |
| [Architecture](architecture.md) | The MacinTalk engine: Apple's Klatt-derived formant synthesizer. |
| [Arithmetic precision](precision.md) | The fixed-point arithmetic of the MacinTalk synthesizer. |
| [DECtalk engine](dectalk.md) | The Python port of the DECtalk synthesizer in `pyretrotts/dectalk/`. |
| [SAM, the shipped engine](sam.md) | The bit-exact port of SAM (Software Automatic Mouth) in `pyretrotts/sam/`. |
| [Grapheme-to-phoneme API](g2p.md) | All three front ends without synthesis, the `markers` option and the DECtalk dictionary caveat. |
| [IPA input](ipa.md) | `say_ipa`, `phonemize(notation="ipa")`, the per-engine mapping and the loss table. |
| [ModernTalk](modern-engines.md) | The experimental engine that speaks IPA sounds outside English. |
| [Acoustic evaluation](evaluation.md) | The engines beside natural speech and beside the originals, and a listening test for people. |
| [Creating a voice](creating-voices.md) | How DECtalk and this port turn a set of about 70 numbers into a speaking voice. |

## Licensing

pyretroTTS itself is MIT. The SAM and DECtalk (FONIX) code and extracted data are not MIT and live in their own subpackages under provenance headers. See [`NOTICE`](../NOTICE).
