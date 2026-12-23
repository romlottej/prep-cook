# Parts made by others

The program uses these. They are installed by `uv`, not copied into this repository, except the fonts, the face finder and the speaker finder.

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
| [OpenCV](https://opencv.org) (only if you add a speech model) | Apache-2.0 | upright videos |
| [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) (included, `machine/data/yunet.onnx`) | MIT, see `machine/data/YUNET_LICENSE.txt` | finding faces for upright videos |
| [LR-ASD](https://github.com/Junhua-Liao/LR-ASD) by Junhua Liao and others (included, `machine/data/speaker.onnx`, converted to ONNX) | MIT, see `machine/data/SPEAKER_LICENSE.txt` | seeing who speaks, for upright videos |
| Labels of [AVA-ActiveSpeaker](https://research.google.com/ava/) by Google, with which that model was trained | CC BY 4.0 | not included |
| [ONNX Runtime](https://onnxruntime.ai) (comes with faster-whisper) | MIT | runs that model |
| [Ollama](https://ollama.com) (only if you install it) | MIT, its models have their own licences | picking the shorts |
| [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) (included) | SIL Open Font License 1.1, see `pages/fonts/OFL.txt` | type of the program |
| [Montserrat](https://github.com/JulietaUla/Montserrat) (included) | SIL Open Font License 1.1, see `machine/data/MONTSERRAT_OFL.txt` | captions and subtitles in the videos |

Only for the tests: pytest (MIT), pytest-xdist (MIT), httpx (BSD-3-Clause), playwright (Apache-2.0).
