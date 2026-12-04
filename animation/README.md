# Venus reel animation

Renders `output/venus_reel_v1.mp4` (1080×1920, 30 fps, 45 s) from `STORYBOARD.md`, synced to `audio/voiceover.mp3`.

Requires Python 3 with `pycairo`, `numpy`, `Pillow`, `ffmpeg`, and the fonts Space Grotesk (Bold) and Inter.

    pip install pycairo
    python3 animation/render.py                    # full video
    python3 animation/render.py --stills 3 25 33   # preview PNGs at those seconds

To re-time to a new voiceover, edit the `T` table at the top of `render.py`.

## Camera and lens

- `CAM_KEYS` in `render.py` sets the camera: time, centre x/y, zoom, and perspective tilt. Positions are in storyboard units (360×640).
- Layers move at different speeds with the camera (parallax): stars 0.25, back bokeh 0.5, scene 1.0, front bokeh 1.6.
- `lens()` adds depth of field (stronger when zoomed in), perspective tilt and the vignette. Headlines sit on a flat layer on top, so they stay sharp and readable.
