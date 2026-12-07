# Optional Piper voice models — license and attribution register

LEEBKIT's default voice setting is **No voiceover**. The optional
`setup_vo.bat` installer installs Piper TTS 1.8.0 (GPL-3.0-or-later) as a
separate local process and offers only the two voice models listed below.
It downloads each upstream `MODEL_CARD` beside the model so the source terms
remain available on the user's machine.

The upstream Piper voice repository is MIT-licensed, but source recordings
have their own terms. Those dataset terms are checked separately. The Piper
runtime itself is GPL-3.0-or-later; it is installed separately and is not
bundled with LEEBKIT.

| Voice | Source recordings | Dataset terms | Commercial use |
|---|---|---|---|
| `en_US-kristin-medium` | LibriVox recordings; model card says recordings are public domain | Public domain | Allowed, subject to confirming individual source recordings are public domain |
| `en_GB-alba-medium` | Alba speech corpus, University of Edinburgh | CC BY 4.0 | Allowed with attribution |

## Kristin attribution

The upstream model card identifies the training recordings as LibriVox
public-domain recordings and links the training work to Bryce Beattie's
Piper voice project. Retain the downloaded `MODEL_CARD` with the model.

## Required attribution for Alba

Valentini-Botinhao, Cassia; Yamagishi, Junichi. (2019). *Alba speech corpus*,
[dataset]. University of Edinburgh. https://doi.org/10.7488/ds/2506.
Licensed under Creative Commons Attribution 4.0 International (CC BY 4.0).

Source record: https://datashare.ed.ac.uk/handle/10283/3270

## Explicitly excluded voices

- `en_US-lessac-medium`: its model card points to the Blizzard 2013 Lessac
  dataset, whose research licence limits use to research/exploration and
  expressly excludes commercial purposes. It is not installed by LEEBKIT.
- `en_US-ryan-high`: its model card identifies CC BY-NC-SA 4.0 source data,
  which is not suitable for a commercial-use-safe default. It is not installed.

Sources:
- Piper voice repository and model cards: https://huggingface.co/rhasspy/piper-voices
- Lessac research licence: https://www.cstr.ed.ac.uk/projects/blizzard/2013/lessac_blizzard2013/license.html
- Alba dataset record: https://datashare.ed.ac.uk/handle/10283/3270

Voice models are optional downloads, not bundled with the LEEBKIT repository.
Keep the downloaded model cards with the model files and re-check the terms
before adding any new voice.
