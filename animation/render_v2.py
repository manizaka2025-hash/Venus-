"""Venus reel v2: scene-by-scene explainer (no fixed split screen).

    python3 animation/render_v2.py                  # -> output/venus_reel_v2.mp4
    python3 animation/render_v2.py --stills 9 25    # preview PNGs -> output/stills_v2/

Reuses the palette, text helpers, bokeh and lens (DOF, perspective, vignette) from render.py.
All cue times are word times from animation/words.py (audio/voiceover.mp3).
"""
import argparse
import math
import os
import random
import subprocess
import sys

import cairo
import numpy as np
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as B  # noqa: E402
from render import (W, H, S, FPS, TOTAL, AUDIO, OUT, SPACE, EARTH, VENUS, SUN, TXT, MUTED, LINE,  # noqa: E402
                    GREEN, PILLBG, HEAD, BODY, hexc, clamp, prog, ease_io, ease_out, back_out, fade,
                    text, rrect, src, apply_cam, draw_bokeh, BOKEH_FRONT)

OCEAN, LAND, VEN_D, VEN_L = hexc("#2F7FE0"), hexc("#46C08A"), hexc("#D98E2E"), hexc("#F7C873")


def ease_in(u):
    return u * u * u


# ---------------------------------------------------------------- word cues
WORD = dict(
    planet=1.81, one_day=3.44, longer=4.06, whole_year=5.21, year=5.71,
    on_earth=6.82, earth=7.03, a_day=7.86, one_full_spin=8.31, spin=8.96, axis=9.79, twentyfour=10.96,
    a_year=12.62, one_full_trip=13.08, trip=13.71, sun=14.78, three=15.46, sixtyfive=16.32, days365=17.07,
    but=17.95, venus=18.35, things=19.32, strange=20.11,
    spins=21.58, slowly=21.99, rotation=23.58, two_h=25.45, fortythree=26.27, days243=26.6,
    its_trip=27.89, around=28.3, only=29.52, twentyfive=30.69, days225=31.57,
    so_venus=32.56, venus2=32.66, its_year=34.08, before=34.64, single_day=36.09,
    you=37.38, birthday=38.06, before2=38.78, day_ends=39.90,
    follow=40.72, more=41.19,
)
Wd = WORD

# ---------------------------------------------------------------- scenes & transitions
SCENES = [("hook", 0.0, 6.85), ("earth_globe", 6.55, 12.6), ("earth_orbit", 12.2, 18.1),
          ("venus_globe", 17.75, 28.0), ("venus_orbit", 27.6, 32.4), ("rings", 32.0, 40.85),
          ("bars", 40.45, 99)]
TRANS = [(6.55, 6.85, "push"), (12.2, 12.6, "pull"), (17.75, 18.1, "whip"),
         (27.6, 28.0, "pull"), (32.0, 32.4, "push"), (40.45, 40.85, "push")]

# camera shots: (start, arrive, cx, cy, zoom, tilt-x, tilt-y)
CAM_START = (180, 300, 0.94, 4.0, -2.5)
CAM_SHOTS = [
    (0.0, 6.4, 180, 300, 1.06, 2.5, -1.5),              # hook push-in
    (6.55, Wd["earth"], 180, 305, 1.00, 1.0, 2.0),      # "On EARTH"
    (8.0, Wd["spin"], 180, 300, 1.12, 1.0, 3.0),        # "one full SPIN"
    (9.4, Wd["axis"], 172, 285, 1.18, 2.0, 2.5),        # "AXIS"
    (10.4, Wd["twentyfour"], 180, 330, 1.04, 1.5, 1.0),  # "TWENTY-FOUR hours"
    (12.38, 13.2, 180, 300, 0.95, 9.0, -2.0),           # orbit plane
    (14.2, Wd["sun"], 180, 300, 1.12, 8.0, 2.0),        # "around the SUN"
    (15.3, Wd["sixtyfive"], 180, 325, 1.02, 6.0, 1.0),  # "SIXTY-FIVE days"
    (17.8, Wd["venus"], 180, 300, 1.02, -1.0, 2.0),     # "But on VENUS"
    (19.32, Wd["strange"], 176, 300, 1.12, 4.0, -5.0),  # "STRANGE": dutch tilt
    (21.3, Wd["slowly"], 180, 300, 1.08, -1.0, 2.5),    # "spins so SLOWLY"
    (24.4, Wd["two_h"], 180, 330, 1.02, 1.0, -1.0),     # "TWO hundred forty-three"
    (27.8, Wd["around"], 180, 300, 0.95, 9.0, -2.0),    # Venus orbit plane
    (29.5, Wd["twentyfive"], 180, 325, 1.02, 6.0, 1.0),  # "twenty-FIVE"
    (32.2, 32.6, 180, 320, 1.00, 2.0, -2.0),            # rings
    (Wd["before"], 35.25, 255, 335, 1.30, -1.5, 3.0),   # "before it FINISHES a single day" -> DAY ring
    (Wd["you"], Wd["birthday"], 112, 310, 1.30, -2.0, -3.0),  # "BIRTHDAY" -> YEAR ring + cake
    (Wd["before2"], 39.6, 255, 335, 1.30, -1.5, 3.0),   # "before the DAY ends" -> DAY ring
    (40.5, 41.0, 180, 320, 1.00, 0.0, 0.0),             # end card
    (41.2, 45.0, 180, 320, 1.04, 1.5, -1.0),
]


def camera(t):
    pose, held = CAM_START, 0.0
    for start, arrive, *target in CAM_SHOTS:
        if t >= arrive:
            pose, held = tuple(target), arrive
        elif t >= start:
            u = ease_io(prog(t, start, arrive))
            pose = tuple(x + (y - x) * u for x, y in zip(pose, target))
            held = None
            break
        else:
            break
    cx, cy, z, rx, ry = pose
    if held is not None:
        z *= 1 + 0.01 * min(t - held, 3.0)
    cx += 0.7 * math.sin(t * 0.9) + 0.35 * math.sin(t * 2.3 + 1.0)
    cy += 0.6 * math.sin(t * 0.7 + 2.0) + 0.3 * math.sin(t * 1.9)
    return dict(cx=cx, cy=cy, z=z, rx=rx, ry=ry)


# ---------------------------------------------------------------- globe
random.seed(3)
EARTH_FEATURES = [(lon, lat, w, h, LAND) for lon, lat, w, h in
                  [(10, 25, 0.38, 0.22), (40, -10, 0.22, 0.3), (120, 35, 0.45, 0.2), (150, -25, 0.25, 0.15),
                   (220, 15, 0.3, 0.35), (260, 45, 0.3, 0.12), (300, -20, 0.2, 0.25), (330, 50, 0.35, 0.1)]] + \
                 [(lon, lat, 0.5, 0.035, hexc("#FFFFFF", 0.55)) for lon, lat in
                  [(70, 10), (190, -35), (280, 30), (0, -45), (130, 55)]]
VENUS_FEATURES = [(random.uniform(0, 360), lat, random.uniform(0.5, 0.9), 0.07,
                   random.choice([VEN_L, hexc("#B87422", 0.6), hexc("#FFE1A6", 0.5)]))
                  for lat in (-55, -40, -25, -10, 5, 20, 35, 50) for _ in range(2)]


def draw_globe(cr, x, y, R, kind, spin, dirn=1, tilt=0.0, a=1.0, axis=0.0, marker=True, ring=None,
               darken=0.0, arrow=True, rim=None):
    base = OCEAN if kind == "earth" else VEN_D
    feats = EARTH_FEATURES if kind == "earth" else VENUS_FEATURES
    col = EARTH if kind == "earth" else VENUS
    cr.save()
    cr.translate(x, y)
    # progress ring
    if ring is not None:
        rr = R + 14
        cr.arc(0, 0, rr, 0, 2 * math.pi)
        src(cr, LINE, 0.6 * a)
        cr.set_line_width(4)
        cr.stroke()
        if ring > 0:
            a0 = -math.pi / 2
            if dirn > 0:
                cr.arc_negative(0, 0, rr, a0, a0 - 2 * math.pi * min(ring, 1))
            else:
                cr.arc(0, 0, rr, a0, a0 + 2 * math.pi * min(ring, 1))
            src(cr, col, a)
            cr.set_line_width(4)
            cr.set_line_cap(cairo.LINE_CAP_ROUND)
            cr.stroke()
    # axis behind
    cr.save()
    cr.rotate(math.radians(tilt))
    if axis > 0:
        L = R * 1.38
        cr.move_to(0, -L)
        cr.line_to(0, -L + 2 * L * axis)
        src(cr, TXT, 0.75 * a)
        cr.set_line_width(1.4)
        cr.set_dash([4, 3])
        cr.stroke()
        cr.set_dash([])
    # sphere body
    cr.arc(0, 0, R, 0, 2 * math.pi)
    cr.save()
    cr.clip()
    src(cr, base, a)
    cr.paint_with_alpha(1) if False else cr.paint()
    for lon, lat, w, h, c in feats:
        ang = math.radians(lon) + 2 * math.pi * spin * dirn
        ca = math.cos(ang)
        if ca < -0.05:
            continue
        px, py = R * math.sin(ang) * math.cos(math.radians(lat)), -R * math.sin(math.radians(lat))
        cr.save()
        cr.translate(px, py)
        cr.scale(max(0.02, w * R * max(ca, 0.04)), h * R)
        cr.arc(0, 0, 1, 0, 2 * math.pi)
        cr.restore()
        cr.set_source_rgba(c[0], c[1], c[2], c[3] * a * clamp(ca * 4))
        cr.fill()
    for k in range(12):                       # meridians
        ang = math.radians(k * 30) + 2 * math.pi * spin * dirn
        if math.cos(ang) <= 0:
            continue
        sx = math.sin(ang)
        cr.save()
        cr.scale(max(abs(sx), 0.002), 1)
        if sx >= 0:
            cr.arc(0, 0, R, -math.pi / 2, math.pi / 2)
        else:
            cr.arc(0, 0, R, math.pi / 2, 3 * math.pi / 2)
        cr.restore()
        cr.set_source_rgba(1, 1, 1, 0.16 * a * math.cos(ang))
        cr.set_line_width(0.8)
        cr.stroke()
    for lat in (-60, -30, 0, 30, 60):        # parallels
        yy, xx = -R * math.sin(math.radians(lat)), R * math.cos(math.radians(lat))
        cr.move_to(-xx, yy)
        cr.line_to(xx, yy)
        cr.set_source_rgba(1, 1, 1, (0.2 if lat == 0 else 0.1) * a)
        cr.set_line_width(0.8)
        cr.stroke()
    # marker (a little flag standing on the equator-ish)
    if marker:
        ang = 2 * math.pi * spin * dirn
        ca = math.cos(ang)
        if ca > 0:
            px, py = R * math.sin(ang) * math.cos(0.25), -R * math.sin(0.25)
            k = 0.4 + 0.6 * ca
            s_ = R / 95
            cr.set_source_rgba(1, 1, 1, a)
            cr.arc(px, py, 5 * s_ * k, 0, 2 * math.pi)
            cr.fill_preserve()
            src(cr, SPACE, a)
            cr.set_line_width(1.5 * s_)
            cr.stroke()
    cr.restore()  # clip
    cr.restore()  # tilt
    # sun-side lighting (sun to the left), in screen space
    cr.save()
    cr.arc(0, 0, R, 0, 2 * math.pi)
    cr.clip()
    g = cairo.LinearGradient(-R, 0, R, 0)
    g.add_color_stop_rgba(0.0, 1, 1, 1, 0.18 * a)
    g.add_color_stop_rgba(0.45, 1, 1, 1, 0.0)
    g.add_color_stop_rgba(0.62, 0, 0, 0, 0.35 * a)
    g.add_color_stop_rgba(1.0, 0, 0, 0, 0.7 * a)
    cr.set_source(g)
    cr.paint()
    rg = cairo.RadialGradient(0, 0, R * 0.7, 0, 0, R)
    rg.add_color_stop_rgba(0, 0, 0, 0, 0)
    rg.add_color_stop_rgba(1, 0, 0, 0, 0.35 * a)
    cr.set_source(rg)
    cr.paint()
    if darken:
        cr.set_source_rgba(SPACE[0], SPACE[1], SPACE[2], darken * a)
        cr.paint()
    cr.restore()
    if rim:                                   # rim light
        cr.arc(0, 0, R, math.radians(110), math.radians(250))
        src(cr, rim[0], rim[1] * a)
        cr.set_line_width(2.2)
        cr.stroke()
    # axis in front (lower half shows over sphere)
    if axis > 0:
        cr.save()
        cr.rotate(math.radians(tilt))
        L = R * 1.38
        y0 = max(-L, R * 0.0)
        y1 = -L + 2 * L * axis
        if y1 > R:
            cr.move_to(0, R)
            cr.line_to(0, y1)
            src(cr, TXT, 0.75 * a)
            cr.set_line_width(1.4)
            cr.set_dash([4, 3])
            cr.stroke()
            cr.set_dash([])
        cr.restore()
    # spin direction arrow
    if arrow:
        r = R + 26 if ring is not None else R + 12
        a1, a2 = math.radians(25), math.radians(75)
        cr.new_path()
        if dirn > 0:
            cr.arc_negative(0, 0, r, -a1, -a2)
            ang, tx, ty = a2, -math.sin(a2), -math.cos(a2)
        else:
            cr.arc(0, 0, r, -a2, -a1)
            ang, tx, ty = a1, math.sin(a1), math.cos(a1)
        ex, ey = r * math.cos(ang), -r * math.sin(ang)
        src(cr, TXT, 0.85 * a)
        cr.set_line_width(2)
        cr.stroke()
        nx, ny = -ty, tx
        cr.move_to(ex - 8 * tx + 4.5 * nx, ey - 8 * ty + 4.5 * ny)
        cr.line_to(ex, ey)
        cr.line_to(ex - 8 * tx - 4.5 * nx, ey - 8 * ty - 4.5 * ny)
        cr.set_line_join(cairo.LINE_JOIN_ROUND)
        cr.stroke()
    cr.restore()


def draw_sun(cr, x, y, r, a=1.0, t=0):
    for k, al in ((3.2, 0.06), (2.1, 0.12), (1.45, 0.22)):
        g = cairo.RadialGradient(x, y, r * 0.5, x, y, r * k)
        g.add_color_stop_rgba(0, SUN[0], SUN[1], SUN[2], al * a)
        g.add_color_stop_rgba(1, SUN[0], SUN[1], SUN[2], 0)
        cr.set_source(g)
        cr.arc(x, y, r * k, 0, 2 * math.pi)
        cr.fill()
    g = cairo.RadialGradient(x - r * 0.3, y - r * 0.3, 1, x, y, r)
    g.add_color_stop_rgba(0, 1, 0.97, 0.85, a)
    g.add_color_stop_rgba(1, SUN[0], SUN[1] * 0.85, SUN[2] * 0.5, a)
    cr.set_source(g)
    cr.arc(x, y, r * (1 + 0.02 * math.sin(t * 3)), 0, 2 * math.pi)
    cr.fill()


def pill(cr, x, y, label, value, color, a=1.0):
    cr.select_font_face(BODY, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(9)
    w1 = cr.text_extents(label).x_advance + 0.8 * (len(label) - 1)
    cr.select_font_face(HEAD, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(15)
    w2 = cr.text_extents("888").x_advance
    w = w1 + w2 + 34
    rrect(cr, x - w / 2, y - 15, w, 30, 15)
    src(cr, PILLBG, 0.92 * a)
    cr.fill_preserve()
    src(cr, color, 0.6 * a)
    cr.set_line_width(1)
    cr.stroke()
    text(cr, label, x - w / 2 + 14, y + 3.5, 9, MUTED, bold=True, alpha=a, spacing=0.8)
    text(cr, value, x - w / 2 + 20 + w1, y + 5.5, 15, TXT, font=HEAD, bold=True, alpha=a)


# ---------------------------------------------------------------- scene: hook
def sc_hook(cr, t):
    rim = 0.35 + 0.65 * fade(t, Wd["planet"], 0.8)
    draw_globe(cr, 180, 250, 92, "venus", 0.02 * t, dirn=-1, darken=0.72 - 0.25 * fade(t, Wd["planet"], 1.2),
               arrow=False, marker=False, rim=(VENUS, rim))
    qa = fade(t, Wd["planet"], 0.5) * (1 - fade(t, Wd["one_day"], 0.3))
    text(cr, "?", 180, 272, 64, VENUS, font=HEAD, bold=True, anchor="center", alpha=qa * 0.8)


# ---------------------------------------------------------------- scene: Earth day
def earth_day_spin(t):
    return ease_io(prog(t, Wd["one_full_spin"], 10.9))


def sc_earth_globe(cr, t):
    sp = earth_day_spin(t)
    # sun peeking from the left edge
    draw_sun(cr, -40, 300, 40, t=t)
    draw_globe(cr, 180, 300, 92, "earth", sp + 0.03 * prog(t, 6.5, Wd["one_full_spin"]), dirn=1, tilt=23.4,
               axis=ease_out(prog(t, Wd["axis"] - 0.5, Wd["axis"] + 0.3)), ring=sp)
    if t >= Wd["axis"]:
        text(cr, "AXIS", 236, 168, 9, TXT, bold=True, alpha=fade(t, Wd["axis"]), spacing=1.2)
    hrs = int(round(24 * sp))
    pill(cr, 180, 438, "HOURS", "%d" % hrs, EARTH, a=fade(t, Wd["one_full_spin"] - 0.3))
    text(cr, "DAY SIDE", 70, 425, 8, SUN, bold=True, anchor="center", alpha=0.0)


# ---------------------------------------------------------------- scene: orbit (Earth / Venus)
def orbit_pos(p, cx=180, cy=300, rx=128, ry=62):
    th = -math.pi / 2 + 2 * math.pi * p
    return cx + rx * math.cos(th), cy - ry * math.sin(th)


def draw_orbit(cr, t, kind, days, period, spin_rev, label_days):
    cx, cy, rx, ry = 180, 300, 128, 62
    col = EARTH if kind == "earth" else VENUS
    p = days / period
    # orbit path
    cr.save()
    cr.translate(cx, cy)
    cr.scale(rx, ry)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()
    src(cr, LINE)
    cr.set_line_width(1.2)
    cr.set_dash([3, 4])
    cr.stroke()
    cr.set_dash([])
    if p > 0:
        a0 = math.pi / 2           # cairo angle of the start point (bottom)
        cr.save()
        cr.translate(cx, cy)
        cr.scale(rx, ry)
        if p >= 1:
            cr.arc(0, 0, 1, 0, 2 * math.pi)
        else:
            cr.arc_negative(0, 0, 1, a0, a0 - 2 * math.pi * p)
        cr.restore()
        src(cr, col)
        cr.set_line_width(3)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.stroke()
    # start tick
    sx, sy = orbit_pos(0)
    cr.move_to(sx, sy - 8)
    cr.line_to(sx, sy + 8)
    src(cr, TXT, 0.6)
    cr.set_line_width(1.5)
    cr.stroke()
    text(cr, "START", sx, sy + 20, 7.5, MUTED, bold=True, anchor="center", spacing=1)
    px, py = orbit_pos(p % 1)
    behind = py < cy
    if behind:
        draw_globe(cr, px, py, 13, kind, spin_rev, dirn=1 if kind == "earth" else -1, arrow=False, marker=True)
    draw_sun(cr, cx, cy, 24, t=t)
    if not behind:
        draw_globe(cr, px, py, 13, kind, spin_rev, dirn=1 if kind == "earth" else -1, arrow=False, marker=True)
    if p >= 1:
        text(cr, "✓", sx + 16, sy - 10, 16, GREEN, bold=True, anchor="center", alpha=fade(t, label_days))
    pill(cr, 180, 412, "EARTH DAYS", "%d" % int(days), col)


def sc_earth_orbit(cr, t):
    days = 1 + 364 * ease_io(prog(t, Wd["one_full_trip"], Wd["days365"])) if t >= Wd["one_full_trip"] else 0
    draw_orbit(cr, t, "earth", days, 365, 2.2 * max(0, t - 12.2), Wd["days365"])


def sc_venus_orbit(cr, t):
    days = 225 * ease_io(prog(t, Wd["around"], Wd["days225"]))
    draw_orbit(cr, t, "venus", days, 225, days / 243, Wd["days225"])


# ---------------------------------------------------------------- scene: Venus globe
def venus_days(t):
    return 243 * ease_io(prog(t, Wd["spins"], 26.45))


def sc_venus_globe(cr, t):
    d = venus_days(t)
    draw_sun(cr, -40, 300, 40, t=t)
    # big VENUS word behind the planet
    text(cr, "VENUS", 180, 330, 92, VENUS, font=HEAD, bold=True, anchor="center",
         alpha=0.10 * fade(t, Wd["venus"], 0.6) * (1 - fade(t, Wd["spins"], 0.6)))
    on_day = fade(t, Wd["spins"] - 0.3, 0.5)
    draw_globe(cr, 180, 300, 96, "venus", 0.015 * max(0, t - 17.8) * (1 - on_day) + d / 243, dirn=-1, tilt=-3,
               axis=ease_out(prog(t, Wd["spins"] - 0.2, Wd["spins"] + 0.5)), ring=(d / 243) if on_day > 0 else None)
    if t >= Wd["strange"] - 0.1 and t < Wd["spins"]:
        text(cr, "it even spins backwards!", 180, 440, 10, VENUS, bold=True, anchor="center",
             alpha=fade(t, Wd["strange"] + 0.3) * (1 - fade(t, Wd["spins"] - 0.4, 0.3)), spacing=0.4)
    # mini Earth racing through its days
    if on_day > 0:
        a = on_day
        ex, ey = 302, 178
        draw_globe(cr, ex, ey, 20, "earth", 2.4 * max(0, t - Wd["spins"]) if d < 243 else 2.4 * (26.45 - Wd["spins"]),
                   dirn=1, tilt=23.4, a=a, arrow=False)
        text(cr, "EARTH", ex, ey + 34, 7.5, MUTED, bold=True, anchor="center", alpha=a, spacing=1)
        text(cr, "×%d spins" % int(d), ex, ey + 47, 10, EARTH, bold=True, anchor="center", alpha=a)
        pill(cr, 180, 440, "EARTH DAYS", "%d" % int(d), VENUS, a=a)


# ---------------------------------------------------------------- scene: race rings
def race_days(t):
    if t < Wd["before2"]:
        return 225 * ease_io(prog(t, Wd["venus2"], Wd["its_year"]))
    return 225 + 18 * ease_io(prog(t, Wd["before2"], Wd["day_ends"]))


CONF = [(random.uniform(-1, 1), random.uniform(-1.7, -0.5), random.choice([GREEN, VENUS, EARTH, TXT, SUN]),
         random.uniform(0, 6.28)) for _ in range(46)]


def draw_cake(cr, x, y, s, a):
    cr.save()
    cr.translate(x, y)
    cr.scale(s, s)
    rrect(cr, -26, -6, 52, 22, 4)              # base
    src(cr, hexc("#F27BA0"), a)
    cr.fill()
    rrect(cr, -26, -6, 52, 7, 3)               # icing
    src(cr, hexc("#FFF4E6"), a)
    cr.fill()
    rrect(cr, -18, -22, 36, 17, 4)             # top tier
    src(cr, hexc("#FFB3C8"), a)
    cr.fill()
    cr.rectangle(-1.5, -34, 3, 12)             # candle
    src(cr, TXT, a)
    cr.fill()
    cr.save()
    cr.translate(0, -38)
    cr.scale(3, 5)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()
    src(cr, SUN, a)
    cr.fill()
    cr.restore()


def ring_gauge(cr, x, y, r, p, col, a=1.0, ccw=True, done_flash=0.0):
    cr.arc(x, y, r, 0, 2 * math.pi)
    src(cr, LINE, 0.7 * a)
    cr.set_line_width(9)
    cr.stroke()
    if p > 0:
        a0 = -math.pi / 2
        if ccw:
            cr.arc_negative(x, y, r, a0, a0 - 2 * math.pi * min(1, p))
        else:
            cr.arc(x, y, r, a0, a0 + 2 * math.pi * min(1, p))
        src(cr, GREEN if p >= 1 else col, a)
        cr.set_line_width(9)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.stroke()
    if done_flash > 0:
        cr.arc(x, y, r + 10 * (1 - done_flash), 0, 2 * math.pi)
        cr.set_source_rgba(1, 1, 1, 0.6 * done_flash * a)
        cr.set_line_width(3)
        cr.stroke()


def sc_rings(cr, t):
    d = race_days(t)
    yp, dp = min(1, d / 225), min(1, d / 243)
    pill(cr, 180, 172, "EARTH DAYS", "%d" % int(d), VENUS)
    yx, dx_, yy, r = 98, 262, 330, 64
    # YEAR ring: mini orbit inside
    yflash = 1 - prog(t, Wd["its_year"], Wd["its_year"] + 0.6) if t >= Wd["its_year"] else 0
    ring_gauge(cr, yx, yy, r, yp, VENUS, done_flash=yflash)
    cr.arc(yx, yy, 38, 0, 2 * math.pi)
    src(cr, LINE)
    cr.set_line_width(1)
    cr.set_dash([2, 3])
    cr.stroke()
    cr.set_dash([])
    draw_sun(cr, yx, yy, 9, t=t)
    th = -math.pi / 2 - 2 * math.pi * yp
    draw_globe(cr, yx + 38 * math.cos(th), yy + 38 * math.sin(th), 7, "venus", 0, dirn=-1, arrow=False, marker=False)
    text(cr, "1 YEAR", yx, yy + r + 26, 13, TXT, font=HEAD, bold=True, anchor="center")
    text(cr, "✓ DONE" if yp >= 1 else "%d%%" % (yp * 100), yx, yy + r + 42, 10, GREEN if yp >= 1 else MUTED,
         bold=True, anchor="center")
    # DAY ring: spinning Venus inside
    dflash = 1 - prog(t, Wd["day_ends"], Wd["day_ends"] + 0.6) if t >= Wd["day_ends"] else 0
    pulse = Wd["its_year"] < t < Wd["day_ends"]
    ring_gauge(cr, dx_, yy, r, dp, VENUS, a=(0.65 + 0.35 * math.sin(t * 8)) if pulse else 1, ccw=False,
               done_flash=dflash)
    draw_globe(cr, dx_, yy, 40, "venus", dp, dirn=-1, arrow=False)
    text(cr, "1 DAY", dx_, yy + r + 26, 13, TXT, font=HEAD, bold=True, anchor="center")
    if dp >= 1:
        lab, c = "✓ DONE", GREEN
    elif t >= Wd["its_year"]:
        lab, c = "%d%% · STILL SPINNING%s" % (dp * 100, "." * (1 + int(t * 3) % 3)), VENUS
    else:
        lab, c = "%d%%" % (dp * 100), MUTED
    text(cr, lab, dx_, yy + r + 42, 10, c, bold=True, anchor="center")
    # birthday
    if t >= Wd["birthday"] - 0.1:
        k = back_out(prog(t, Wd["birthday"] - 0.1, Wd["birthday"] + 0.3))
        draw_cake(cr, yx, 248, max(0.01, k * 0.9), 1)
        text(cr, "HAPPY BIRTHDAY!", yx, 212 - 6 * (1 - k), 9, GREEN, bold=True, anchor="center", alpha=clamp(k),
             spacing=0.6)
        u = t - Wd["birthday"]
        for ddx, ddy, col, ph in CONF:
            ca = clamp(1 - u / 2.0)
            if ca <= 0:
                continue
            cr.save()
            cr.translate(yx + ddx * 80 * u, 240 + ddy * 80 * u + 70 * u * u)
            cr.rotate(ph + u * 8)
            cr.rectangle(-2.5, -1.2, 5, 2.4)
            src(cr, col, ca)
            cr.fill()
            cr.restore()


# ---------------------------------------------------------------- scene: comparison bars
def sc_bars(cr, t):
    x0, full = 70, 250
    text(cr, "MEASURED IN EARTH DAYS", 180, 178, 9, MUTED, bold=True, anchor="center", spacing=1.2,
         alpha=fade(t, Wd["follow"]))
    rows = [("EARTH", EARTH, [("DAY", 1, "1"), ("YEAR", 365, "365")], 205, Wd["follow"] + 0.1, "<"),
            ("VENUS", VENUS, [("DAY", 243, "243"), ("YEAR", 225, "225")], 320, Wd["follow"] + 0.5, ">")]
    for name, col, bars, y, t0, sign in rows:
        a = fade(t, t0)
        text(cr, name, 20, y, 14, col, font=HEAD, bold=True, alpha=a, spacing=2)
        for i, (lab, val, vs) in enumerate(bars):
            by = y + 16 + i * 32
            g = ease_out(prog(t, t0 + 0.15 * i, t0 + 0.15 * i + 0.7))
            w = max(4, full * val / 365 * g)
            text(cr, lab, 20, by + 14, 10, TXT, bold=True, alpha=a, spacing=0.8)
            rrect(cr, x0, by, w, 20, 6)
            src(cr, col, a * (1 if lab == "DAY" else 0.55))
            cr.fill()
            num = "%d" % round(val * g) if val > 1 else "1"
            if w > 60:
                text(cr, num, x0 + w - 8, by + 14.5, 12, SPACE, font=HEAD, bold=True, anchor="end", alpha=a)
            else:
                text(cr, num, x0 + w + 8, by + 14.5, 12, TXT, font=HEAD, bold=True, alpha=a)
        sa = fade(t, t0 + 0.9)
        text(cr, "DAY %s YEAR" % sign, 340, y, 12, col, font=HEAD, bold=True, anchor="end", alpha=sa)
    k = back_out(prog(t, Wd["follow"] + 1.3, Wd["follow"] + 1.7))
    if k > 0:
        cr.save()
        cr.translate(180, 455)
        cr.scale(max(k, 0.01), max(k, 0.01))
        text(cr, "1 DAY > 1 YEAR", 0, 0, 34, VENUS, font=HEAD, bold=True, anchor="center")
        text(cr, "ON VENUS", 0, -34, 11, MUTED, bold=True, anchor="center", spacing=2)
        cr.restore()


SCENE_FN = dict(hook=sc_hook, earth_globe=sc_earth_globe, earth_orbit=sc_earth_orbit, venus_globe=sc_venus_globe,
                venus_orbit=sc_venus_orbit, rings=sc_rings, bars=sc_bars)


def layers(t):
    out = []
    for name, a, b in SCENES:
        if not (a <= t < b):
            continue
        alpha, scale, dx = 1.0, 1.0, 0.0
        for t0, t1, kind in TRANS:
            if not (t0 <= t < t1):
                continue
            u = prog(t, t0, t1)
            outgoing = abs(b - t1) < 1e-6
            incoming = abs(a - t0) < 1e-6
            if kind == "push":
                if outgoing:
                    alpha, scale = 1 - u, 1 + 0.6 * ease_in(u)
                elif incoming:
                    alpha, scale = u, 0.75 + 0.25 * ease_out(u)
            elif kind == "pull":
                if outgoing:
                    alpha, scale = 1 - u, 1 - 0.55 * ease_out(u)
                elif incoming:
                    alpha, scale = u, 1.5 - 0.5 * ease_out(u)
            elif kind == "whip":
                if outgoing:
                    dx = -420 * ease_in(u)
                elif incoming:
                    dx = 420 * (1 - ease_out(u))
        out.append((name, alpha, scale, dx))
    return out


def whip_speed(t):
    for t0, t1, kind in TRANS:
        if kind == "whip" and t0 <= t < t1:
            return math.sin(math.pi * prog(t, t0, t1))
    return 0.0


# ---------------------------------------------------------------- overlay text (flat, sharp)
def cues(t):
    """(text, y, size, color, t_in, t_out, font)"""
    C = []
    # hook
    C += [("1 DAY", 410, 50, TXT, Wd["one_day"], 6.45, HEAD),
          (">", 452, 40, VENUS, Wd["longer"], 6.45, HEAD),
          ("1 YEAR?", 500, 40, TXT, Wd["whole_year"], 6.45, HEAD)]
    # headlines (top zone)
    H1, H2 = 104, 123
    C += [("ON EARTH", H1, 14.5, EARTH, Wd["on_earth"], Wd["a_day"]),
          ("1 DAY = 1 SPIN ON ITS AXIS", H1, 14.5, EARTH, Wd["a_day"], 12.4),
          ("1 YEAR = 1 TRIP AROUND THE SUN", H1, 14.5, EARTH, Wd["a_year"], 17.85),
          ("BUT ON VENUS…", H1, 14.5, VENUS, Wd["but"], Wd["spins"] - 0.1),
          ("THINGS GET STRANGE", H2, 14.5, TXT, Wd["strange"], Wd["spins"] - 0.1),
          ("IT SPINS SO SLOWLY…", H1, 14.5, VENUS, Wd["spins"], 27.7),
          ("ITS TRIP AROUND THE SUN?", H1, 14.5, VENUS, Wd["its_trip"], 32.1),
          ("SO VENUS FINISHES ITS YEAR…", H1, 14.5, VENUS, Wd["so_venus"], Wd["you"] - 0.1),
          ("…BEFORE A SINGLE DAY!", H2, 14.5, TXT, Wd["before"], Wd["you"] - 0.1),
          ("YOU COULD HAVE YOUR BIRTHDAY", H1, 14.5, GREEN, Wd["you"], 40.5),
          ("BEFORE THE DAY ENDS!", H2, 14.5, TXT, Wd["before2"], 40.5),
          ("FOLLOW FOR MORE", H1, 14.5, TXT, Wd["follow"], 99),
          ("WEIRD SPACE FACTS", H2, 14.5, VENUS, Wd["more"], 99)]
    C = [(c + (HEAD,)) if len(c) == 6 else c for c in C]
    # big numbers
    C += [("~24 HOURS", 500, 36, EARTH, Wd["twentyfour"], 12.3, HEAD),
          ("365 DAYS", 480, 36, EARTH, Wd["sixtyfive"], 17.85, HEAD),
          ("243 EARTH DAYS", 500, 30, VENUS, Wd["fortythree"], 27.7, HEAD),
          ("1 VENUS DAY =", 470, 11, MUTED, Wd["fortythree"] - 0.15, 27.7, BODY),
          ("225 EARTH DAYS", 480, 30, VENUS, Wd["twentyfive"], 32.1, HEAD),
          ("1 VENUS YEAR =", 450, 11, MUTED, Wd["twentyfive"] - 0.15, 32.1, BODY)]
    return C


def draw_overlay(cr, t):
    items = []
    for s_, y, size, col, t_in, t_out, font in cues(t):
        if t < t_in or t >= t_out:
            continue
        k = back_out(prog(t, t_in, t_in + (0.35 if size > 20 else 0.3)))
        a = clamp(prog(t, t_in, t_in + 0.2)) * (1 - prog(t, t_out - 0.25, t_out))
        items.append((s_, y, size, col, font, k, a))
    hv = max([a for s_, y, size, *_r, a in items if size < 20 and y < 140] + [0])
    if hv > 0:
        g = cairo.LinearGradient(0, 72, 0, 150)
        g.add_color_stop_rgba(0, *SPACE[:3], 0)
        g.add_color_stop_rgba(0.3, *SPACE[:3], 0.7 * hv)
        g.add_color_stop_rgba(0.75, *SPACE[:3], 0.7 * hv)
        g.add_color_stop_rgba(1, *SPACE[:3], 0)
        cr.set_source(g)
        cr.rectangle(0, 72, 360, 78)
        cr.fill()
    for s_, y, size, col, font, k, a in items:
        cr.save()
        if size > 20:
            cr.translate(180, y - size * 0.35)
            sc = 1.25 - 0.25 * k
            cr.scale(max(sc, 0.01), max(sc, 0.01))
            # soft shadow
            text(cr, s_, 0, size * 0.35 + 2, size, SPACE, font=font, bold=True, anchor="center", alpha=0.6 * a)
            text(cr, s_, 0, size * 0.35, size, col, font=font, bold=True, anchor="center", alpha=a)
        else:
            text(cr, s_, 180, y + 6 * (1 - ease_out(clamp(k))), size, col, font=font, bold=True, anchor="center",
                 alpha=a, spacing=0.4 if font == BODY else 0)
        cr.restore()
    fb = 1 - prog(t, 0, 0.3)
    if fb > 0:
        src(cr, SPACE, fb)
        cr.paint()


# ---------------------------------------------------------------- render
_SURF = {}


def glitch_amount(t):
    u = prog(t, Wd["strange"], Wd["strange"] + 0.45)
    return math.sin(math.pi * u) if 0 < u < 1 else 0.0


def frame(t):
    if not _SURF:
        _SURF["scene"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        _SURF["over"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    scene, over = _SURF["scene"], _SURF["over"]
    cam = camera(t)
    cr = cairo.Context(scene)
    cr.scale(S, S)
    B.draw_background(cr, t, cam)
    cr.save()
    apply_cam(cr, cam, 1.0)
    ws = whip_speed(t)
    for name, alpha, scale, dx in layers(t):
        cr.push_group()
        cr.translate(180 + dx, 320)
        cr.scale(scale, scale)
        cr.translate(-180, -320)
        SCENE_FN[name](cr, t)
        pat = cr.pop_group()
        if ws > 0.05:                      # motion-blur ghosts for the whip pan
            n = 6
            for k in range(n):
                cr.save()
                cr.translate(-ws * 9 * (k - n / 2), 0)
                cr.set_source(pat)
                cr.paint_with_alpha(alpha / n * 1.6)
                cr.restore()
        else:
            cr.set_source(pat)
            cr.paint_with_alpha(alpha)
    cr.restore()
    cr.save()
    apply_cam(cr, cam, 1.6)
    draw_bokeh(cr, BOKEH_FRONT, t)
    cr.restore()
    scene.flush()

    cr = cairo.Context(over)
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.scale(S, S)
    draw_overlay(cr, t)
    over.flush()
    data = B.lens(scene, over, cam)
    g = glitch_amount(t)
    if g > 0:                               # RGB split for "things get STRANGE"
        arr = np.frombuffer(data, np.uint8).reshape(H, W, 4).copy()
        sh = int(14 * g * (1 if int(t * 30) % 2 else -0.6))
        arr[..., 2] = np.roll(arr[..., 2], sh, axis=1)
        arr[..., 0] = np.roll(arr[..., 0], -sh, axis=1)
        data = arr.tobytes()
    return data


def _frame_i(i):
    return frame(i / FPS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float)
    ap.add_argument("--out", default=os.path.join(OUT, "venus_reel_v2.mp4"))
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if args.stills:
        d = os.path.join(OUT, "stills_v2")
        os.makedirs(d, exist_ok=True)
        for t in sorted(args.stills):
            Image.frombuffer("RGBA", (W, H), frame(t), "raw", "BGRA", 0, 1).convert("RGB").save(
                os.path.join(d, "t%05.2f.png" % t))
        return
    n = int(TOTAL * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", AUDIO, "-filter_complex", f"[1:a]apad=whole_dur={TOTAL}[a]", "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", str(TOTAL), "-movflags", "+faststart", args.out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    import multiprocessing as mp
    with mp.get_context("fork").Pool(args.jobs) as pool:
        for i, data in enumerate(pool.imap(_frame_i, range(n), chunksize=15)):
            ff.stdin.write(data)
            if i % 150 == 0:
                print(f"frame {i}/{n}", file=sys.stderr)
    ff.stdin.close()
    sys.exit(ff.wait())


if __name__ == "__main__":
    main()
