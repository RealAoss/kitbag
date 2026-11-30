"""Draw the app icon and write kitbag.ico, kitbag.icns and kitbag.png.

Needs Pillow (only to regenerate the icons; the app does not use it):
    pip install pillow && python packaging/make_icon.py
"""
import os

from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
TEAL, WHITE = (15, 118, 110, 255), (255, 255, 255, 255)


def draw(size: int = 1024) -> Image.Image:
    s = size / 1024
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle([64 * s, 64 * s, 960 * s, 960 * s], radius=220 * s, fill=TEAL)
    # handle
    d.arc([352 * s, 210 * s, 672 * s, 520 * s], start=180, end=360, fill=WHITE, width=int(64 * s))
    # bag body
    d.rounded_rectangle([232 * s, 360 * s, 792 * s, 820 * s], radius=90 * s, fill=WHITE)
    # clasp line
    d.rounded_rectangle([232 * s, 500 * s, 792 * s, 540 * s], radius=0, fill=TEAL)
    d.rounded_rectangle([470 * s, 470 * s, 554 * s, 580 * s], radius=18 * s, fill=TEAL)
    d.rounded_rectangle([490 * s, 490 * s, 534 * s, 560 * s], radius=10 * s, fill=WHITE)
    return img


if __name__ == "__main__":
    big = draw(1024)
    big.save(os.path.join(HERE, "kitbag.png"))
    big.save(os.path.join(HERE, "kitbag.ico"), sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    big.save(os.path.join(HERE, "kitbag.icns"))
    print("icons written")
