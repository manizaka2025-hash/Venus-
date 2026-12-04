"""Estimate word times in audio/voiceover.mp3.

Phrase boundaries come from silence detection (ffmpeg silencedetect, -35 dB, 0.18 s);
words inside a phrase are placed by syllable count, then snapped to the nearest
energy onset in the audio.
"""
import re
import subprocess

import numpy as np

PHRASES = [  # (start, end, text) – from silencedetect
    (0.00, 1.35, "What if I told you"),
    (1.81, 5.92, "there's a planet where one day lasts longer than a whole year"),
    (6.82, 7.42, "On Earth"),
    (7.66, 10.24, "a day is one full spin on our axis"),
    (10.56, 11.80, "about twenty-four hours"),
    (12.38, 15.05, "A year is one full trip around the Sun"),
    (15.46, 17.22, "three hundred sixty-five days"),
    (17.95, 18.88, "But on Venus"),
    (19.32, 20.62, "things get strange"),
    (21.30, 22.80, "It spins so slowly that"),
    (22.99, 27.26, "one full rotation takes about two hundred forty-three Earth days"),
    (27.89, 29.05, "Its trip around the Sun"),
    (29.52, 31.90, "Only two hundred twenty-five Earth days"),
    (32.56, 34.33, "So Venus finishes its year"),
    (34.64, 36.76, "before it finishes a single day"),
    (37.38, 38.58, "You could have your birthday"),
    (38.78, 40.07, "before the day ends"),
    (40.72, 43.40, "Follow for more weird facts about space"),
]


def syllables(w):
    w = w.lower().replace("'", "")
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and n > 1 and not w.endswith("le"):
        n -= 1
    return max(1, n)


def envelope(path, sr=16000, hop=0.01):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    x = np.frombuffer(raw, np.float32)
    n = int(sr * hop)
    rms = np.sqrt(np.mean(x[: len(x) // n * n].reshape(-1, n) ** 2, axis=1))
    return 20 * np.log10(rms + 1e-6), hop


def word_times(path):
    db, hop = envelope(path)
    rise = np.diff(db, prepend=db[0])
    out = []
    for a, b, text in PHRASES:
        words = text.split()
        sy = [syllables(w) for w in words]
        total, acc = sum(sy), 0
        for w, s in zip(words, sy):
            t = a + (b - a) * acc / total
            if acc:  # snap to the strongest energy rise within ±0.12 s
                i0, i1 = int((t - 0.12) / hop), int((t + 0.12) / hop)
                t = (i0 + int(np.argmax(rise[i0:i1]))) * hop
            out.append((round(t, 2), w))
            acc += s
    return out


if __name__ == "__main__":
    for t, w in word_times("audio/voiceover.mp3"):
        print(f"{t:6.2f}  {w}")
