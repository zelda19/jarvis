# Third-party software and license status

JARVIS installs [psutil](https://github.com/giampaolo/psutil) (BSD-3-Clause) and
[Rich](https://github.com/Textualize/rich) (MIT) as separate Python distributions.
Their installed distributions include their own license notices.

Optional integrations use separately installed [llama.cpp](https://github.com/ggml-org/llama.cpp),
[Piper](https://github.com/OHF-Voice/piper1-gpl),
[PipeWire](https://pipewire.org/), [eSpeak NG](https://github.com/espeak-ng/espeak-ng),
[Vosk](https://alphacephei.com/vosk/), and [systemd](https://systemd.io/).
Follow each project's terms. Model weights have their own terms: obtain
the exact model and its license from its distributor. No weights or audio
recording are included in the v0.3.0 release tree.

No project license was found for JARVIS itself. Public distribution remains
blocked pending the owner's license decision and review of historical
identity metadata, local paths, and previously tracked model/audio assets.
Removing files from the release tree does not remove them from Git history.
