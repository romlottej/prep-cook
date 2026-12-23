# Long Form Video Drafter

Turns the raw recordings of a talk, interview or podcast into a first cut, overnight, on your own PC.

Give it the cameras and the microphones. You get back:

- the talk, cut into as many parts as you ask for, with long pauses shortened
- cameras lined up by sound and switched by who speaks
- voices at the same loudness, the finished video at -14 LUFS
- a project for Premiere (FCP7 XML) with every camera synced under the cut, so you can swap any angle
- a short report: where to look first

Every version is kept. Nothing is uploaded, and your footage is only read, never changed.

## Install
1. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [ffmpeg](https://ffmpeg.org/download.html):
   - Windows: `winget install astral-sh.uv Gyan.FFmpeg`
   - Mac, with [Homebrew](https://brew.sh): `brew install uv ffmpeg-full` (the plain `ffmpeg` works too, but cannot convert HDR footage from an iPhone)
   - Linux: ffmpeg from your package manager, uv from its page
2. Download this repository and unpack it.
3. Double-click `start.bat` (Windows) or `start.command` (Mac). On Linux, run `./start.command`.

The first start downloads the rest and takes longer. On Linux the program window needs GTK or Qt, see the [pywebview page](https://pywebview.flowrl.com/guide/installation.html). Without it, the program opens in your browser. You can also ask for that with `--browser`. A browser hides where a dropped file is, so there you paste the path of the footage folder.

## Good to know
- **One microphone per person** gives the best camera switching. With one microphone for everybody it cannot tell who speaks, and changes cameras by time.
- Write the person's name beside their camera and their microphone, and "Wide" beside the wide shot.
- It works by fixed rules. It does not understand what is said, so it never decides what is interesting. You do.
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
