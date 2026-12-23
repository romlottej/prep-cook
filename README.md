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
You need [Python 3.12 or newer](https://www.python.org/downloads/), [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/download.html).

    git clone <this repository>
    cd long-form-video-drafter
    uv run --extra window python -m machine.app

On Linux the program window also needs GTK or Qt, see the [pywebview page](https://pywebview.flowrl.com/guide/installation.html). Without it, this shows the same pages in your browser:

    uv run python -m machine.app --browser

## Good to know
- **One microphone per person** gives the best camera switching. With one microphone for everybody it cannot tell who speaks, and changes cameras by time.
- Write the person's name beside their camera and their microphone, and "Wide" beside the wide shot.
- It works by fixed rules. It does not understand what is said, so it never decides what is interesting. You do.
- B-roll, music and logos are put into bins in the project, not into the cut.

## Tested so far
Only with generated test clips on Linux: the automatic tests check every picture and the sound. **Not tested yet:** real footage, Windows, Mac, importing the project into Premiere or EDIUS.

## How it works
Everything is decided in one file, `edit.json`. The videos and the project are both made from it, so they match. The steps are in `machine/steps.py`, the editing rules in `machine/rules.py`.

    uv run pytest
