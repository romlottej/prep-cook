# Parts made by others

The program uses these. They are installed by `uv`, not copied into this repository, except the font.

| Part | Licence | Used for |
|---|---|---|
| [ffmpeg](https://ffmpeg.org) (you install it) | LGPL or GPL, depends on the build | reading, cutting and writing video |
| [numpy](https://numpy.org) | BSD-3-Clause and others | sound |
| [fastapi](https://fastapi.tiangolo.com) | MIT | local pages |
| [uvicorn](https://www.uvicorn.org) | BSD-3-Clause | local pages |
| [psutil](https://github.com/giampaolo/psutil) | BSD-3-Clause | pause |
| [platformdirs](https://github.com/tox-dev/platformdirs) | MIT | folder of the jobs |
| [pywebview](https://pywebview.flowrl.com) | BSD-3-Clause | program window |
| [faster-whisper](https://github.com/SYSTRAN/faster-whisper) (only if you add a speech model) | MIT | words from the speech |
| Speech models by [OpenAI](https://github.com/openai/whisper), converted for faster-whisper (downloaded by you) | MIT | words from the speech |
| [Montserrat](https://github.com/JulietaUla/Montserrat) (included) | SIL Open Font License 1.1, see `pages/fonts/OFL.txt` | type |

Only for the tests: pytest (MIT), pytest-xdist (MIT), httpx (BSD-3-Clause), playwright (Apache-2.0).
