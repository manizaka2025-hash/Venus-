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
    hook_day=2.2, hook_year=4.3, hook_out=6.2,          # "...one day lasts longer than a whole year?"
    e_day0=7.66, e_day1=11.2,                           # "a day is one full spin ... about 24 hours"
    e_year0=12.38, e_year1=17.0,                        # "A year is one full trip ... 365 days"
    venus_on=17.95,                                     # "But on Venus..."
    race0=19.32, race1=31.9,                            # clock 0 -> 225
    v_day_val=25.2, v_year_val=30.2,                    # "...243 Earth days" / "...225 Earth days"
    impact=31.9, done_txt=32.56, loading_txt=34.64,
    birthday=37.9, day_done=40.05,                      # clock 225 -> 243 ends on "...before the day ends!"
    end=40.72,                                          # "Follow for more..."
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
        st["dayv"] = "~24 hrs" if t >= T["e_day1"] - 0.6 else "?"
        st["yearv"] = "365 days" if t >= T["e_year1"] - 1.4 else "?"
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
    L1.append(line("1 DAY = 1 SPIN = ~24 HRS", EARTH, T["e_day0"] + 0.2, T["venus_on"]))
    L2.append(line("1 YEAR = 1 ORBIT = 365 DAYS", EARTH, T["e_year0"] + 0.2, T["venus_on"]))
    L1.append(line("BUT ON VENUS…", VENUS, T["venus_on"] + 0.1, T["race0"] + 1.9))
    L1.append(line("1 SPIN = 243 EARTH DAYS", VENUS, T["race0"] + 1.9, T["impact"]))
    L2.append(line("1 ORBIT = 225 EARTH DAYS", VENUS, 27.9, T["impact"]))
    L1.append(line("YEAR: COMPLETE!", GREEN, T["done_txt"], T["end"]))
    L2.append(line("DAY STILL LOADING…", VENUS, T["loading_txt"], T["end"]))
    L1.append(line("ON VENUS, 1 DAY > 1 YEAR", VENUS, T["end"]))
    L2.append(line("FOLLOW FOR MORE SPACE FACTS", TXT, T["end"] + 0.5))
    return L1, L2


# ---------------------------------------------------------------- frame
SPIN = Spin()


def render(t, surf):
    cr = cairo.Context(surf)
    cr.scale(S, S)
    src(cr, SPACE)
    cr.paint()
    for x, y, r, a, ph in STARS:
        cr.set_source_rgba(1, 1, 1, a * (0.75 + 0.25 * math.sin(t * 1.3 + ph)))
        cr.arc(x, y, r, 0, 2 * math.pi)
        cr.fill()

    rev, rate = SPIN.at(t)
    E = earth_state(t, rev, rate)
    V = venus_state(t)
    draw_panel(cr, 128, E, t)
    draw_panel(cr, 340, V, t)

    # clock pill
    d = clock(t)
    if t >= T["race0"]:
        d = race_days(t)
    ticking = d is not None and (T["e_year0"] < t < T["e_year1"] or T["race0"] < t < T["day_done"])
    pa = fade(t, T["hook_out"], 0.4)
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

    # headline zone
    L1, L2 = headline(t)
    for lines, y in ((L1, 102), (L2, 121)):
        for s, col, a, dy in lines:
            if a > 0.001:
                text(cr, s, 180, y + dy, 14.5, col, font=HEAD, bold=True, anchor="center", alpha=a)

    # HAPPY NEW YEAR tag + birthday confetti (Venus orbit completion point)
    if t >= T["impact"] and t < T["end"] + 0.5:
        vx, vy = orbit_xy(78, 340 + 82, 60, 42, P0V)
        a = back_out(prog(t, T["impact"], T["impact"] + 0.45)) if t < T["impact"] + 0.45 else 1
        a_out = 1 - prog(t, T["end"] - 0.2, T["end"] + 0.3)
        sc = clamp(a, 0, 1.3)
        cr.save()
        cr.translate(vx - 14, vy + 22)
        cr.scale(max(sc, 0.01), max(sc, 0.01))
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

    # hook scrim + title
    sa = 0.55 * (1 - prog(t, T["hook_out"], T["hook_out"] + 0.5))
    if sa > 0:
        cr.rectangle(0, 122, 360, 400)
        src(cr, SPACE, sa)
        cr.fill()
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

    # quick white flash on the payoff impact
    fl = 1 - prog(t, T["impact"], T["impact"] + 0.25)
    if 0 < fl < 1 and t >= T["impact"]:
        cr.set_source_rgba(1, 1, 1, 0.18 * fl)
        cr.paint()

    # fade from black at the very start
    fb = 1 - prog(t, 0, 0.25)
    if fb > 0:
        src(cr, SPACE, fb)
        cr.paint()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", nargs="*", type=float)
    ap.add_argument("--out", default=os.path.join(OUT, "venus_reel_v1.mp4"))
    args = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, W, H)

    if args.stills:
        os.makedirs(os.path.join(OUT, "stills"), exist_ok=True)
        for t in sorted(args.stills):
            render(t, surf)
            surf.write_to_png(os.path.join(OUT, "stills", "t%05.2f.png" % t))
        return

    n = int(TOTAL * FPS)
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-i", AUDIO,
           "-filter_complex", f"[1:a]apad=whole_dur={TOTAL}[a]", "-map", "0:v", "-map", "[a]",
           "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-b:a", "192k", "-t", str(TOTAL), "-movflags", "+faststart", args.out]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        render(i / FPS, surf)
        surf.flush()
        ff.stdin.write(bytes(surf.get_data()))
        if i % 150 == 0:
            print(f"frame {i}/{n}", file=sys.stderr)
    ff.stdin.close()
    sys.exit(ff.wait())


if __name__ == "__main__":
    main()
