"""Render the Venus reel (Variation 1) from STORYBOARD.md.

Usage:
    python3 animation/render.py                 # full video -> output/venus_reel_v1.mp4
    python3 animation/render.py --stills 3 25   # PNG stills at given seconds -> output/stills/

Layout is drawn in storyboard units (360x640) and scaled x3 to 1080x1920.
Timings are synced to the pauses in audio/voiceover.mp3.
"""
import argparse
import math
import os
import random
import subprocess
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
AUDIO = os.path.join(ROOT, "audio", "voiceover.mp3")
OUT = os.path.join(ROOT, "output")

W, H, S = 1080, 1920, 3          # output size, scale from storyboard units
FPS = 30
TOTAL = 45.0                     # seconds (VO is 43.5 s; end card holds)

# Palette
def hexc(h, a=1.0):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)) + (a,)

SPACE, PANEL, BARBG = hexc("#070B18"), hexc("#0F1630"), hexc("#1E2747")
EARTH, VENUS, SUN = hexc("#4DA3FF"), hexc("#F2B24A"), hexc("#FFC94A")
TXT, MUTED, LINE = hexc("#F3F4F8"), hexc("#A9B0C3"), hexc("#39405A")
GREEN, PILLBG = hexc("#3DD68C"), hexc("#141C38")
HEAD, BODY = "Space Grotesk", "Inter"

# ---------------------------------------------------------------- timeline
# Times (s) come from the silence gaps in the voiceover.
T = dict(
    # word times from animation/words.py (VO = audio/voiceover.mp3)
    hook_day=3.44,                  # "...where ONE DAY lasts..."
    hook_year=5.21,                 # "...a WHOLE YEAR?"  ("?" pops on "year" 5.61)
    hook_out=6.5,                   # gap before "On Earth"
    e_day0=8.31, e_day1=10.90,      # one spin: "ONE full spin on our axis" -> lands on "twenty-four"
    e_year0=13.08, e_year1=17.07,   # one orbit: "ONE full trip around the Sun" -> lands on "...sixty-five DAYS"
    venus_on=17.95,                 # "BUT on Venus" (panel lights up by "Venus")
    race0=19.32, race1=31.90,       # "THINGS get strange" -> end of "...twenty-five Earth days"
    v_day_val=25.45,                # "about TWO hundred forty-three"
    v_year_val=29.96,               # "Only TWO hundred twenty-five"
    impact=31.90,
    done_txt=33.29,                 # "So Venus FINISHES its year"
    loading_txt=36.09,              # "...a SINGLE DAY"
    birthday=38.06,                 # "...your BIRTHDAY"
    day_done=39.90,                 # "...before the day ENDS!"
    end=40.72,                      # "FOLLOW for more..."
)


def clamp(x, a=0.0, b=1.0):
    return max(a, min(b, x))


def prog(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else float(t >= a)


def ease_io(u):
    return u * u * (3 - 2 * u)


def ease_out(u):
    return 1 - (1 - u) ** 3


def back_out(u, k=1.7):
    u -= 1
    return 1 + u * u * ((k + 1) * u + k)


def fade(t, a, dur=0.35):
    return ease_out(prog(t, a, a + dur))


def clock(t):
    """Earth days passed, and which phase drives the clock."""
    if t < T["e_day0"]:
        return None
    if t < T["e_year0"]:
        return ease_io(prog(t, T["e_day0"], T["e_day1"]))           # 0 -> 1 (one day)
    if t < T["race0"]:
        return 1 + 364 * ease_io(prog(t, T["e_year0"], T["e_year1"]))  # 1 -> 365
    return race_days(t)


def race_days(t):
    """Clock value for the shared Earth+Venus race (shot 3 onwards)."""
    if t < T["race0"]:
        return 0.0
    if t < T["impact"]:
        return 225 * prog(t, T["race0"], T["race1"])
    return 225 + 18 * ease_io(prog(t, T["impact"] + 0.6, T["day_done"]))


# ---------------------------------------------------------------- planet state
P0E = 0.012 * T["hook_out"]           # Earth orbit position when the clock starts
P0V = 0.0                             # Venus orbit position when the race starts
S0V = 0.006 * T["race0"]              # Venus spin position when the race starts


class Spin:
    """Integrates Earth's drawn spin (rev), capped at 1.5 rev/s."""

    def __init__(self):
        self.t, self.rev, self.rate = 0.0, 0.0, 0.0

    def at(self, t):
        dt = 1 / FPS
        if t < self.t - 1e-9:
            self.t, self.rev, self.rate = 0.0, 0.0, 0.0
        while self.t < t - 1e-9:
            self.t += dt
            self.rate = earth_spin_rate(self.t)
            self.rev += self.rate * dt
        return self.rev, self.rate


def earth_spin_rate(t):
    if t < T["hook_out"]:
        return 0.3
    if t < T["e_day0"]:
        return 0.3 * (1 - prog(t, T["hook_out"], T["e_day0"]))
    if t < T["e_day1"]:
        u = prog(t, T["e_day0"], T["e_day1"])
        return 6 * u * (1 - u) / (T["e_day1"] - T["e_day0"])           # exactly one turn
    if t < T["e_year0"]:
        return 0.0
    if t < T["e_year1"]:
        return 1.5 * math.sin(math.pi * prog(t, T["e_year0"], T["e_year1"]))
    if t < T["race0"]:
        return 0.3
    if t < T["impact"]:
        return 0.3 + 1.2 * prog(t, T["race0"], T["race0"] + 0.8)
    return min(1.5, 0.3 + 18 / (T["day_done"] - T["impact"]))


def earth_state(t, spin_rev, spin_rate):
    d = clock(t)
    st = dict(name="EARTH", color=EARTH, ccw=True, spin=spin_rev, blur=clamp((spin_rate - 0.5) / 1.0))
    st["opacity"] = 1 - 0.2 * fade(t, T["venus_on"], 0.6)
    st["hl"] = T["hook_out"] < t < T["venus_on"]
    st["chip"], st["chip_c"], st["chip_a"] = "SPINS FORWARD", MUTED, 1
    if t < T["hook_out"]:
        st.update(orbit=0.012 * t, trail0=None, dayv="?", yearv="?", dp=0, yp=0, dl="", yl="")
    elif t < T["race0"]:
        yearp = clamp(((d or 0) - 1) / 364) if t >= T["e_year0"] else 0
        st.update(orbit=P0E + yearp, trail0=P0E, trail=yearp)
        st["dp"] = prog(t, T["e_day0"], T["e_day1"]) if t < T["e_year0"] else 1
        st["dl"] = ("%d%%" % (st["dp"] * 100) if st["dp"] < 1 else "✓ 1 SPIN") if t < T["e_year0"] else "×%d" % int(d)
        st["yp"] = yearp
        st["yl"] = "" if t < T["e_year0"] else ("%d%%" % (yearp * 100) if yearp < 1 else "✓ 1 ORBIT")
        st["dayv"] = "~24 hrs" if t >= 10.96 else "?"            # "TWENTY-FOUR"
        st["yearv"] = "365 days" if t >= 15.46 else "?"          # "THREE hundred"
    else:
        r = race_days(t)
        st.update(orbit=P0E + r / 365, trail0=P0E, trail=r / 365, dayv="~24 hrs", yearv="365 days",
                  dp=1, dl="×%d" % int(r), yp=r / 365, yl="%d%%" % (r / 365 * 100))
    if t >= T["end"]:
        st["chip"], st["chip_c"], st["chip_a"] = "DAY < YEAR", EARTH, fade(t, T["end"] + 0.3)
    return st


def venus_state(t):
    st = dict(name="VENUS", color=VENUS, ccw=False, blur=0)
    st["opacity"] = 1 - 0.65 * fade(t, T["hook_out"], 0.5) + 0.65 * fade(t, T["venus_on"], 0.5)
    st["hl"] = t >= T["venus_on"]
    st["chip"], st["chip_c"], st["chip_a"] = ("STANDBY" if T["hook_out"] < t < T["venus_on"] else "SPINS BACKWARDS"), MUTED, 1
    if t < T["race0"]:
        st.update(orbit=0.008 * (t - T["race0"]), spin=0.006 * t, trail0=None, dayv="?", yearv="?", dp=0, yp=0, dl="", yl="")
    else:
        r = race_days(t)
        dp, yp = clamp(r / 243), clamp(r / 225)
        st.update(orbit=P0V + r / 225, spin=S0V + r / 243, trail0=P0V, trail=min(1, r / 225), dp=dp, yp=yp)
        st["dayv"] = "243 days" if t >= T["v_day_val"] else "?"
        st["yearv"] = "225 days" if t >= T["v_year_val"] else "?"
        st["yl"] = "✓ 1 ORBIT" if yp >= 1 else "%d%%" % (yp * 100)
        if dp >= 1:
            st["dl"] = "✓ 1 SPIN"
        elif t >= T["impact"]:
            st["dl"] = "%d%% · LOADING%s" % (dp * 100, "." * (1 + int(t * 3) % 3))
        else:
            st["dl"] = "%d%%" % (dp * 100)
        st["yflash"] = 1 - prog(t, T["impact"], T["impact"] + 0.7) if t >= T["impact"] else 0
        st["dflash"] = 1 - prog(t, T["day_done"], T["day_done"] + 0.7) if t >= T["day_done"] else 0
        st["dpulse"] = (T["impact"] <= t < T["day_done"])
    if t >= T["end"]:
        st["chip"], st["chip_c"], st["chip_a"] = "DAY > YEAR", VENUS, fade(t, T["end"] + 0.6)
    return st


# ---------------------------------------------------------------- drawing helpers
def text(cr, s, x, y, size, color, font=BODY, bold=False, anchor="left", alpha=1.0, spacing=0.0):
    cr.select_font_face(font, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD if bold else cairo.FONT_WEIGHT_NORMAL)
    cr.set_font_size(size)
    width = cr.text_extents(s).x_advance + spacing * (len(s) - 1)
    if anchor == "center":
        x -= width / 2
    elif anchor == "end":
        x -= width
    cr.set_source_rgba(*color[:3], color[3] * alpha)
    if spacing:
        for ch in s:
            cr.move_to(x, y)
            cr.show_text(ch)
            x += cr.text_extents(ch).x_advance + spacing
    else:
        cr.move_to(x, y)
        cr.show_text(s)
    cr.new_path()   # show_text leaves a current point; don't let the next arc join to it
    return width


def rrect(cr, x, y, w, h, r):
    r = min(r, h / 2, w / 2)
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def src(cr, c, a=1.0):
    cr.set_source_rgba(c[0], c[1], c[2], c[3] * a)


def orbit_xy(cx, cy, rx, ry, p):
    a = 2 * math.pi * p
    return cx + rx * math.cos(a), cy - ry * math.sin(a)


random.seed(7)
STARS = [(random.uniform(0, 360), random.uniform(0, 640), random.choice([0.6, 0.8, 1.1]),
          random.uniform(0.25, 0.8), random.uniform(0, 6.28)) for _ in range(90)]
CONFETTI = [(random.uniform(-1, 1), random.uniform(-1.6, -0.4), random.choice([GREEN, VENUS, EARTH, TXT]),
             random.uniform(0, 6.28)) for _ in range(40)]


def draw_bar(cr, x, y, w, label, val, p, color, a, flash=0.0, pulse=False, t=0):
    text(cr, label, x, y - 5, 7.5, MUTED, bold=True, alpha=a, spacing=0.5)
    text(cr, val, x + w, y - 5, 7.5, TXT, bold=True, anchor="end", alpha=a)
    rrect(cr, x, y, w, 7, 3.5)
    src(cr, BARBG, a)
    cr.fill()
    if p > 0:
        rrect(cr, x, y, max(7, w * clamp(p)), 7, 3.5)
        k = 0.55 + 0.45 * (0.5 + 0.5 * math.sin(t * 9)) if pulse else 1
        src(cr, color, a * k)
        cr.fill()
    if flash > 0:
        rrect(cr, x - 3, y - 3, w + 6, 13, 6.5)
        cr.set_source_rgba(1, 1, 1, 0.55 * flash * a)
        cr.set_line_width(2)
        cr.stroke()


def draw_panel(cr, y0, s, t):
    a = s["opacity"]
    c = s["color"]
    rrect(cr, 8, y0, 344, 174, 14)
    src(cr, PANEL, a)
    cr.fill_preserve()
    src(cr, c, a * (0.6 if s["hl"] else 0.15))
    cr.set_line_width(1.0)
    cr.stroke()
    text(cr, s["name"], 20, y0 + 21, 12, c, font=HEAD, bold=True, alpha=a, spacing=2)
    if s["chip_a"] < 1:   # cross-fade old chip -> new chip
        text(cr, "SPINS FORWARD" if s["name"] == "EARTH" else "SPINS BACKWARDS", 340, y0 + 21, 7.5, MUTED,
             bold=True, anchor="end", alpha=a * (1 - s["chip_a"]), spacing=0.5)
    big = s["chip"].startswith("DAY")
    text(cr, s["chip"], 340, y0 + 22, 11 if big else 7.5, s["chip_c"], font=HEAD if big else BODY, bold=True,
         anchor="end", alpha=a * s["chip_a"], spacing=0.5)

    # --- revolution
    cx, cy, rx, ry = 78, y0 + 82, 60, 42
    text(cr, "REVOLUTION", cx, y0 + 38, 7, MUTED, anchor="center", alpha=a, spacing=0.8)
    src(cr, SUN, 0.18 * a)
    cr.arc(cx, cy, 16 + math.sin(t * 2) * 1.2, 0, 2 * math.pi)
    cr.fill()
    src(cr, SUN, a)
    cr.arc(cx, cy, 9, 0, 2 * math.pi)
    cr.fill()
    cr.save()
    cr.translate(cx, cy)
    cr.scale(rx, ry)
    cr.arc(0, 0, 1, 0, 2 * math.pi)
    cr.restore()
    src(cr, LINE, a)
    cr.set_line_width(1)
    cr.set_dash([2, 3])
    cr.stroke()
    cr.set_dash([])
    if s.get("trail0") is not None and s.get("trail", 0) > 0:
        a0 = -2 * math.pi * s["trail0"]
        a1 = a0 - 2 * math.pi * min(1, s["trail"])
        cr.save()
        cr.translate(cx, cy)
        cr.scale(rx, ry)
        cr.arc_negative(0, 0, 1, a0, a1)
        cr.restore()
        src(cr, c, a)
        cr.set_line_width(2.5)
        cr.set_line_cap(cairo.LINE_CAP_ROUND)
        cr.stroke()
    px, py = orbit_xy(cx, cy, rx, ry, s["orbit"])
    src(cr, SPACE, a)
    cr.arc(px, py, 7, 0, 2 * math.pi)
    cr.fill()
    src(cr, c, a)
    cr.arc(px, py, 5.5, 0, 2 * math.pi)
    cr.fill()
    s["_planet_xy"] = (px, py)

    # --- spin close-up
    pcx, pcy, pr = 212, y0 + 82, 34
    text(cr, "SPIN", pcx, y0 + 38, 7, MUTED, anchor="center", alpha=a, spacing=0.8)
    src(cr, c, a)
    cr.arc(pcx, pcy, pr, 0, 2 * math.pi)
    cr.fill()
    cr.save()
    cr.arc(pcx, pcy, pr, 0, 2 * math.pi)
    cr.clip()
    # surface bands drift with the spin so the rotation reads even without the marker
    sign = 1 if s["ccw"] else -1
    shift = (s["spin"] * sign * 2 * pr) % (2 * pr)
    for i, dy in enumerate((-20, -7, 6, 19)):
        for k in (-1, 0, 1):
            bx = pcx - pr + ((i * 17 + shift) % (2 * pr)) + k * 2 * pr
            cr.save()
            cr.translate(bx, pcy + dy)
            cr.scale(16, 2.4)
            cr.arc(0, 0, 1, 0, 2 * math.pi)
            cr.restore()
            cr.set_source_rgba(1, 1, 1, 0.13 * a)
            cr.fill()
    cr.restore()
    grad = cairo.RadialGradient(pcx - 12, pcy - 14, 2, pcx, pcy, pr)
    grad.add_color_stop_rgba(0, 1, 1, 1, 0.22 * a)
    grad.add_color_stop_rgba(0.6, 1, 1, 1, 0)
    grad.add_color_stop_rgba(1, 0, 0, 0, 0.35 * a)
    cr.set_source(grad)
    cr.arc(pcx, pcy, pr, 0, 2 * math.pi)
    cr.fill()
    # marker (+ motion-blur ghosts when spinning fast)
    def marker_angle(rev):
        return 2 * math.pi * rev * sign + math.pi / 2
    ghosts = int(6 * s["blur"])
    for g in range(ghosts, -1, -1):
        phi = marker_angle(s["spin"] - g * 0.035 * sign * sign)
        mx, my = pcx + pr * math.cos(phi), pcy - pr * math.sin(phi)
        ga = a * (1 if g == 0 else 0.35 * (1 - g / (ghosts + 1)))
        if g == 0:
            src(cr, SPACE, 0.7 * a)
            cr.set_line_width(2)
            cr.move_to(pcx, pcy)
            cr.line_to(mx, my)
            cr.stroke()
        cr.set_source_rgba(1, 1, 1, ga)
        cr.arc(mx, my, 4.5, 0, 2 * math.pi)
        cr.fill_preserve() if g == 0 else cr.fill()
        if g == 0:
            src(cr, SPACE, a)
            cr.set_line_width(1.5)
            cr.stroke()
    # direction arrow
    r = pr + 8
    a1, a2 = math.radians(20), math.radians(80)
    cr.new_path()
    if s["ccw"]:
        cr.arc_negative(pcx, pcy, r, -a1, -a2)
        ang = a2
        tx, ty = -math.sin(ang), -math.cos(ang)
    else:
        cr.arc(pcx, pcy, r, -a2, -a1)
        ang = a1
        tx, ty = math.sin(ang), math.cos(ang)
    ex, ey = pcx + r * math.cos(ang), pcy - r * math.sin(ang)
    src(cr, TXT, a)
    cr.set_line_width(1.6)
    cr.stroke()
    nx, ny = -ty, tx
    cr.move_to(ex - 6 * tx + 3.5 * nx, ey - 6 * ty + 3.5 * ny)
    cr.line_to(ex, ey)
    cr.line_to(ex - 6 * tx - 3.5 * nx, ey - 6 * ty - 3.5 * ny)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.stroke()

    # --- values
    text(cr, "1 DAY", 276, y0 + 56, 7.5, MUTED, bold=True, alpha=a, spacing=0.5)
    text(cr, s["dayv"], 276, y0 + 74, 15, TXT, font=HEAD, bold=True, alpha=a)
    text(cr, "1 YEAR", 276, y0 + 96, 7.5, MUTED, bold=True, alpha=a, spacing=0.5)
    text(cr, s["yearv"], 276, y0 + 114, 15, TXT, font=HEAD, bold=True, alpha=a)

    # --- bars
    draw_bar(cr, 20, y0 + 150, 150, "DAY · 1 SPIN", s["dl"], s["dp"], c, a, s.get("dflash", 0), s.get("dpulse", False), t)
    draw_bar(cr, 188, y0 + 150, 152, "YEAR · 1 ORBIT", s["yl"], s["yp"], c, a, s.get("yflash", 0), False, t)


def headline(t):
    """Two-line headline zone. Returns list of (text, color, alpha, y_offset)."""
    def line(s, col, t_in, t_out=None):
        a = fade(t, t_in, 0.3)
        if t_out is not None:
            a *= 1 - prog(t, t_out - 0.25, t_out)
        return (s, col, a, 6 * (1 - ease_out(prog(t, t_in, t_in + 0.3))))
    L1, L2 = [], []
    L1.append(line("1 DAY = 1 SPIN = ~24 HRS", EARTH, 7.86, T["venus_on"] - 0.4))   # "a DAY is"
    L2.append(line("1 YEAR = 1 ORBIT = 365 DAYS", EARTH, 12.62, T["venus_on"] - 0.4))   # "A YEAR is"
    L1.append(line("BUT ON VENUS…", VENUS, 17.95, 23.58))
    L1.append(line("1 SPIN = 243 EARTH DAYS", VENUS, 23.58, T["done_txt"]))   # "one full ROTATION"
    L2.append(line("1 ORBIT = 225 EARTH DAYS", VENUS, 27.99, T["done_txt"]))   # "Its TRIP around"
    L1.append(line("YEAR: COMPLETE!", GREEN, T["done_txt"], T["end"]))
    L2.append(line("DAY STILL LOADING…", VENUS, T["loading_txt"], T["end"]))
    L1.append(line("ON VENUS, 1 DAY > 1 YEAR", VENUS, T["end"]))
    L2.append(line("FOLLOW FOR MORE SPACE FACTS", TXT, T["end"] + 0.5))
    return L1, L2


# ---------------------------------------------------------------- camera
# Shot list, cued to words (times from animation/words.py).
# (move start, arrive, centre x, centre y, zoom, tilt-x deg, tilt-y deg), storyboard units.
# The camera eases from the previous pose between start and arrive, then holds with a slow push.
# Geometry: Earth panel y 128-302 (orbit 78,210 | spin 212,210 | values ~305,210 | bars y 278)
#           Venus panel y 340-514 (orbit 78,422 | spin 212,422 | values ~305,422 | bars y 490)
CAM_START = (180, 320, 0.92, 4.0, -2.5)
CAM_SHOTS = [
    (0.00, 6.40, 180, 320, 1.00, 2.5, -1.5),    # hook: slow push in under the title
    (6.55, 7.03, 180, 216, 1.06, 2.0, 2.0),     # "On EARTH"            -> Earth panel
    (8.00, 8.96, 214, 208, 1.95, 1.0, 3.5),     # "one full SPIN"       -> Earth spin close-up
    (10.35, 10.96, 252, 210, 1.70, 1.5, 2.5),   # "TWENTY-FOUR hours"   -> spin + value
    (12.38, 13.71, 92, 212, 1.75, 2.5, -3.0),   # "one full TRIP"       -> Earth orbit
    (14.20, 14.78, 82, 212, 1.90, 2.0, -3.5),   # "around the SUN"      -> tighter on Sun
    (15.30, 16.32, 180, 218, 1.06, 2.0, -1.0),  # "SIXTY-FIVE days"     -> whole Earth panel
    (17.80, 18.35, 180, 428, 1.06, -2.0, 2.0),  # "But on VENUS"        -> Venus panel
    (19.32, 20.11, 180, 330, 0.98, 3.5, -4.0),  # "things get STRANGE"  -> wide, dutch tilt
    (21.30, 21.99, 214, 420, 1.95, -1.0, 3.5),  # "It spins so SLOWLY"  -> Venus spin close-up
    (24.36, 25.45, 262, 422, 1.60, -1.5, 2.5),  # "about TWO hundred forty-three" -> spin + value
    (27.80, 28.30, 92, 424, 1.75, -2.5, -3.0),  # "Its trip AROUND the Sun" -> Venus orbit
    (29.52, 30.28, 180, 432, 1.06, -1.5, 1.5),  # "Only two HUNDRED twenty-five" -> panel, bars racing
    (31.90, 32.30, 118, 442, 1.75, -2.5, 3.0),  # impact / "So Venus finishes its YEAR" -> orbit + tag
    (34.64, 35.25, 150, 462, 1.55, -2.0, -2.0), # "before it FINISHES a single day" -> spin + day bar
    (37.38, 38.06, 124, 442, 1.95, -1.5, 3.5),  # "your BIRTHDAY"       -> tag + confetti
    (38.78, 39.63, 100, 486, 1.90, -3.0, -2.0), # "before the DAY ends" -> day bar completing
    (40.50, 41.19, 180, 320, 0.97, 0.0, 0.0),   # "FOLLOW for more"     -> end card wide
]


def camera(t):
    pose = CAM_START
    held_since = 0.0
    for start, arrive, *target in CAM_SHOTS:
        if t >= arrive:
            pose, held_since = tuple(target), arrive
        elif t >= start:
            u = ease_io(prog(t, start, arrive))
            pose = tuple(x + (y - x) * u for x, y in zip(pose, target))
            held_since = None
            break
        else:
            break
    cx, cy, z, rx, ry = pose
    if held_since is not None:                    # gentle push while holding
        z *= 1 + 0.012 * min(t - held_since, 3.0)
    # subtle handheld drift
    cx += 0.7 * math.sin(t * 0.9) + 0.35 * math.sin(t * 2.3 + 1.0)
    cy += 0.6 * math.sin(t * 0.7 + 2.0) + 0.3 * math.sin(t * 1.9)
    return dict(cx=cx, cy=cy, z=z, rx=rx, ry=ry)


def apply_cam(cr, cam, k=1.0):
    """k = parallax depth: 0 = infinitely far, 1 = scene plane, >1 = in front."""
    z = max(0.2, 1 + (cam["z"] - 1) * k)
    cr.translate(180, 320)
    cr.scale(z, z)
    cr.translate(-(180 + (cam["cx"] - 180) * k), -(320 + (cam["cy"] - 320) * k))


# ---------------------------------------------------------------- bokeh
random.seed(11)
BOKEH_COLS = [EARTH, VENUS, SUN, TXT, hexc("#8FB8FF")]
BOKEH_BACK = [(random.uniform(-80, 440), random.uniform(-120, 760), random.uniform(8, 26),
               random.choice(BOKEH_COLS), random.uniform(0.05, 0.13), random.uniform(0, 6.28),
               random.uniform(0.15, 0.4)) for _ in range(26)]
BOKEH_FRONT = [(x, random.uniform(-40, 680), random.uniform(28, 60), random.choice(BOKEH_COLS),
                random.uniform(0.04, 0.08), random.uniform(0, 6.28), random.uniform(0.1, 0.25))
               for x in [random.choice([random.uniform(-40, 40), random.uniform(320, 400)]) for _ in range(9)]]


def draw_bokeh(cr, discs, t):
    for x, y, r, col, a, ph, sp in discs:
        x += 14 * math.sin(t * sp + ph)
        y += 10 * math.sin(t * sp * 0.7 + ph * 2) - 4 * t * sp
        a *= 0.75 + 0.25 * math.sin(t * sp * 3 + ph)
        g = cairo.RadialGradient(x, y, 0, x, y, r)
        g.add_color_stop_rgba(0.0, col[0], col[1], col[2], a * 0.65)
        g.add_color_stop_rgba(0.82, col[0], col[1], col[2], a * 0.85)
        g.add_color_stop_rgba(0.93, col[0], col[1], col[2], a * 1.25)   # bright rim, lens-like
        g.add_color_stop_rgba(1.0, col[0], col[1], col[2], 0)
        cr.set_source(g)
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()


# ---------------------------------------------------------------- layers
SPIN = Spin()


def draw_background(cr, t, cam):
    src(cr, SPACE)
    cr.paint()
    cr.save()
    apply_cam(cr, cam, 0.25)
    for x, y, r, a, ph in STARS:
        cr.set_source_rgba(1, 1, 1, a * (0.75 + 0.25 * math.sin(t * 1.3 + ph)))
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()
    cr.restore()
    cr.save()
    apply_cam(cr, cam, 0.5)
    draw_bokeh(cr, BOKEH_BACK, t)
    cr.restore()


def draw_world(cr, t):
    rev, rate = SPIN.at(t)
    E = earth_state(t, rev, rate)
    V = venus_state(t)
    draw_panel(cr, 128, E, t)
    draw_panel(cr, 340, V, t)

    # clock pill
    d = clock(t)
    ticking = d is not None and (T["e_year0"] < t < T["e_year1"] or T["race0"] < t < T["day_done"])
    pa = fade(t, T["hook_out"], 0.4)
    if pa > 0:
        cr.push_group()
        rrect(cr, 95, 306, 170, 28, 14)
        src(cr, PILLBG)
        cr.fill_preserve()
        src(cr, TXT if ticking else LINE, 0.55 if ticking else 1)
        cr.set_line_width(1)
        cr.stroke()
        num = "—" if d is None else "%d" % int(d)
        w1 = text(cr, "EARTH DAYS PASSED ", 0, -100, 8, MUTED, bold=True, spacing=0.8)
        cr.select_font_face(HEAD, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(13)
        w2 = cr.text_extents("888").x_advance
        x0 = 180 - (w1 + w2) / 2
        text(cr, "EARTH DAYS PASSED ", x0, 324, 8, MUTED, bold=True, spacing=0.8)
        text(cr, num, x0 + w1, 325, 13, TXT, font=HEAD, bold=True)
        cr.pop_group_to_source()
        cr.paint_with_alpha(pa)

    # HAPPY NEW YEAR / BIRTHDAY tag + confetti at the Venus orbit completion point
    if T["impact"] <= t < T["end"] + 0.5:
        vx, vy = orbit_xy(78, 340 + 82, 60, 42, P0V)
        a = back_out(prog(t, T["impact"], T["impact"] + 0.45)) if t < T["impact"] + 0.45 else 1
        a_out = 1 - prog(t, T["end"] - 0.2, T["end"] + 0.3)
        sc = max(0.01, clamp(a, 0, 1.3))
        cr.save()
        cr.translate(vx - 14, vy + 22)
        cr.scale(sc, sc)
        label = "HAPPY BIRTHDAY!" if t >= T["birthday"] else "HAPPY NEW YEAR!"
        cr.select_font_face(BODY, cairo.FONT_SLANT_NORMAL, cairo.FONT_WEIGHT_BOLD)
        cr.set_font_size(8)
        tw = cr.text_extents(label).x_advance + 0.5 * (len(label) - 1)
        rrect(cr, -tw / 2 - 8, -9, tw + 16, 17, 8.5)
        cr.set_source_rgba(*GREEN[:3], a_out)
        cr.fill()
        text(cr, label, 0, 3, 8, SPACE, bold=True, anchor="center", alpha=a_out, spacing=0.5)
        cr.restore()
        if t >= T["birthday"]:
            u = t - T["birthday"]
            for dx, dy, col, ph in CONFETTI:
                x = vx - 14 + dx * 70 * u
                y = vy + 22 + dy * 70 * u + 60 * u * u
                ca = clamp(1 - u / 1.8) * a_out
                if ca <= 0:
                    continue
                cr.save()
                cr.translate(x, y)
                cr.rotate(ph + u * 8)
                cr.rectangle(-2, -1, 4, 2)
                src(cr, col, ca)
                cr.fill()
                cr.restore()


def draw_overlay(cr, t):
    """Flat graphics layer: not moved by the camera, not blurred."""
    sa = 0.55 * (1 - prog(t, T["hook_out"], T["hook_out"] + 0.5))
    if sa > 0:
        src(cr, SPACE, sa)
        cr.paint()
        ta = 1 - prog(t, T["hook_out"] - 0.1, T["hook_out"] + 0.3)
        for s_, y, t_in in (("1 DAY >", 300, T["hook_day"]), ("1 YEAR", 350, T["hook_year"])):
            if t < t_in:
                continue
            k = back_out(prog(t, t_in, t_in + 0.35))
            cr.save()
            cr.translate(180, y - 14)
            sc = 1.2 - 0.2 * k
            cr.scale(max(sc, 0.01), max(sc, 0.01))
            w = text(cr, s_, 0, 14, 42, TXT, font=HEAD, bold=True, anchor="center", alpha=ta * clamp(k * 2))
            if s_ == "1 YEAR" and t >= t_in + 0.4:
                q = back_out(prog(t, t_in + 0.4, t_in + 0.7))
                cr.save()
                cr.translate(w / 2 + 2, 0)
                cr.scale(max(q, 0.01), max(q, 0.01))
                text(cr, "?", 0, 14, 42, VENUS, font=HEAD, bold=True, alpha=ta)
                cr.restore()
            cr.restore()

    # headline: dark backing band so it stays readable over the moving scene
    L1, L2 = headline(t)
    vis = max([a for _, _, a, _ in L1 + L2] + [0])
    if vis > 0:
        g = cairo.LinearGradient(0, 70, 0, 150)
        g.add_color_stop_rgba(0, *SPACE[:3], 0)
        g.add_color_stop_rgba(0.3, *SPACE[:3], 0.75 * vis)
        g.add_color_stop_rgba(0.75, *SPACE[:3], 0.75 * vis)
        g.add_color_stop_rgba(1, *SPACE[:3], 0)
        cr.set_source(g)
        cr.rectangle(0, 70, 360, 80)
        cr.fill()
    for lines, y in ((L1, 104), (L2, 123)):
        for s, col, a, dy in lines:
            if a > 0.001:
                text(cr, s, 180, y + dy, 14.5, col, font=HEAD, bold=True, anchor="center", alpha=a)

    fl = 1 - prog(t, T["impact"], T["impact"] + 0.25)
    if t >= T["impact"] and fl > 0:
        cr.set_source_rgba(1, 1, 1, 0.18 * fl)
        cr.paint()
    fb = 1 - prog(t, 0, 0.25)
    if fb > 0:
        src(cr, SPACE, fb)
        cr.paint()


# ---------------------------------------------------------------- post (lens)
import numpy as np                                   # noqa: E402
from PIL import Image, ImageFilter                   # noqa: E402

_yy, _xx = np.mgrid[0:H, 0:W].astype(np.float32)
_D = np.sqrt(((_xx - W / 2) / (W / 2)) ** 2 + ((_yy - H / 2) / (H / 2)) ** 2)


def _smooth(e0, e1, x):
    u = np.clip((x - e0) / (e1 - e0), 0, 1)
    return u * u * (3 - 2 * u)


FOCUS = _smooth(0.30, 0.85, _D)[..., None]           # 0 in the focus zone, 1 at the edges
VIGNETTE = (1 - 0.62 * _smooth(0.45, 1.30, _D))[..., None]
del _yy, _xx
SPACE_BGRA = tuple(int(c * 255) for c in (SPACE[2], SPACE[1], SPACE[0])) + (255,)


def persp_coeffs(rx_deg, ry_deg, over=None, f=2400.0):
    if over is None:
        over = 1 + 0.01 * (abs(rx_deg) + abs(ry_deg))
    rx, ry = math.radians(rx_deg), math.radians(ry_deg)
    src_pts, dst_pts = [], []
    for x, y in ((-W / 2, -H / 2), (W / 2, -H / 2), (W / 2, H / 2), (-W / 2, H / 2)):
        x1, z1 = x * math.cos(ry), -x * math.sin(ry)
        y2, z2 = y * math.cos(rx) - z1 * math.sin(rx), y * math.sin(rx) + z1 * math.cos(rx)
        k = f / (f + z2) * over
        dst_pts.append((x1 * k + W / 2, y2 * k + H / 2))
        src_pts.append((x + W / 2, y + H / 2))
    A, B = [], []
    for (xo, yo), (xi, yi) in zip(dst_pts, src_pts):
        A.append([xo, yo, 1, 0, 0, 0, -xi * xo, -xi * yo])
        A.append([0, 0, 0, xo, yo, 1, -yi * xo, -yi * yo])
        B += [xi, yi]
    return np.linalg.solve(np.array(A, float), np.array(B, float)).tolist()


def lens(scene, overlay, cam):
    sharp = np.frombuffer(scene.get_data(), np.uint8).reshape(H, W, 4)
    img = Image.frombuffer("RGBA", (W, H), sharp.tobytes(), "raw", "RGBA", 0, 1)
    # depth of field: stronger when the camera is pushed in
    blur = img.resize((W // 2, H // 2), Image.BILINEAR).filter(ImageFilter.GaussianBlur(5 + 4 * clamp(cam["z"] - 1)))
    blur = np.asarray(blur.resize((W, H), Image.BILINEAR), np.float32)
    strength = 0.3 + 0.7 * clamp((cam["z"] - 1.05) / 0.5)
    m = FOCUS * strength
    out = sharp.astype(np.float32) * (1 - m) + blur * m
    # subtle perspective
    img = Image.fromarray(out.clip(0, 255).astype(np.uint8), "RGBA")
    img = img.transform((W, H), Image.PERSPECTIVE, persp_coeffs(cam["rx"], cam["ry"]),
                        Image.BICUBIC, fillcolor=SPACE_BGRA)
    out = np.asarray(img, np.float32) * VIGNETTE
    # flat overlay (premultiplied BGRA)
    ov = np.frombuffer(overlay.get_data(), np.uint8).reshape(H, W, 4).astype(np.float32)
    out = out * (1 - ov[..., 3:4] / 255) + ov
    out[..., 3] = 255
    return out.clip(0, 255).astype(np.uint8).tobytes()


# ---------------------------------------------------------------- frame
_SURF = {}


def frame(t):
    if not _SURF:
        _SURF["scene"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
        _SURF["over"] = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)
    scene, over = _SURF["scene"], _SURF["over"]
    cam = camera(t)

    cr = cairo.Context(scene)
    cr.scale(S, S)
    draw_background(cr, t, cam)
    cr.save()
    apply_cam(cr, cam, 1.0)
    draw_world(cr, t)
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
    return lens(scene, over, cam)


def _frame_i(i):
    return frame(i / FPS)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float)
    ap.add_argument("--out", default=os.path.join(OUT, "venus_reel_v1.mp4"))
    ap.add_argument("--jobs", type=int, default=os.cpu_count() or 1)
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)

    if args.stills:
        os.makedirs(os.path.join(OUT, "stills"), exist_ok=True)
        for t in sorted(args.stills):
            data = frame(t)
            Image.frombuffer("RGBA", (W, H), data, "raw", "BGRA", 0, 1).convert("RGB").save(
                os.path.join(OUT, "stills", "t%05.2f.png" % t))
        return

    n = int(TOTAL * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", AUDIO,
           "-filter_complex", f"[1:a]apad=whole_dur={TOTAL}[a]", "-map", "0:v", "-map", "[a]",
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
