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

## Version 2 (scene-by-scene explainer)

    python3 animation/render_v2.py                 # -> output/venus_reel_v2.mp4
    python3 animation/render_v2.py --stills 9 25   # preview PNGs -> output/stills_v2/

One idea per scene: Earth's spin (day), Earth's orbit (year), Venus's slow backwards spin next to a mini Earth counting 243 spins, Venus's orbit, a YEAR-vs-DAY ring race with the birthday gag, and a closing day-vs-year bar chart. All cues are in `WORD` at the top of `render_v2.py`.

## Version 3 (paper cut-out style)

    python3 animation/render_v3.py                 # -> output/venus_reel_v3.mp4
    python3 animation/render_v3.py --stills 9 25   # preview PNGs -> output/stills_v3/

Same story and word cues as v2, redrawn as layered paper with soft drop shadows, dashed arrow paths, paper grain, parallax cloud banks, two small paper space probes, warm bokeh and stronger perspective swings. Colours live in `PALETTE` at the top of `render_v3.py` (sampled from the brand reference image).
