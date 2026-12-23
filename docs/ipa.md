# IPA input

Every engine here has its own English-centric phoneme alphabet. IPA mode makes
IPA a universal input notation on top of them: give an engine an IPA string, it
translates that IPA into its own internal phones and renders them through its
existing synthesis seam. No text front end runs, and no golden path changes —
the classic voices stay bit-for-bit identical.

## Saying IPA

`Engine.say_ipa` is on all three engines:

```python
from pyretrotts import MacInTalkEngine, DECtalkEngine, SAMEngine

MacInTalkEngine().say_ipa("həˈloʊ wɝld", path="hello.wav")
DECtalkEngine().say_ipa("fəˈnɛtɪk")          # -> raw 16-bit PCM
SAMEngine().say_ipa("aɪ æm sæm", voice="Little Robot")
```

`say_ipa(ipa, voice=None, path=None) -> bytes` returns raw 16-bit mono PCM and,
when `path` is given, also writes a WAV at the engine's sample rate. The DECtalk
IPA render runs the ported phoneme synthesizer (no FONIX dictionary required)
and doubles its 11025 Hz core to 22050 Hz, so every engine reports one rate.

The IPA it accepts:

- **Stress** — a leading `ˈ` (primary) or `ˌ` (secondary) attaches to the
  following vowel and drives each engine's stress mechanism.
- **Diphthongs** — `eɪ aɪ ɔɪ aʊ oʊ` are read as single segments.
- **Affricates** — `tʃ dʒ`.
- **r-coloured vowels** — `ɚ ɝ` and `ɪɚ ɛɚ ɑɚ ɔɚ ʊɚ`.
- **Diacritics** — a mark such as `ː`, a combining tilde or `ʰ` belongs to the
  segment before it. No engine can represent one, so the segment drops to its
  base sound. A mark with no segment before it belongs to the next one, as in
  `ʰt` and `ⁿd`. Marks without any letter make no sound.
- **Spellings** — the IPA letter `ɡ` and the keyboard `g` are the same sound.
  `t͡ʃ`, `t̠ʃ` and `ʧ` are `tʃ`, and `ə˞` is `ɚ`. Composed letters such as `ã` are read
  as a letter and a mark.
- **Breaks** — `.` `,` `?` `!` end a clause. `|` is a comma and `‖` a full stop.
  A break with no sound before it is ignored.

Duration and pitch are engine-decided defaults; IPA carries stress, not a
prosodic contour.

## Inspecting what an engine will say

`phonemize` gains a `notation` argument. The default, `"native"`, is unchanged;
`"ipa"` re-expresses the engine's own front-end output as IPA:

```python
from pyretrotts.g2p import phonemize

phonemize("photograph")                      # ['f', 'OW', 'DX', 'AX', ...]
phonemize("photograph", notation="ipa")      # ['f', 'oʊ', 'ɾ', 'ə', ...]
phonemize("photograph", "sam", notation="ipa")
```

## The mapping approach

Each engine has two tables: IPA to its own phoneme, and its phoneme back to a
canonical IPA. Consonants map nearly one to one. General American vowels have
faithful targets. An IPA segment with no faithful target falls back to the
nearest available one, and every fallback is recorded (see
`pyretrotts.ipa.Fallback` and the second return value of `ipa_to_native`). A
diacritic drops to the base sound. A letter outside the engine's inventory takes
the stand-in from the next section. A character that is not an IPA letter becomes
schwa.

`ipa_to_native(engine, clauses)` returns the engine's synthesis input — a list
of `PhonemePlan` for MacinTalk, a list of DECtalk `Clause`, or a SAM mnemonic
string — paired with the fallbacks. `native_to_ipa(engine, ids)` runs the
reverse.

## Sounds that English lacks

The stand-ins are the same for the three engines. They name the English sound
that American English listeners choose for the foreign sound, where a study
measured it.

| IPA | Stand-in | Evidence |
|---|---|---|
| `y` | `ju` | Naive listeners chose /ju/ for French /y/ in 80% of trials between labials and 65% between alveolars [1]. In a study without /ju/ as an answer, the first choice was /u/ (isolated words: German 77%, French 52%; sentences: German 83% and 92%, French 74% and 94%) [2]. SAM has no /ju/ and takes `u`. |
| `ʏ` | `u` | Sentences: /u/ 44% and 52% for German. Isolated words: /ʊ/ 62% [2]. |
| `œ` | `ʌ` | Sentences: /ʌ/ 75% and 69% for German [2], but /ʊ/ 38% and /u/ 59% for French [1]. Isolated words: /ɛ/ 43% for German [2]. |
| `ø` | `ʊ` | Isolated words: /ʊ/ 53% for German, 48% for French. Sentences give no common choice: German /u/ 31% and /ʊ/ 30%, French /ʌ/ 38% and /oʊ/ 44% [2]. |
| `ç` before a vowel | `ʃ` | Weight 0.824, against 0.274 for /h/ [3]. |
| `ç` at the end of a syllable | `h` | Weight 0.660, against 0.510 for /ʃ/ [3]. |
| `ç` in a cluster at the end of a word | `ʃ` | Weight 0.471, against 0.461 for /k/ [3]. |
| `x` | `h` | Weight 1.000 before a vowel, 0.836 at the end of a syllable. Before a consonant it is 0.495, against 0.488 for /k/ [3]. |
| `ɲ` before a vowel | `n` `j` | /nj/ is "the closest American English approximation to Spanish /ñ/" [4]. The authors state this; they did not measure it. |

Source [2] has two experiments: isolated words (Table 1) and vowels in sentences
(Table 4). Where a pair of numbers stands for sentences, the first is between
labials and the second between alveolars. The engines speak sentences, so the
sentence result decides where it has one clear first choice. It does for `ʏ`. For
`ø` no answer wins in both contexts and both languages, so the result for isolated
words decides.

For `œ` the sources disagree. Source [1] also played its French vowels inside a
phrase, and its table shows no /ʌ/ for listeners without French. This project follows
the German result, because it is the stronger one: one answer wins in both
contexts, with higher scores.

The weights in [3] combine how often listeners chose a category and how well it
fitted.

Two uses go beyond what the studies measured, by the choice of this project:

- Source [1] tested `y` after /b/ and /d/ only. The stand-in `ju` applies after
  every consonant.
- Source [3] tested `ç` at the end of a word and in a cluster before a final [t].
  The stand-in `h` applies also at the end of a syllable inside a word, as in
  `ʁɛçnən`, and before a consonant at the start of a word, as in `çjo`. The
  stand-in `ʃ` applies before any cluster that ends a word.

No perception study backs the other stand-ins. They are the choice of this
project:

| IPA | Stand-in | Reason |
|---|---|---|
| `ʎ` before a vowel | `l` `j` | The same split as `ɲ`: a palatal is the alveolar sound with a palatal glide. |
| `c` `ɟ` before a vowel | `k` `j`, `g` `j` | The same split from the velar stops. |
| `ɲ` `ʎ` `c` `ɟ` in other positions | `n` `l` `k` `g` | English has no glide after the vowel of a syllable. |
| `ʁ` `ʀ` | `ɹ` | They fill the place of /r/ in French and German, so a word keeps its shape. By sound alone, `h` or `g` is closer. |
| `ʉ` `ɯ` | `u` | Same height as /u/. |
| `ɵ` `ᵿ` | `ʊ` | Rounded, between /ʊ/ and schwa. |
| `ɘ` | `ə` | Schwa is the nearest central vowel. |
| `ɤ` `ɞ` | `ʌ` | Mid vowels without a close English match. |
| `ɶ` | `ɑ` | Open, and rounding lowers the second formant toward /ɑ/. |
| `ᵻ` | `ɨ` | The same reduced vowel. |
| `ʈ` `ɖ` `ɳ` `ɭ` `ɽ` `ɻ` | `t` `d` `n` `l` `ɾ` `ɹ` | The retroflex sound at the nearest place. |
| `q` `ɢ` `ɴ` `ʟ` | `k` `g` `ŋ` `ɫ` | The nearest velar sound. |
| `ɸ` `β` `ʋ` `ⱱ` `ɱ` `ʙ` | `f` `v` `v` `v` `m` `b` | The nearest labial sound. |
| `ɕ` `ʂ` `ɧ`, `ʑ` `ʐ` | `ʃ`, `ʒ` | Sibilants behind the alveolar ridge. |
| `tɕ` `tʂ`, `dʑ` `dʐ` | `tʃ`, `dʒ` | The affricates of that group. |
| `χ` `ħ` `ʜ` `ɦ` | `h` | Like `x`: noise from the back of the mouth or the throat. |
| `ʕ` `ʢ` `ʡ` | `ʔ` | The nearest closure in the throat. |
| `ʝ` | `j` | Same place and voicing. |
| `ɣ` | `g` | Same place and voicing. |
| `ʍ` `ɥ` `ɰ` | `w` | English glides with a similar tongue or lip position. |
| `ɬ` `ɮ` `ɺ` | `l` `l` `ɾ` | The lateral, and the tap. |
| `ɓ` `ɗ` `ᶑ` `ʄ` `ɠ` `ʛ` | `b` `d` `d` `g` `g` `g` | The plain voiced stop. |
| `ʘ` `ǀ` `ǃ` `ǂ` `ǁ` | `k` | Every click has a velar closure. |

Sources:

1. Levy, E. S. (2009). Language experience and consonantal context effects on
   perceptual assimilation of French vowels by American-English learners of
   French. *JASA* 125(2), 1138-1152, Table 1. doi:10.1121/1.3050256
2. Strange, W., Levy, E. S. and Law, F. F. (2009). Cross-language categorization
   of French and German vowels by naive American listeners. *JASA* 126(3),
   1461-1476, Tables 1 and 4. doi:10.1121/1.3179666
3. Scott, J. H. G. and Darcy, I. (2023). Prosodic location modulates listeners'
   perception of novel German sounds. *Laboratory Phonology* 14(1), Tables 10 and
   11. doi:10.16995/labphon.6428
4. Stefanich, S. and Cabrelli, J. (2021). The effects of L1 English constraints on
   the acquisition of the L2 Spanish alveopalatal nasal. *Frontiers in Psychology*
   12, 640354. doi:10.3389/fpsyg.2021.640354

## Per-engine loss

The loss is structural, not tunable: the inventories were built for English.

| Feature | MacinTalk | DECtalk | SAM |
|---|---|---|---|
| Consonants | ~1:1 | ~1:1 | ~1:1 (no `/ʒ/`… present) |
| GA vowels | faithful | faithful | faithful |
| `ɑ` vs `ɒ` | collapse to one | collapse to one | collapse to one |
| `/ju/` | dedicated vowel | dedicated vowel | collapses to `u` |
| r-coloured vowels | `ɪɚ ɛɚ ɑɚ ɔɚ ʊɚ` distinct | `ɛɚ` reduces to `ER`; rest distinct | all collapse to `ER`/`AA`/`AO`/`UH` |
| Diacritics, `ː` and nasalization included | dropped | dropped | dropped |
| Sounds that English lacks | stand-in | stand-in | stand-in, `y` is `u` |

Measured segment fidelity on a General American word set, running each engine's
own front end and mapping its phonemes out to IPA and back
(`native -> IPA -> native`): MacinTalk **100%**, DECtalk **99%**, SAM **98.9%**.
Going the other way (`IPA -> native -> IPA`), SAM is the coarsest: `/ju/` and
every r-coloured vowel survive on the Klatt engines but collapse on SAM.

The summary strings are available at runtime as `pyretrotts.ipa.IPA_LOSS`.
