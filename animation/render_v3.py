"""Venus reel v3: paper cut-out style.

    python3 animation/render_v3.py                 # -> output/venus_reel_v3.mp4
    python3 animation/render_v3.py --stills 9 25   # preview PNGs -> output/stills_v3/

Same story, word cues, scene order and transitions as render_v2.py, redrawn as layered
paper: flat cut shapes with soft drop shadows, dashed arrow paths, paper texture,
parallax cloud banks, two small paper space probes, warm bokeh and tilting camera.
Palette sampled from the brand reference image (change PALETTE below to retune).
"""
import argparse
import math
import os
import random
import subprocess
import sys

import cairo
import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render as B          # noqa: E402
import render_v2 as V2      # noqa: E402
from render import (W, H, S, FPS, TOTAL, AUDIO, OUT, HEAD, BODY, hexc, clamp, prog, ease_io, ease_out,  # noqa: E402
                    back_out, fade, text, rrect, apply_cam, draw_bokeh)

Wd = V2.WORD

# ---------------------------------------------------------------- palette (from the reference image)
PALETTE = dict(
    bg="#2A6A60", bg_dark="#1F554D", bg_light="#347A6E",
    cream="#F4E5C4", sand="#E4CE9D", peach="#E8C79A", paper="#EEECE0",
    sun="#F3D042", sun_orange="#EFA62D", sun_deep="#E2852B",
    turq="#47B2AC", sea="#449382", sea_dark="#17474B", mint="#8FD3C6",
    green="#9AAE4E", olive="#7C833F", leaf="#486433",
    ink="#17474B", pink="#EF9A8F",
)
P = {k: hexc(v) for k, v in PALETTE.items()}
SHADOW = (0.04, 0.16, 0.15)


def c(name, a=1.0):
    r, g, b, _ = P[name]
    return (r, g, b, a)


def setc(cr, col, a=1.0):
    cr.set_source_rgba(col[0], col[1], col[2], col[3] * a)


# ---------------------------------------------------------------- paper primitives
SHADOW_PASSES = ((0.7, 1.0, 0.16), (1.5, 2.1, 0.10), (2.6, 3.6, 0.06), (3.8, 5.2, 0.035))


def paper(cr, build, col, a=1.0, lift=1.0, bbox=None):
    """Fill the shape made by build(cr) as a paper cut-out with a soft drop shadow."""
    cr.save()
    if bbox:
        x, y, w, h = bbox
        cr.rectangle(x - 4, y - 4, w + 14 * lift + 8, h + 18 * lift + 8)
        cr.clip()
    cr.push_group()
    cr.set_source_rgb(0, 0, 0)
    build(cr)
    cr.fill()
    pat = cr.pop_group()
    for dx, dy, al in SHADOW_PASSES:
        cr.save()
        cr.translate(dx * lift, dy * lift)
        cr.set_source_rgba(*SHADOW, al * a)
        cr.mask(pat)
        cr.restore()
    setc(cr, col, a)
    cr.mask(pat)
    cr.restore()


def disc(cr, x, y, r, col, a=1.0, lift=1.0):
    for dx, dy, al in SHADOW_PASSES:
        cr.arc(x + dx * lift, y + dy * lift, r, 0, 2 * math.pi)
        cr.set_source_rgba(*SHADOW, al * a)
        cr.fill()
    cr.arc(x, y, r, 0, 2 * math.pi)
    setc(cr, col, a)
    cr.fill()


def cloud_path(cr, x, y, w, h):
    """Flat-bottomed paper cloud (like the reference), x,y = bottom-left."""
    r1, r2, r3 = h * 0.55, h * 0.85, h * 0.62
    cr.rectangle(x + r1 * 0.6, y - h * 0.5, w - r1 * 0.6 - r3 * 0.6, h * 0.5)
    cr.new_sub_path()
    cr.arc(x + r1, y - r1, r1, 0, 2 * math.pi)
    cr.new_sub_path()
    cr.arc(x + w * 0.42, y - r2, r2, 0, 2 * math.pi)
    cr.new_sub_path()
    cr.arc(x + w - r3, y - r3, r3, 0, 2 * math.pi)
    cr.new_sub_path()
    cr.arc(x + w * 0.68, y - h * 0.6, h * 0.55, 0, 2 * math.pi)
    cr.rectangle(x + r1, y - r1, w - r1 - r3, r1)


def cloud(cr, x, y, w, h, col, a=1.0, lift=1.0):
    paper(cr, lambda cr: cloud_path(cr, x, y, w, h), col, a, lift, bbox=(x, y - h * 1.8, w, h * 1.8))


def dashed_arc(cr, x, y, rx, ry, a0, a1, col, a=1.0, width=2.0, neg=False, dash=(5, 4)):
    cr.save()
    cr.translate(x, y)
    cr.scale(rx, ry)
    (cr.arc_negative if neg else cr.arc)(0, 0, 1, a0, a1)
    cr.restore()
    cr.set_dash(list(dash))
    cr.set_line_width(width)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    setc(cr, col, a)
    cr.stroke()
    cr.set_dash([])


def arrowhead(cr, x, y, ang, size, col, a=1.0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(ang)
    cr.move_to(size, 0)
    cr.line_to(-size * 0.7, size * 0.75)
    cr.line_to(-size * 0.35, 0)
    cr.line_to(-size * 0.7, -size * 0.75)
    cr.close_path()
    setc(cr, col, a)
    cr.fill()
    cr.restore()


def card(cr, cx, cy, s_, size, fg, bg, a=1.0, font=HEAD, pad=(12, 7), lift=1.0, radius=10):
    cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
    cr.set_font_size(size)
    ext = cr.text_extents(s_)
    w, h = ext.x_advance + 2 * pad[0], size * 0.95 + 2 * pad[1]
    paper(cr, lambda cr: rrect(cr, cx - w / 2, cy - h / 2, w, h, radius), bg, a, lift,
          bbox=(cx - w / 2, cy - h / 2, w, h))
    text(cr, s_, cx, cy + size * 0.36, size, fg, font=font, bold=True, anchor="center", alpha=a)
    return w, h


def sparkle(cr, x, y, r, col, a):
    cr.move_to(x, y - r)
    for k in range(4):
        ang = -math.pi / 2 + (k + 0.5) * math.pi / 2
        cr.line_to(x + r * 0.28 * math.cos(ang), y + r * 0.28 * math.sin(ang))
        ang2 = -math.pi / 2 + (k + 1) * math.pi / 2
        cr.line_to(x + r * math.cos(ang2), y + r * math.sin(ang2))
    cr.close_path()
    setc(cr, col, a)
    cr.fill()


# ---------------------------------------------------------------- paper sun (like the reference)
def star_path(cr, x, y, r_in, r_out, n, rot):
    for i in range(2 * n):
        rr = r_out if i % 2 == 0 else r_in
        ang = rot + i * math.pi / n
        (cr.move_to if i == 0 else cr.line_to)(x + rr * math.cos(ang), y + rr * math.sin(ang))
    cr.close_path()


def paper_sun(cr, x, y, r, t, a=1.0):
    rot = t * 0.15
    paper(cr, lambda cr: star_path(cr, x, y, r * 1.1, r * 1.75, 12, rot), c("sun_orange"), a, 1.2,
          bbox=(x - r * 1.8, y - r * 1.8, r * 3.6, r * 3.6))
    paper(cr, lambda cr: star_path(cr, x, y, r * 1.05, r * 1.42, 12, rot + math.pi / 12), c("sun"), a, 1.0,
          bbox=(x - r * 1.5, y - r * 1.5, r * 3, r * 3))
    disc(cr, x, y, r * 1.08, c("sun_deep"), a, 1.0)
    disc(cr, x, y, r * 0.98, c("sun_orange"), a, 0.8)
    disc(cr, x, y, r * 0.8, c("sun"), a, 0.8)


# ---------------------------------------------------------------- paper planets
random.seed(5)
EARTH_LAND = [(10, 22, 0.42, 0.26), (45, -12, 0.25, 0.32), (120, 30, 0.5, 0.22), (150, -28, 0.28, 0.16),
              (215, 12, 0.34, 0.36), (262, 44, 0.34, 0.13), (300, -18, 0.24, 0.26), (335, 52, 0.38, 0.1)]
EARTH_CLOUDS = [(70, 8), (190, -38), (285, 30), (0, -48), (130, 58)]
VENUS_BANDS = [(random.uniform(0, 360), lat, random.uniform(0.55, 0.95), random.choice(["sand", "cream", "peach"]))
               for lat in (-52, -36, -20, -4, 12, 28, 44, 58) for _ in range(2)]


def blob(cr, x, y, w, h, seed):
    """Irregular rounded paper blob."""
    rnd = random.Random(seed)
    n = 9
    pts = []
    for i in range(n):
        ang = 2 * math.pi * i / n
        k = 0.75 + 0.35 * rnd.random()
        pts.append((x + w * k * math.cos(ang), y + h * k * math.sin(ang)))
    cr.move_to((pts[0][0] + pts[-1][0]) / 2, (pts[0][1] + pts[-1][1]) / 2)
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        cr.curve_to(p0[0], p0[1], p0[0], p0[1], (p0[0] + p1[0]) / 2, (p0[1] + p1[1]) / 2)
    cr.close_path()


def paper_planet(cr, x, y, R, kind, spin, dirn=1, tilt=0.0, a=1.0, axis=0.0, flag=True, path=None,
                 lift=1.0, arrow=True):
    earth = kind == "earth"
    rims = (("sea_dark", 1.13), ("sea", 1.06)) if earth else (("sun_deep", 1.13), ("sun_orange", 1.06))
    # dashed spin path with progress + arrowhead
    if path is not None:
        rr = R * 1.32
        dashed_arc(cr, x, y, rr, rr, 0, 2 * math.pi, c("cream"), 0.35 * a, 2.0)
        if path > 0:
            a0 = -math.pi / 2
            a1 = a0 - 2 * math.pi * min(path, 1) * (1 if dirn > 0 else -1)
            dashed_arc(cr, x, y, rr, rr, a0, a1, c("cream"), a, 3.0, neg=dirn > 0, dash=(7, 5))
            if path < 1:
                tang = a1 + (-math.pi / 2 if dirn > 0 else math.pi / 2)
                arrowhead(cr, x + rr * math.cos(a1), y + rr * math.sin(a1), tang, 7, c("cream"), a)
    # axis (back part)
    if axis > 0:
        cr.save()
        cr.translate(x, y)
        cr.rotate(math.radians(tilt))
        L = R * 1.5
        cr.move_to(0, -L)
        cr.line_to(0, -L + 2 * L * axis)
        cr.set_dash([5, 4])
        cr.set_line_width(2)
        setc(cr, c("cream"), 0.9 * a)
        cr.stroke()
        cr.set_dash([])
        if axis >= 1:
            arrowhead(cr, 0, -L - 2, -math.pi / 2, 6, c("cream"), a)
        cr.restore()
    for name, k in rims:
        disc(cr, x, y, R * k, c(name), a, lift * (1.3 if k > 1.1 else 0.8))
    base = c("turq") if earth else c("sun_orange")
    disc(cr, x, y, R, base, a, 0.8 * lift)
    cr.save()
    cr.arc(x, y, R, 0, 2 * math.pi)
    cr.clip()
    cr.translate(x, y)
    cr.rotate(math.radians(tilt))
    feats = ([(lon, lat, w, h, "green", i) for i, (lon, lat, w, h) in enumerate(EARTH_LAND)] +
             [(lon, lat, 0.45, 0.05, "paper", 50 + i) for i, (lon, lat) in enumerate(EARTH_CLOUDS)]) if earth else \
            [(lon, lat, w, 0.075, col, 80 + i) for i, (lon, lat, w, col) in enumerate(VENUS_BANDS)]
    for lon, lat, w, h, col, sd in feats:
        ang = math.radians(lon) + 2 * math.pi * spin * dirn
        ca = math.cos(ang)
        if ca < -0.05:
            continue
        px, py = R * math.sin(ang) * math.cos(math.radians(lat)), -R * math.sin(math.radians(lat))
        ww, hh = max(0.02, w * R * max(ca, 0.05)), h * R
        al = a * clamp(ca * 4)
        if col in ("paper", "cream", "sand", "peach") or not earth:
            rrect(cr, px - ww, py - hh, 2 * ww, 2 * hh, hh)
            for dx, dy, sa in SHADOW_PASSES[:2]:
                pass
            setc(cr, c(col), al)
            cr.fill()
        else:
            for dx, dy, sa in SHADOW_PASSES[:3]:
                blob(cr, px + dx * 0.6, py + dy * 0.6, ww, hh, sd)
                cr.set_source_rgba(*SHADOW, sa * al)
                cr.fill()
            blob(cr, px, py, ww, hh, sd)
            setc(cr, c("green"), al)
            cr.fill()
            blob(cr, px - ww * 0.15, py - hh * 0.1, ww * 0.55, hh * 0.5, sd + 7)
            setc(cr, c("olive"), al * 0.9)
            cr.fill()
    # flag marker on the surface
    if flag:
        ang = 2 * math.pi * spin * dirn
        ca = math.cos(ang)
        if ca > 0:
            px, py = R * math.sin(ang) * 0.95, -R * 0.2
            k = (0.45 + 0.55 * ca) * R / 90
            cr.save()
            cr.translate(px, py)
            cr.scale(k, k)
            cr.move_to(0, 0)
            cr.line_to(0, -22)
            cr.set_line_width(2.2)
            setc(cr, c("ink"), a)
            cr.stroke()
            cr.move_to(0, -22)
            cr.line_to(14, -17)
            cr.line_to(0, -12)
            cr.close_path()
            setc(cr, c("pink"), a)
            cr.fill()
            cr.arc(0, 0, 3, 0, 2 * math.pi)
            setc(cr, c("ink"), a)
            cr.fill()
            cr.restore()
    cr.restore()
    # night side: darker paper crescent (sun on the left)
    cr.save()
    cr.arc(x, y, R, 0, 2 * math.pi)
    cr.clip()
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.rectangle(x - R, y - R, 2 * R, 2 * R)
    cr.arc(x - R * 0.42, y - R * 0.08, R * 1.12, 0, 2 * math.pi)
    cr.set_source_rgba(*SHADOW, 0.32 * a)
    cr.fill()
    cr.set_fill_rule(cairo.FILL_RULE_WINDING)
    cr.arc(x - R * 0.35, y - R * 0.4, R * 0.28, 0, 2 * math.pi)
    cr.set_source_rgba(1, 1, 1, 0.12 * a)
    cr.fill()
    cr.restore()
    # axis (front part)
    if axis > 0:
        cr.save()
        cr.translate(x, y)
        cr.rotate(math.radians(tilt))
        L = R * 1.5
        y1 = -L + 2 * L * axis
        if y1 > R:
            cr.move_to(0, R)
            cr.line_to(0, y1)
            cr.set_dash([5, 4])
            cr.set_line_width(2)
            setc(cr, c("cream"), 0.9 * a)
            cr.stroke()
            cr.set_dash([])
        cr.restore()


# ---------------------------------------------------------------- probes (2 decorative paper space probes)
def probe(cr, x, y, s_, rot, a=1.0):
    cr.save()
    cr.translate(x, y)
    cr.rotate(rot)
    cr.scale(s_, s_)
    for sx in (-1, 1):                                   # solar panels
        cr.move_to(sx * 7, 0)
        cr.line_to(sx * 13, 0)
        cr.set_line_width(1.6)
        setc(cr, c("ink"), a)
        cr.stroke()
        paper(cr, lambda cr, sx=sx: cr.rectangle(13 if sx > 0 else -37, -7, 24, 14), c("turq"), a, 0.6)
        for gx in range(1, 4):
            xx = (13 + gx * 6) if sx > 0 else (-37 + gx * 6)
            cr.move_to(xx, -7)
            cr.line_to(xx, 7)
            cr.set_line_width(0.8)
            setc(cr, c("sea_dark"), 0.6 * a)
            cr.stroke()
    paper(cr, lambda cr: rrect(cr, -8, -9, 16, 18, 3), c("sand"), a, 0.8)     # body
    cr.rectangle(-8, -2, 16, 3)
    setc(cr, c("sun_orange"), a)
    cr.fill()
    paper(cr, lambda cr: (cr.arc(0, -15, 8, math.pi, 2 * math.pi), cr.close_path()), c("cream"), a, 0.6)  # dish
    cr.move_to(0, -15)
    cr.line_to(0, -24)
    cr.set_line_width(1.2)
    setc(cr, c("ink"), a)
    cr.stroke()
    cr.arc(0, -24, 1.8, 0, 2 * math.pi)
    setc(cr, c("pink"), a)
    cr.fill()
    cr.restore()


def probe_track(t, t0, t1, p0, p1, wob):
    u = prog(t, t0, t1)
    x = p0[0] + (p1[0] - p0[0]) * u
    y = p0[1] + (p1[1] - p0[1]) * u + wob * math.sin(u * math.pi * 2)
    return x, y, u


def draw_probes(cr, t):
    for t0, t1, p0, p1, wob, s_ in ((0.0, 7.0, (390, 150), (-60, 165), 10, 0.75),
                                   (18.4, 40.5, (-60, 545), (410, 470), -14, 0.85)):
        if not (t0 <= t < t1):
            continue
        x, y, u = probe_track(t, t0, t1, p0, p1, wob)
        a = clamp(u * 12) * clamp((1 - u) * 12)
        # dashed trail behind (reference style)
        cr.move_to(x, y)
        for k in range(1, 14):
            xx, yy, _ = probe_track(t - k * 0.25, t0, t1, p0, p1, wob)
            cr.line_to(xx, yy)
        cr.set_dash([3, 4])
        cr.set_line_width(1.4)
        setc(cr, c("cream"), 0.45 * a)
        cr.stroke()
        cr.set_dash([])
        probe(cr, x, y, s_, 0.25 * math.sin(t * 0.8) + (0.3 if p1[0] < p0[0] else -0.3), a)


# ---------------------------------------------------------------- background (parallax paper layers)
random.seed(21)
SPARKLES = [(random.uniform(0, 360), random.uniform(60, 600), random.uniform(2, 4.5), random.uniform(0, 6.28))
            for _ in range(26)]
TOP_CLOUDS = [(-30, 40, 130, 34, "cream"), (120, 18, 110, 28, "sand"), (230, 50, 150, 38, "paper"),
              (-50, 88, 100, 26, "peach"), (280, 100, 120, 30, "cream")]
BOTTOM_BANK = [  # (x, y, w, h, colour, depth)
    (-60, 640, 260, 90, "sand", 0.55), (150, 650, 280, 100, "peach", 0.55),
    (-40, 665, 220, 80, "paper", 0.75), (170, 670, 240, 86, "cream", 0.75),
    (60, 690, 260, 70, "paper", 0.95)]
WARM_BOKEH = [(random.uniform(-60, 420), random.uniform(-80, 720), random.uniform(10, 30),
               random.choice([c("cream"), c("sun"), c("paper"), c("mint")]), random.uniform(0.05, 0.12),
               random.uniform(0, 6.28), random.uniform(0.15, 0.35)) for _ in range(20)]
FRONT_BOKEH = [(x, random.uniform(-20, 660), random.uniform(30, 58), random.choice([c("cream"), c("sun"), c("paper")]),
                random.uniform(0.05, 0.1), random.uniform(0, 6.28), random.uniform(0.1, 0.25))
               for x in [random.choice([random.uniform(-40, 30), random.uniform(330, 400)]) for _ in range(8)]]


def draw_background(cr, t, cam):
    g = cairo.RadialGradient(180, 300, 40, 180, 320, 460)
    g.add_color_stop_rgba(0, *P["bg_light"][:3], 1)
    g.add_color_stop_rgba(0.6, *P["bg"][:3], 1)
    g.add_color_stop_rgba(1, *P["bg_dark"][:3], 1)
    cr.set_source(g)
    cr.paint()
    cr.save()
    apply_cam(cr, cam, 0.3)
    for x, y, r, ph in SPARKLES:
        sparkle(cr, x, y, r * (0.8 + 0.2 * math.sin(t * 2 + ph)), c("cream"), 0.55 + 0.25 * math.sin(t * 1.5 + ph))
    cr.restore()
    cr.save()
    apply_cam(cr, cam, 0.5)
    draw_bokeh(cr, WARM_BOKEH, t)
    cr.restore()
    cr.save()
    apply_cam(cr, cam, 0.65)
    for i, (x, y, w, h, col) in enumerate(TOP_CLOUDS):
        cloud(cr, x + 6 * math.sin(t * 0.25 + i), y, w, h, c(col), 1, 0.8)
    draw_probes(cr, t)
    cr.restore()


def draw_front(cr, t, cam):
    for x, y, w, h, col, depth in BOTTOM_BANK:
        cr.save()
        apply_cam(cr, cam, depth + 0.6)
        cloud(cr, x + 8 * math.sin(t * 0.3 + depth * 5), y, w, h, c(col), 1, 1.4)
        cr.restore()
    cr.save()
    apply_cam(cr, cam, 1.7)
    draw_bokeh(cr, FRONT_BOKEH, t)
    cr.restore()


# ---------------------------------------------------------------- scenes
def sc_hook(cr, t):
    rise = ease_out(prog(t, 0.0, 2.6))
    y = 420 - 150 * rise
    paper_planet(cr, 180, y, 88, "venus", 0.02 * t, dirn=-1, flag=False)
    for i, (x, yy, w, h, col) in enumerate([(-30, 430, 200, 70, "sand"), (170, 440, 220, 76, "peach"),
                                            (-20, 470, 240, 70, "paper"), (140, 480, 260, 80, "cream")]):
        cloud(cr, x + 5 * math.sin(t * 0.5 + i), yy, w, h, c(col), 1, 1.2)
    qa = fade(t, Wd["planet"], 0.4) * (1 - fade(t, Wd["one_day"] - 0.2, 0.3))
    if qa > 0:
        k = back_out(prog(t, Wd["planet"], Wd["planet"] + 0.4))
        cr.save()
        cr.translate(180, y)
        cr.scale(max(k, 0.01), max(k, 0.01))
        disc(cr, 0, 0, 30, c("cream"), qa, 1.2)
        text(cr, "?", 0, 15, 42, c("ink"), font=HEAD, bold=True, anchor="center", alpha=qa)
        cr.restore()


def sc_earth_globe(cr, t):
    sp = ease_io(prog(t, Wd["one_full_spin"], 10.9))
    paper_sun(cr, -30, 210, 34, t)
    paper_planet(cr, 180, 300, 90, "earth", sp + 0.03 * prog(t, 6.5, Wd["one_full_spin"]), dirn=1, tilt=23.4,
                 axis=ease_out(prog(t, Wd["axis"] - 0.5, Wd["axis"] + 0.3)), path=sp)
    if t >= Wd["axis"]:
        card(cr, 262, 172, "AXIS", 9, c("ink"), c("cream"), fade(t, Wd["axis"]), font=BODY, pad=(7, 4), radius=6)
    a = fade(t, Wd["one_full_spin"] - 0.3)
    card(cr, 180, 448, "HOURS  %d" % int(round(24 * sp)), 13, c("ink"), c("cream"), a)


def orbit_xy(p, cx=180, cy=300, rx=128, ry=62):
    th = -math.pi / 2 + 2 * math.pi * p
    return cx + rx * math.cos(th), cy - ry * math.sin(th)


def draw_orbit(cr, t, kind, days, period, spin_rev, done_t):
    cx, cy, rx, ry = 180, 300, 128, 62
    p = days / period
    dashed_arc(cr, cx, cy, rx, ry, 0, 2 * math.pi, c("cream"), 0.3, 1.6, dash=(4, 5))
    if p > 0:
        a0 = math.pi / 2
        a1 = a0 - 2 * math.pi * min(p, 1)
        dashed_arc(cr, cx, cy, rx, ry, a0, a1, c("cream"), 1, 3, neg=True, dash=(8, 5))
    sx, sy = orbit_xy(0)
    card(cr, sx, sy + 26, "START", 8, c("ink"), c("sand"), 1, font=BODY, pad=(6, 3), radius=5)
    px, py = orbit_xy(p % 1)
    behind = py < cy
    dirn = 1 if kind == "earth" else -1
    if behind:
        paper_planet(cr, px, py, 15, kind, spin_rev, dirn=dirn, flag=True, lift=0.6)
    paper_sun(cr, cx, cy, 24, t)
    if not behind:
        paper_planet(cr, px, py, 15, kind, spin_rev, dirn=dirn, flag=True, lift=0.6)
    if 0 < p < 1:     # arrowhead just ahead of the planet
        th = -math.pi / 2 + 2 * math.pi * p
        ang = math.atan2(-ry * math.cos(th), -rx * math.sin(th))
        ax, ay = orbit_xy(p + 0.035)
        arrowhead(cr, ax, ay, ang, 6, c("cream"))
    if p >= 1:
        k = back_out(prog(t, done_t, done_t + 0.35))
        cr.save()
        cr.translate(sx + 22, sy - 12)
        cr.scale(max(k, 0.01), max(k, 0.01))
        disc(cr, 0, 0, 11, c("green"), 1, 1)
        text(cr, "✓", 0, 5, 14, c("paper"), bold=True, anchor="center")
        cr.restore()
    card(cr, 180, 412, "EARTH DAYS  %d" % int(days), 13, c("ink"), c("cream"))


def sc_earth_orbit(cr, t):
    days = 1 + 364 * ease_io(prog(t, Wd["one_full_trip"], Wd["days365"])) if t >= Wd["one_full_trip"] else 0
    draw_orbit(cr, t, "earth", days, 365, 2.2 * max(0, t - 12.2), Wd["days365"])


def sc_venus_orbit(cr, t):
    days = 225 * ease_io(prog(t, Wd["around"], Wd["days225"]))
    draw_orbit(cr, t, "venus", days, 225, days / 243, Wd["days225"])


def sc_venus_globe(cr, t):
    d = V2.venus_days(t)
    paper_sun(cr, -30, 210, 34, t)
    on_day = fade(t, Wd["spins"] - 0.3, 0.5)
    paper_planet(cr, 180, 300, 94, "venus", 0.015 * max(0, t - 17.8) * (1 - on_day) + d / 243, dirn=-1, tilt=-3,
                 axis=ease_out(prog(t, Wd["spins"] - 0.2, Wd["spins"] + 0.5)),
                 path=(d / 243) if on_day > 0 else None)
    if Wd["strange"] - 0.1 <= t < Wd["spins"]:
        a = fade(t, Wd["strange"] + 0.3) * (1 - fade(t, Wd["spins"] - 0.4, 0.3))
        card(cr, 180, 448, "it even spins backwards!", 10, c("ink"), c("peach"), a, font=BODY, pad=(9, 5))
    if on_day > 0:
        ex, ey = 300, 176
        paper_planet(cr, ex, ey, 21, "earth",
                     2.4 * (min(t, 26.45) - Wd["spins"]) if t > Wd["spins"] else 0, dirn=1, tilt=23.4,
                     a=on_day, flag=True, lift=0.6)
        card(cr, ex, ey + 40, "EARTH ×%d" % int(d), 10, c("ink"), c("cream"), on_day, font=BODY, pad=(7, 4),
             radius=6)
        card(cr, 180, 448, "EARTH DAYS  %d" % int(d), 13, c("ink"), c("cream"), on_day)


def dial(cr, x, y, r, p, col, ccw, a=1.0, flash=0.0, pulse=1.0):
    disc(cr, x, y, r + 12, c("paper"), a, 1.4)
    disc(cr, x, y, r + 5, c("cream"), a, 0.6)
    cr.arc(x, y, r - 4, 0, 2 * math.pi)
    setc(cr, c("bg"), a)
    cr.fill()
    dashed_arc(cr, x, y, r + 1, r + 1, 0, 2 * math.pi, c("sand"), a, 6, dash=(1, 7))
    if p > 0:
        a0 = -math.pi / 2
        a1 = a0 + 2 * math.pi * min(1, p) * (-1 if ccw else 1)
        cr.new_path()
        (cr.arc_negative if ccw else cr.arc)(x, y, r + 1, a0, a1)
        cr.set_line_width(8)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        setc(cr, c("green") if p >= 1 else col, a * pulse)
        cr.stroke()
    if flash > 0:
        cr.arc(x, y, r + 14 + 10 * (1 - flash), 0, 2 * math.pi)
        cr.set_line_width(3)
        setc(cr, c("paper"), 0.8 * flash * a)
        cr.stroke()


CONF = [(random.uniform(-1, 1), random.uniform(-1.7, -0.5), random.choice(["sun", "pink", "turq", "cream", "green"]),
         random.uniform(0, 6.28)) for _ in range(40)]


def draw_cake(cr, x, y, s_, a):
    cr.save()
    cr.translate(x, y)
    cr.scale(s_, s_)
    paper(cr, lambda cr: rrect(cr, -28, -6, 56, 24, 5), c("pink"), a, 1.2)
    paper(cr, lambda cr: rrect(cr, -28, -8, 56, 8, 4), c("paper"), a, 0.6)
    paper(cr, lambda cr: rrect(cr, -19, -26, 38, 19, 5), c("peach"), a, 1.0)
    paper(cr, lambda cr: rrect(cr, -19, -28, 38, 7, 3), c("cream"), a, 0.5)
    paper(cr, lambda cr: cr.rectangle(-2, -42, 4, 15), c("turq"), a, 0.5)
    cr.save()
    cr.translate(0, -47)
    cr.scale(3.2, 5.5)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()
    setc(cr, c("sun"), a)
    cr.fill()
    cr.restore()


def sc_rings(cr, t):
    d = V2.race_days(t)
    yp, dp = min(1, d / 225), min(1, d / 243)
    card(cr, 180, 172, "EARTH DAYS  %d" % int(d), 13, c("ink"), c("cream"))
    yx, dx_, yy, r = 98, 262, 330, 58
    yflash = 1 - prog(t, Wd["its_year"], Wd["its_year"] + 0.6) if t >= Wd["its_year"] else 0
    dial(cr, yx, yy, r, yp, c("sun"), True, flash=yflash)
    dashed_arc(cr, yx, yy, 34, 34, 0, 2 * math.pi, c("cream"), 0.5, 1.2, dash=(3, 4))
    paper_sun(cr, yx, yy, 9, t)
    th = -math.pi / 2 - 2 * math.pi * yp
    paper_planet(cr, yx + 34 * math.cos(th), yy + 34 * math.sin(th), 7, "venus", 0, dirn=-1, flag=False, lift=0.5)
    card(cr, yx, yy + r + 34, "1 YEAR", 13, c("ink"), c("cream"))
    text(cr, "✓ DONE" if yp >= 1 else "%d%%" % (yp * 100), yx, yy + r + 60, 10,
         c("green") if yp >= 1 else c("cream"), bold=True, anchor="center")
    dflash = 1 - prog(t, Wd["day_ends"], Wd["day_ends"] + 0.6) if t >= Wd["day_ends"] else 0
    pulse = (0.6 + 0.4 * math.sin(t * 8)) if Wd["its_year"] < t < Wd["day_ends"] else 1
    dial(cr, dx_, yy, r, dp, c("sun_orange"), False, flash=dflash, pulse=pulse)
    paper_planet(cr, dx_, yy, 36, "venus", dp, dirn=-1, lift=0.7)
    card(cr, dx_, yy + r + 34, "1 DAY", 13, c("ink"), c("cream"))
    if dp >= 1:
        lab, col = "✓ DONE", c("green")
    elif t >= Wd["its_year"]:
        lab, col = "%d%% · STILL SPINNING%s" % (dp * 100, "." * (1 + int(t * 3) % 3)), c("sun")
    else:
        lab, col = "%d%%" % (dp * 100), c("cream")
    text(cr, lab, dx_, yy + r + 60, 10, col, bold=True, anchor="center")
    if t >= Wd["birthday"] - 0.1:
        k = back_out(prog(t, Wd["birthday"] - 0.1, Wd["birthday"] + 0.3))
        draw_cake(cr, yx, 252, max(0.01, k * 0.85), 1)
        card(cr, yx, 206 - 6 * (1 - k), "HAPPY BIRTHDAY!", 9, c("ink"), c("sun"), clamp(k), font=BODY, pad=(7, 4),
             radius=6)
        u = t - Wd["birthday"]
        for ddx, ddy, col, ph in CONF:
            ca = clamp(1 - u / 2.0)
            if ca <= 0:
                continue
            cr.save()
            cr.translate(yx + ddx * 80 * u, 240 + ddy * 80 * u + 70 * u * u)
            cr.rotate(ph + u * 8)
            cr.rectangle(-3, -1.5, 6, 3)
            setc(cr, c(col), ca)
            cr.fill()
            cr.restore()


def sc_bars(cr, t):
    x0, full = 72, 250
    paper(cr, lambda cr: rrect(cr, 10, 160, 340, 220, 16), c("paper"), fade(t, Wd["follow"] - 0.2), 1.6)
    text(cr, "MEASURED IN EARTH DAYS", 180, 182, 9, c("sea"), bold=True, anchor="center", spacing=1.2,
         alpha=fade(t, Wd["follow"]))
    rows = [("EARTH", "turq", "sea", [("DAY", 1), ("YEAR", 365)], 210, Wd["follow"] + 0.1, "<"),
            ("VENUS", "sun_orange", "sand", [("DAY", 243), ("YEAR", 225)], 300, Wd["follow"] + 0.5, ">")]
    for name, col1, col2, bars, y, t0, sign in rows:
        a = fade(t, t0)
        text(cr, name, 24, y, 13, c("ink"), font=HEAD, bold=True, alpha=a, spacing=2)
        text(cr, "DAY %s YEAR" % sign, 336, y, 11, c(col1 if name == "VENUS" else "sea"), font=HEAD, bold=True,
             anchor="end", alpha=fade(t, t0 + 0.9))
        for i, (lab, val) in enumerate(bars):
            by = y + 12 + i * 30
            g = ease_out(prog(t, t0 + 0.15 * i, t0 + 0.15 * i + 0.7))
            w = max(5, full * val / 365 * g)
            text(cr, lab, 24, by + 14, 9.5, c("ink"), bold=True, alpha=a, spacing=0.8)
            paper(cr, lambda cr, w=w, by=by: rrect(cr, x0, by, w, 20, 6), c(col1 if lab == "DAY" else col2), a, 0.9,
                  bbox=(x0, by, w, 20))
            num = "%d" % round(val * g) if val > 1 else "1"
            if w > 60:
                text(cr, num, x0 + w - 8, by + 14.5, 12, c("ink"), font=HEAD, bold=True, anchor="end", alpha=a)
            else:
                text(cr, num, x0 + w + 8, by + 14.5, 12, c("ink"), font=HEAD, bold=True, alpha=a)
    k = back_out(prog(t, Wd["follow"] + 1.3, Wd["follow"] + 1.7))
    if k > 0:
        cr.save()
        cr.translate(180, 440)
        cr.scale(max(k, 0.01), max(k, 0.01))
        card(cr, 0, 0, "1 DAY > 1 YEAR", 28, c("ink"), c("sun"), 1, pad=(16, 10), lift=1.6, radius=14)
        text(cr, "ON VENUS", 0, -32, 10, c("cream"), bold=True, anchor="center", spacing=2)
        cr.restore()


SCENE_FN = dict(hook=sc_hook, earth_globe=sc_earth_globe, earth_orbit=sc_earth_orbit, venus_globe=sc_venus_globe,
                venus_orbit=sc_venus_orbit, rings=sc_rings, bars=sc_bars)

# camera: same word cues as v2, with stronger perspective swings
V2.CAM_SHOTS = [(a, b, x, y, z, rx * 1.7, ry * 1.8) for a, b, x, y, z, rx, ry in V2.CAM_SHOTS]
V2.CAM_START = (180, 300, 0.94, 7.0, -4.5)


# ---------------------------------------------------------------- overlay (flat paper cards)
def draw_overlay(cr, t):
    for s_, y, size, col, t_in, t_out, font in V2.cues(t):
        if t < t_in or t >= t_out:
            continue
        k = back_out(prog(t, t_in, t_in + 0.35))
        a = clamp(prog(t, t_in, t_in + 0.15)) * (1 - prog(t, t_out - 0.25, t_out))
        big = size > 20
        cr.save()
        cr.translate(180, y - (size * 0.35 if big else 4))
        sc = (1.25 - 0.25 * k) if big else 1.0
        cr.scale(max(sc, 0.01), max(sc, 0.01))
        if not big:
            cr.translate(0, 6 * (1 - ease_out(clamp(k))))
        bg, fg = ("sun", "ink") if big else ("cream", "ink")
        if font == BODY:                       # small lead-in label ("1 VENUS DAY =")
            text(cr, s_, 0, 4, size, c("cream"), font=BODY, bold=True, anchor="center", alpha=a, spacing=0.6)
        else:
            card(cr, 0, 0, s_, size * (0.82 if big else 0.92), c(fg), c(bg), a, pad=(14, 8) if big else (10, 5),
                 lift=1.4 if big else 1.0, radius=12 if big else 8)
        cr.restore()
    fb = 1 - prog(t, 0, 0.3)
    if fb > 0:
        setc(cr, c("bg_dark"), fb)
        cr.paint()


# ---------------------------------------------------------------- post: lens + paper grain
B.SPACE_BGRA = tuple(int(v * 255) for v in (P["bg_dark"][2], P["bg_dark"][1], P["bg_dark"][0])) + (255,)
B.VIGNETTE = (1 - 0.38 * B._smooth(0.5, 1.35, B._D))[..., None]
_rng = np.random.default_rng(4)
_n = Image.fromarray((_rng.random((H // 2, W // 2)) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
_f = Image.fromarray((_rng.random((H // 8, W // 2)) * 255).astype(np.uint8)).resize((W // 2, H // 2), Image.BILINEAR)
_tex = (np.asarray(_n, np.float32) * 0.6 + np.asarray(_f, np.float32) * 0.4) / 255.0
_tex = np.asarray(Image.fromarray((_tex * 255).astype(np.uint8)).resize((W, H), Image.BILINEAR), np.float32) / 255
GRAIN = (0.955 + 0.075 * _tex)[..., None]


def wobble(t):
    u = prog(t, Wd["strange"], Wd["strange"] + 0.7)
    return 4.0 * math.sin(u * math.pi * 5) * (1 - u) if 0 < u < 1 else 0.0


_SURF = {}


def frame(t):
    if not _SURF:
        _SURF["scene"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        _SURF["over"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    scene, over = _SURF["scene"], _SURF["over"]
    cam = V2.camera(t)
    cr = cairo.Context(scene)
    cr.scale(S, S)
    draw_background(cr, t, cam)
    cr.save()
    apply_cam(cr, cam, 1.0)
    ws = V2.whip_speed(t)
    wb = wobble(t)
    for name, alpha, scale, dx in V2.layers(t):
        cr.push_group()
        cr.translate(180 + dx, 320)
        cr.rotate(math.radians(wb))
        cr.scale(scale, scale)
        cr.translate(-180, -320)
        SCENE_FN[name](cr, t)
        pat = cr.pop_group()
        if ws > 0.05:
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
    draw_front(cr, t, cam)
    scene.flush()

    cr = cairo.Context(over)
    cr.set_operator(cairo.OPERATOR_CLEAR)
    cr.paint()
    cr.set_operator(cairo.OPERATOR_OVER)
    cr.scale(S, S)
    draw_overlay(cr, t)
    over.flush()
    arr = np.frombuffer(B.lens(scene, over, cam), np.uint8).reshape(H, W, 4).astype(np.float32)
    arr[..., :3] *= GRAIN
    return arr.clip(0, 255).astype(np.uint8).tobytes()


def _frame_i(i):
    return frame(i / FPS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float)
    ap.add_argument("--out", default=os.path.join(OUT, "venus_reel_v3.mp4"))
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    if args.stills:
        d = os.path.join(OUT, "stills_v3")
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
