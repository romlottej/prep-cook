# Long Form Video Drafter

Turns the raw recordings of a talk, interview or podcast into a first cut, overnight, on your own PC.

Give it the cameras and the microphones. You get back:

- the talk, cut into as many parts as you ask for, with long pauses shortened
- cameras lined up by sound and switched by who speaks
- voices at the same loudness, the finished video at -14 LUFS
- a project for Premiere (FCP7 XML) with every camera synced under the cut, so you can swap any angle
- a short report: where to look first
- a subtitle editor that also finds swear words and bleeps them

The program works without AI. If you want, you add a speech model to it, and it writes the subtitles for you.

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
- The subtitles are also in the package as `.srt`, for Premiere or YouTube. The bleeps are only in the finished video, not in the project file.
- With a speech model the bleep sits on the spoken word. Without one its place is worked out from the length of the line, so listen to it once.

## AI models
None is included. Open "AI models" in the program, choose one and press "Install it". It is downloaded once and then runs on your PC, without the internet.

| Choice | Download | For |
|---|---|---|
| Automatic | | takes the best one your PC can carry |
| Small | 0.5 GB | older PCs. Quick, more mistakes |
| Medium | 1.5 GB | 8 GB of memory |
| Turbo | 1.6 GB | 8 GB of memory. The best choice without a graphics card |
| Large | 3 GB | an NVIDIA card with 6 GB or more |
| My own | | any model made for [faster-whisper](https://github.com/SYSTRAN/faster-whisper), by its name on Hugging Face or its folder |

On a small four-core PC without a graphics card, one minute of Hungarian took 17 seconds with Small and 26 with Turbo. Turbo made clearly fewer mistakes, but names are often wrong with both. An NVIDIA card also needs the CUDA libraries, see [faster-whisper](https://github.com/SYSTRAN/faster-whisper#gpu). Without them the processor does the work, and the report says so.

## Good to know
- **One microphone per person** gives the best camera switching. With one microphone for everybody it cannot tell who speaks, and changes cameras by time.
- Write the person's name beside their camera and their microphone, and "Wide" beside the wide shot.
- The cut is made by fixed rules. The program does not understand what is said, so it never decides what is interesting. You do.
- Two people recorded on the left and right side of one file count as one microphone. Split it first: `ffmpeg -i both.wav -af "pan=mono|c0=c0" left.wav -af "pan=mono|c0=c1" right.wav`
- The PC stays awake while a job runs. The videos are 1920x1080 at most.
- HDR footage from phones is turned into normal colours in the videos. In the project it stays as it was shot.
- B-roll, music and logos are put into bins in the project, not into the cut.

## Tested so far
- The automatic tests check every picture and the sound of generated clips. They run on Windows, Mac and Linux.
- Short 4K originals from an iPhone (HDR, upright) and a DJI camera, on Linux.
- A made-up talk of two hours: lined up, speakers found and cut in under 20 seconds on a small four-core PC, with 1 GB of memory. Making the videos takes much longer: 14 seconds of 4K took 20 to 40 seconds there.

**Not tested yet:** a real shoot with several cameras, the program window on Windows and Mac, and importing the project into Premiere or EDIUS.

## How it works
Everything is decided in one file, `edit.json`. The videos and the project are both made from it, so they match. The steps are in `machine/steps.py`, the editing rules in `machine/rules.py`.

    uv run pytest
