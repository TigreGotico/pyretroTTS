# pyretroTTS documentation

pyretroTTS holds standalone Python ports of the classic speech synthesizers, the "robot voices" of 1980s and 1990s computing.

| Page | Contents |
| :--- | :--- |
| [The three engines, compared](engines.md) | How MacinTalk, DECtalk and SAM turn English into sound with small tables and integer arithmetic. |
| [Two synthesizers, one ancestor](history.md) | The common research origin of the two formant synthesizers. |
| [Architecture](architecture.md) | The MacinTalk engine: Apple's Klatt-derived formant synthesizer. |
| [Arithmetic precision](precision.md) | The fixed-point arithmetic of the MacinTalk synthesizer. |
| [DECtalk engine](dectalk.md) | The Python port of the DECtalk synthesizer in `pyretrotts/dectalk/`. |
| [Porting the real DECtalk engine to Python](dectalk-port-plan.md) | The plan to port the DECtalk engine. |
| [SAM, the shipped engine](sam.md) | The bit-exact port of SAM (Software Automatic Mouth) in `pyretrotts/sam/`. |
| [Adding SAM as a third engine](sam-port-plan.md) | The port plan for SAM. |
| [Creating a voice](creating-voices.md) | How DECtalk and this port turn a set of about 70 numbers into a speaking voice. |
| [Modern mode](modern-mode.md) | The plan for a mode beside the bit-exact classic mode. |
