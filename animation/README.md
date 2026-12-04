# Venus reel animation

Renders `output/venus_reel_v1.mp4` (1080×1920, 30 fps, 45 s) from `STORYBOARD.md`, synced to `audio/voiceover.mp3`.

Requires Python 3 with `pycairo`, `ffmpeg`, and the fonts Space Grotesk (Bold) and Inter.

    pip install pycairo
    python3 animation/render.py                    # full video
    python3 animation/render.py --stills 3 25 33   # preview PNGs at those seconds

To re-time to a new voiceover, edit the `T` table at the top of `render.py`.
