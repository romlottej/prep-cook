# Prep Cook

Turns the raw recordings of a talk, interview or podcast into an editable draft, overnight, on your own PC. In a kitchen the prep cook does the cutting before the chef comes in.

**It does not replace the editor.** It does the slow part: syncing, switching cameras, shortening pauses, levelling voices. You open the draft as a project and spend your time on the details and the creative work. Every cut and every angle can be changed.

Give it the cameras and the microphones. You get back:

- the talk, cut into as many parts as you ask for, with long pauses shortened
- cameras lined up by sound and switched by who speaks
- voices at the same loudness, the finished video at -14 LUFS
- a project for Premiere (FCP7 XML) with every camera synced under the cut, so you can swap any angle
- a short report: where to look first. The same spots are markers in the project
- a subtitle editor that also finds swear words and bleeps them
- if you want, upright shorts and upright long parts as a starting point. In the project every original horizontal clip lies whole under them, so you can arrange them by hand

The program works without AI. If you want, you add AI models to it: one writes the subtitles, one helps to pick the shorts. They run on your PC. You can teach it with your own material.

Every version is kept. Nothing is uploaded, and your footage is only read, never changed.

## Install
1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [ffmpeg](https://ffmpeg.org/download.html):
   - Windows: `winget install astral-sh.uv Gyan.FFmpeg`
   - Mac, with [Homebrew](https://brew.sh): `brew install uv ffmpeg-full` (the plain `ffmpeg` works too, but cannot convert HDR footage from an iPhone)
   - Linux: ffmpeg from your package manager, uv from its page
2. Download this repository and unpack it.
3. Double-click `start.bat` (Windows) or `start.command` (Mac). On Linux, run `./start.command`.

The first start downloads the rest and takes longer. On Linux the program window needs GTK or Qt, see the [pywebview page](https://pywebview.flowrl.com/guide/installation.html). Without it, the program opens in your browser. You can also ask for that with `--browser`. A browser hides where a dropped file is, so there you paste the path of the footage folder.

## Subtitles and bleeps
Every finished version has a page for it. Type the subtitles, load an `.srt` file, or let a speech model write them. Each line has its own field, start and end.

- Swear words in Hungarian and English are flagged. Bleep one, or all of them. Any other word can be bleeped too: put the cursor in it and press "Bleep the word".
- You hear the bleep while you play the video. In the subtitles a bleeped word becomes `k****`.
- "Make the finished video" writes a new video with the bleeps, and with the subtitles in the picture if you want. The first video stays as it was.
- The subtitles are also in the package as `.srt`, for Premiere or YouTube. Beside the finished videos, in the folder `final`, there is the project once more: there the voices are silent under each bleep, and the bleeps lie on their own track.
- A new version of the job takes your corrections along.
- With a speech model the bleep sits on the spoken word. Without one its place is worked out from the length of the line, so listen to it once.

## AI models
None is included. Open "AI models" and press **"Find suitable AI models"**. The program looks at your memory, graphics card and free disk space, says what fits and why, and installs it if you say yes. Everything is downloaded once and then runs on your PC, without the internet. You can also choose yourself:

| Choice | Download | For |
|---|---|---|
| Automatic | | takes the best one your PC can carry |
| Small | 0.5 GB | older PCs. Quick, more mistakes |
| Medium | 1.5 GB | if Turbo does not work for your language |
| Turbo | 1.6 GB | 8 GB of memory. The best choice without a graphics card |
| Large | 3 GB | an NVIDIA card with 6 GB or more |
| My own | | any model made for [faster-whisper](https://github.com/SYSTRAN/faster-whisper), by its name on Hugging Face or its folder |

On a small four-core PC without a graphics card, one minute of Hungarian took 17 seconds with Small and 26 with Turbo. Turbo made clearly fewer mistakes, but names are often wrong with both. An NVIDIA card also needs the CUDA libraries, see [faster-whisper](https://github.com/SYSTRAN/faster-whisper#gpu). Without them the processor does the work, and the report says so.

Names it should know go under "Teach it".

**Shorts** need a speech model, because they are cut at whole sentences. Which moments are picked depends on what you have:

- With a language model it reads the talk. Install [Ollama](https://ollama.com/download), then press "Find suitable AI models": it suggests a size of [Gemma 4](https://ollama.com/library/gemma4) and downloads it. Any other model you have in Ollama works too. A bigger model picks better and needs a better PC; below 11 GB of memory none is suggested. Ollama's cloud models are never used, because they would upload the talk.
- Without one, fixed rules pick moments that start after a pause and have few gaps. They do not understand what is said.

**Upright videos.** The crop follows the person who speaks; where nobody can be seen, it follows what is sharp and moves. It stands still whenever it can. Tick "The long parts upright too" to get the whole talk 9:16. A finished horizontal video works as well: add it as the only camera, it is cropped at its own cuts.

The page "Crops" shows the shots where the program was not sure. Drag the bright part to where it should be. Your crops come along to a new version, and moving crops are keyframes in the project. It picks one person for each shot, also if the other one answers in it, and it does not see people from behind.

Their captions are corrected and bleeped on the subtitle page, like the long parts.

## Teach it with your own material
No model is trained by us, and the program does not train one either. It learns in three ways, all under "Teach it". Nothing leaves your PC.

1. **How you cut.** Give it finished videos of a client or show. It measures how long a shot stays and how long a pause may be, and cuts the next job that way. This works without AI.
2. **Names and words.** The speech model listens for the names you list. Words you correct in the subtitles are offered for the list.
3. **Your own speech model.** Tick "Every line is right" under a part you have corrected to its end. Those parts become a training folder: short sound files and `metadata.csv` with their text. Train with it on a PC with a strong graphics card, or with a service you trust:
   - Follow [Fine-tune Whisper](https://huggingface.co/blog/fine-tune-whisper) by Hugging Face. Load the folder with `load_dataset("audiofolder", data_dir="your folder")`. The text is in the column `transcription`.
   - Convert the result: `ct2-transformers-converter --model my-model --output_dir my-model-ct2 --copy_files tokenizer.json preprocessor_config.json`
   - In the program choose "AI models", "My own", and give the path of `my-model-ct2`.

   A few minutes of speech will not make a better model; plan for hours. Use only voices of people who agreed to it.

## Let an AI agent drive it
Every button is also a tool for an agent, through [MCP](https://modelcontextprotocol.io). You can have the program open and watch, or leave it closed.

For Claude Code, with the folder of this program:

    claude mcp add prep-cook -- uv run --directory /path/to/prep-cook python -m machine.agent

Other agents take the same command in their MCP settings. An agent without MCP uses the shell: `uv run python -m machine.agent --tools` lists everything, `--call jobs` runs one tool.

The agent works on this PC only and can do what you can do with the buttons. Footage is never changed and versions are never deleted. If the agent itself runs in the cloud, what it reads goes there: file names, subtitles, and the pictures it looks at.

## Good to know
- **One microphone per person** gives the best camera switching. With one microphone for everybody it cannot tell who speaks, and changes cameras by time.
- Write the person's name beside their camera and their microphone, and "Wide" beside the wide shot.
- The long cut is made by fixed rules. They do not understand what is said, so they never decide what is interesting. You do.
- Two people recorded on the left and right side of one file count as one microphone. Split it first: `ffmpeg -i both.wav -af "pan=mono|c0=c0" left.wav -af "pan=mono|c0=c1" right.wav`
- The PC stays awake while a job runs. The videos are 1920x1080 at most.
- HDR footage from phones is turned into normal colours in the videos. In the project it stays as it was shot.
- B-roll, music and logos are put into bins in the project, not into the cut.

## Tested so far
- The automatic tests check every picture and the sound of generated clips. They run on Windows, Mac and Linux.
- Short 4K originals from an iPhone (HDR, upright) and a DJI camera, on Linux.
- One short and one upright part with captions from a real handheld interview, the short picked by the fixed rules. The Small model made many mistakes in that outdoor Hungarian talk.
- A made-up talk of two hours: lined up, speakers found and cut in under 20 seconds on a small four-core PC, with 1 GB of memory. Making the videos takes much longer: 14 seconds of 4K took 20 to 40 seconds there.

**Not tested yet:** a real shoot with several cameras, shorts picked by a real language model, training your own speech model, the program window on Windows and Mac, and importing the project, with its moving crops, into Premiere or EDIUS.

## How it works
Everything is decided in one file, `edit.json`. The videos and the project are both made from it, so they match. The steps are in `machine/steps.py`, the editing rules in `machine/rules.py`.

    uv run pytest

## Licence
[MIT](LICENSE). The parts made by others are listed in [THIRD_PARTY.md](THIRD_PARTY.md).
