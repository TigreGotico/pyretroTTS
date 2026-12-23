# Acoustic evaluation of the engines

The harness in `tools/evaluation/` compares the sound of each engine with natural speech and with the original synthesizers. It is a development tool and is not part of the installed package. It needs the standard library only.

These tests examine modules of an engine: a vowel table, a noise source, a duration rule. They do not measure intelligibility. EAGLES (Gibbon, Moore and Winski 1997) makes the same distinction between module tests and listener tests. Only the [listening test](#listening-test) can show how well people understand an engine.

## The tests

| Test | Measured | Reference | What it cannot show |
| :--- | :--- | :--- | :--- |
| Originals | Formants, pitch and duration of the control tracks, for the same phones | DECtalk, as ported | That a difference is a fault. ModernTalk uses the synthesizer of DECtalk with its own targets and rules. |
| Vowels | F1 to F3 in Bark at 20, 50 and 80% of the vowel in /hVd/ | 45 men and 48 women of Michigan (Hillenbrand et al. 1995) | Vowels of other dialects. In the men of this table, /æ/ and /ɛ/ have almost the same mean F1 at mid vowel (613 and 592 Hz). |
| Consonants | Spectral shape of the middle, the release and the transition, before five vowels | Five North American speakers of CMU ARCTIC (Kominek and Black 2003) | Place from one cue only. All three parts count together. |
| Prosody | Vowel durations and pitch of short phrases | Klatt's rules, via Festival, for durations | Naturalness. Contour distances agree weakly with listeners (Clark and Dusterhoff 1999), so the harness reports slopes and steps only. |

## Method

**Tracks, not formant trackers.** For the engines, formants come from the control values that drive the synthesizer. A formant tracker moves toward the strongest harmonic (Shadle, Nam and Whalen 2016), and these values have no such error. The natural vowels are measured values and do have it.

**One window and one band.** The engines have an 11025 Hz core. Natural and synthetic consonants pass through the same procedure: Hamming windows of 40 ms and 25 ms, critical bands from 100 to 5000 Hz, levels relative to the vowel. Spectral moments from this band are not comparable with values that Jongman, Wayland and Wong (2000) publish for a wider band.

**Channel.** The mean spectrum of all consonants of a speaker or an engine is subtracted from each of them. This removes the microphone, the room and the general tilt of the voice. It also hides a fault that is the same in every consonant.

**Matched context.** The natural consonants stand between a vowel and a full vowel, as in the words that the engines say. Before a reduced vowel, English /t/ and /d/ become a tap.

**Classification.** A linear discriminant holds the mean of each natural category and the natural spread within categories. Each phone of an engine gets the nearest category. It is inside the natural spread when 95% of the natural tokens are at least as far from their own mean.

**What counts as natural.** Each natural speaker gets a score from a classifier that never heard that speaker. The lower 95% prediction bound of these scores is the score to expect from one more speaker.

**Weak contrasts.** Speakers do not always separate /f/ and /θ/. The classifier of Jongman, Wayland and Wong (2000) got the place of 66% of the non-sibilant fricatives right, and of 88% of the sibilants. A confusion of these two is not a fault on its own.

**Test of the test.** `self_test.json` holds the control results. Natural speakers must reach the bound. DECtalk with every vowel as /ʌ/, DECtalk with every consonant as /h/, and natural vowels with shuffled names must not.

**Originals.** `originals.json` compares the ports with C builds: the sound of DECtalk sample by sample and the frames of MacinTalk value by value. `test/test_sam_oracle.py` does this for SAM.

## Results

@@TABLE@@

`baseline.json` holds every measurement, with the nearest category of each phone. `python -m tools.evaluation table tools/evaluation/baseline.json` prints this table.

@@FINDINGS@@

MacinTalk and SAM receive IPA through `say_ipa`, which gives each MacinTalk phone a fixed duration. The duration rules of the MacinTalk front end apply to text and are not part of these results.

## Run it

```bash
python -m tools.evaluation reference ARCTIC_FOLDER   # only to rebuild the natural consonants
python -m tools.evaluation self-test vowdata.dat
python -m tools.evaluation engines vowdata.dat
```

`vowdata.dat` is the measurement table of Hillenbrand et al. (1995). It states no licence for copies, so this repository does not contain it. The harness checks its SHA-256. `ARCTIC_FOLDER` has one folder for each speaker (`bdl`, `rms`, `jmk`, `slt`, `clb`) with the unpacked 0.95 release. `arctic_consonants.json` holds statistics derived from it, under the terms in `ARCTIC-COPYING`.

`test/test_evaluation.py` fails when the sound of an engine no longer matches the baseline. Run `engines` again after such a change.

## Listening test

`tools/evaluation/listening.py` prepares a blind test for people and counts the answers. It writes numbered sound files, an answer sheet without engine names, and a key.

```bash
python -m tools.evaluation.listening prepare words.tsv kit/ --seed 1 --natural recordings/
python -m tools.evaluation.listening score kit/key.csv answers_*.csv
```

Each line of `words.tsv` has a word, its IPA and the choices. This repository contains no word list. The Diagnostic Rhyme Test (Meister 1978) and the Modified Rhyme Test (House et al. 1963) are the usual lists.

Use at least 30 listeners (Wester, Valentini-Botinhao and Henter 2015) and include recordings of a person as a control.

## Sources

- Chodroff, E. and Wilson, C. 2017. Structure in talker-specific phonetic realization: Covariation of stop consonant VOT in American English. *Journal of Phonetics* 61:30-47.
- Clark, R. A. J. and Dusterhoff, K. E. 1999. Objective methods for evaluating synthetic intonation. *Eurospeech '99*.
- Festival Speech Synthesis System, CSTR, University of Edinburgh. `lib/klatt_durs.scm` and `src/modules/Duration/Klatt.cc`.
- Forrest, K., Weismer, G., Milenkovic, P. and Dougall, R. N. 1988. Statistical analysis of word-initial voiceless obstruents. *JASA* 84:115-124. Cited through Jongman et al. 2000.
- Gibbon, D., Moore, R. and Winski, R. (eds.) 1997. *Handbook of Standards and Resources for Spoken Language Systems* (EAGLES).
- Hillenbrand, J., Getty, L. A., Clark, M. J. and Wheeler, K. 1995. Acoustic characteristics of American English vowels. *JASA* 97(5):3099-3111.
- House, A. S., Williams, C. E., Hecker, M. H. L. and Kryter, K. D. 1963. *Psychoacoustic speech tests: A modified rhyme test*. ESD-TDR-63-403.
- Jongman, A., Wayland, R. and Wong, S. 2000. Acoustic characteristics of English fricatives. *JASA* 108(3):1252-1263.
- Kominek, J. and Black, A. W. 2003. *CMU ARCTIC databases for speech synthesis*. CMU-LTI-03-177.
- Meister, S. 1978. *The Diagnostic Rhyme Test (DRT): An Air Force Implementation*. RADC-TR-78-129.
- Shadle, C. H., Nam, H. and Whalen, D. H. 2016. Comparing measurement errors for formants in synthetic and natural vowels. *JASA* 139(2):713-727.
- Traunmüller, H. 1990. Analytical expressions for the tonotopic sensory scale. *JASA* 88(1):97-100.
- Wester, M., Valentini-Botinhao, C. and Henter, G. E. 2015. Are we using enough listeners? No! *Interspeech 2015*.
