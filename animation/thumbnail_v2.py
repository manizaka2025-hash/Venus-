"""Thumbnail for venus_reel_v2: clean v2 plate + "1 DAY > 1 YEAR 💀". Run: python3 animation/thumbnail_v2.py"""
import sys
sys.path.insert(0, "/home/user/Venus-/animation")
import render_v2 as V2
from PIL import Image, ImageDraw, ImageFont, ImageFilter

V2.draw_overlay = lambda cr, t: None            # clean plate: no captions
W, H = 1080, 1920
plate = Image.frombuffer("RGBA", (W, H), V2.frame(19.4), "raw", "BGRA", 0, 1).convert("RGBA")
bg = Image.new("RGBA", (W, H), (7, 11, 24, 255))
bg.paste(plate.crop((0, 0, W, H - 300)), (0, 300))           # move the planet down
bg.paste(plate.crop((0, 0, W, 300)), (0, 0))

FONT = "/root/.fonts/SpaceGrotesk-700.ttf"
f = ImageFont.truetype(FONT, 200)
WHITE, AMBER = (243, 244, 248, 255), (242, 178, 74, 255)

# darken the top for contrast
shade = Image.new("L", (W, H), 0)
d = ImageDraw.Draw(shade)
for y in range(0, 900):
    d.line([(0, y), (W, y)], fill=int(170 * max(0, 1 - y / 900) ** 1.2))
bg = Image.composite(Image.new("RGBA", (W, H), (7, 11, 24, 255)), bg, shade)

def emoji(ch, size):
    ef = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoColorEmoji.ttf", 109)
    im = Image.new("RGBA", (160, 160), (0, 0, 0, 0))
    ImageDraw.Draw(im).text((10, 10), ch, font=ef, embedded_color=True)
    im = im.crop(im.getbbox())
    return im.resize((int(im.width * size / im.height), size), Image.LANCZOS)

# line 1: "1 DAY >"   line 2: "1 YEAR 💀"
lines = [[("1 DAY", WHITE), (" >", AMBER)], [("1 YEAR", WHITE)]]
skull = emoji("\U0001F480", 170)
layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
ld = ImageDraw.Draw(layer)
ys = [320, 560]
for i, (parts, y) in enumerate(zip(lines, ys)):
    widths = [ld.textlength(s, font=f) for s, _ in parts]
    total = sum(widths) + (skull.width + 30 if i == 1 else 0)
    x = (W - total) / 2
    for (s, col), w in zip(parts, widths):
        ld.text((x, y), s, font=f, fill=col)
        x += w
    if i == 1:
        layer.alpha_composite(skull, (int(x + 30), y + 18))
shadow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
shadow.putalpha(layer.getchannel("A").filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.85)))
out = bg.copy()
out.alpha_composite(shadow, (0, 10))
out.alpha_composite(layer)
out.convert("RGB").save("/home/user/Venus-/output/venus_reel_v2_thumbnail.png")
