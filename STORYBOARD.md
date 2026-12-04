# Venus Reel – Storyboard (Variation 1)

Visual storyboard: https://claude.ai/artifact/PW6cndUyDEDQuDamqeRn6b

- Format: 1080×1920 (9:16), 30 fps, 48 s
- Safe area: keep all key content between y 250 and y 1580

## Persistent layout (on screen for the whole reel)

| Zone (full-res y) | Content |
|---|---|
| 0–250 | Keep clear (platform UI). Background stars only. |
| 250–375 | Headline zone (on-screen text) |
| 384–906 | **Earth panel** (blue) |
| 918–1002 | **Shared clock** pill: "EARTH DAYS PASSED ###" |
| 1020–1542 | **Venus panel** (amber) |
| 1580–1920 | Keep clear (caption and buttons) |

Each panel always shows:

- **Revolution** (left): Sun, dashed orbit, the planet and a trail of the distance travelled.
- **Spin** (right): a close-up planet with a white surface marker and an arrow for the spin direction.
- **Values**: 1 DAY / 1 YEAR.
- **Bars**: DAY = one spin, YEAR = one orbit.

A panel that isn't featured dims to 35% opacity. It never leaves the frame.

## Motion rules

| | Spin direction | Spin period | Orbit period |
|---|---|---|---|
| Earth | Counter-clockwise (forwards) | 1 clock day (~24 h) | 365 clock days |
| Venus | Clockwise (backwards) | 243 clock days | 225 clock days |

- Every angle is a function of the clock value `d` (Earth days passed):
  - `venusSpin = -360 * d / 243`
  - `venusOrbit = 360 * d / 225`
  - `earthOrbit = 360 * d / 365`
- Earth's true spin is 360° per clock day. Cap the drawn speed at about 1.5 turns per second and add motion blur; the ×N counter shows the real count.

## Shots

| # | Time | Clock `d` | Featured | VO | Key action |
|---|---|---|---|---|---|
| 01 Hook | 0:00–0:04 | — (idle) | none (62% scrim) | "What if I told you there's a planet where one day lasts longer than a whole year?" | "1 DAY > 1 YEAR?" slams in over both moving panels |
| 02 Earth | 0:04–0:14 | 0 → 1 → 365 | Earth (Venus 35%, standby "?") | "On Earth, a day is one full spin on our axis: about 24 hours. A year is one full trip around the Sun: 365 days." | One slow spin fills DAY; then the clock speeds up and one orbit fills YEAR |
| 03 Venus race | 0:14–0:30 | 0 → 225 (linear) | Venus (Earth 80%) | "But on Venus, things get strange. It spins so slowly that one full rotation takes about 243 Earth days. Its trip around the Sun takes only 225 Earth days." | One clock drives both planets; the Venus DAY and YEAR bars race neck and neck |
| 04 Payoff | 0:30–0:42 | hold 225 → 243 | Venus | "So Venus finishes its year before it finishes a single day. You could have your birthday before the day ends!" | YEAR bar ✓ with a "HAPPY NEW YEAR" tag; DAY bar stuck at 93% "LOADING…", then completes at 243 |
| 05 End | 0:42–0:48 | 243 (idle loop) | both | "Follow for more weird facts about space." | Chips: Earth "DAY < YEAR", Venus "DAY > YEAR"; loops back to frame 1 |

## Audio

- Music: low synth pad and soft pulse (about 95 BPM) from 0:00. Hi-hat layer joins at 0:14 and a riser builds into 0:30. Drop to silence for one beat at the 0:30 impact. Resolve on the end card with about 0.5 s of tail.
- SFX: sub-boom on the hook slam; ticks on the clock; a chime when a bar completes; a "loading" blip loop on Venus's DAY bar; a party horn on "birthday".

## Palette

| Name | Hex |
|---|---|
| Space | `#070B18` |
| Panel | `#0F1630` |
| Earth | `#4DA3FF` |
| Venus | `#F2B24A` |
| Sun | `#FFC94A` |
| Text | `#F3F4F8` |
| Muted | `#A9B0C3` |
| Success | `#3DD68C` |

Fonts: Space Grotesk (headlines and numbers), Inter (labels).
