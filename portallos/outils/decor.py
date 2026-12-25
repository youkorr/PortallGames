#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Draws main/ui/heros.jpg, the picture of the PortallRetro card: an old
television lit by a game, a console and its pad. 608 x 400, whole JPEG blocks.

    python3 outils/decor.py
"""
import math
import os
import random
from PIL import Image, ImageChops, ImageDraw, ImageFilter

W, H, S = 608, 400, 3
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "main", "ui", "heros.jpg")

CYAN, CORAL, MINT = (0, 228, 255), (255, 92, 90), (43, 251, 181)


def mix(a, b, t):
    return tuple(round(x + (y - x) * t) for x, y in zip(a, b))


def vertical(size, stops):
    im = Image.new("RGB", (1, size[1]))
    for y in range(size[1]):
        t = y / (size[1] - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t <= t1:
                im.putpixel((0, y), mix(c0, c1, (t - t0) / (t1 - t0)))
                break
    return im.resize(size)


def glow(size, box, radius, colour, strength):
    m = Image.new("L", size)
    ImageDraw.Draw(m).ellipse(box, fill=int(255 * strength))
    m = m.filter(ImageFilter.GaussianBlur(radius))
    layer = Image.new("RGB", size, colour)
    return Image.composite(layer, Image.new("RGB", size), m)


def game():
    """The picture on the screen: 96 x 72 pixels of our own little game."""
    w, h = 96, 72
    im = vertical((w, h), [(0, (28, 16, 74)), (0.45, (116, 40, 120)), (0.72, (255, 122, 92)), (1, (255, 190, 110))])
    d = ImageDraw.Draw(im)
    r = random.Random(4)
    for _ in range(26):
        x, y = r.randrange(w), r.randrange(26)
        d.point((x, y), (255, 240, 220) if r.random() < .4 else (170, 130, 190))
    d.ellipse((51, 17, 79, 45), fill=(255, 224, 138))
    for y in (33, 37, 40, 43):                                          # the sun, cut by haze
        d.line((50, y, 80, y), (255, 160, 110))
    for x0, y0, c, step in ((0, 40, (92, 44, 122), 9), (0, 47, (58, 28, 96), 7)):
        x, y = x0, y0
        while x < w:                                                    # mountains
            x1, y1 = x + step, y0 + r.randrange(-9, 7)
            d.polygon([(x, y), (x1, y1), (x1, h), (x, h)], fill=c)
            x, y = x1, y1
    d.rectangle((0, 60, w, h), fill=(24, 74, 92))                       # ground, a brick a square
    d.line((0, 60, w, 60), CYAN)
    for x in range(-2, w, 8):
        d.line((x, 61, x, 65), (16, 50, 70))
        d.line((x + 4, 66, x + 4, h), (16, 50, 70))
    d.line((0, 65, w, 65), (16, 50, 70))
    for x, y, n in ((10, 45, 3), (34, 36, 2), (72, 48, 3)):             # platforms
        for i in range(n):
            d.rectangle((x + i * 6, y, x + i * 6 + 4, y + 4), fill=(255, 206, 92))
            d.line((x + i * 6, y + 4, x + i * 6 + 4, y + 4), (204, 124, 60))
    for x, y in ((14, 38), (20, 38), (37, 29), (78, 41)):               # coins
        d.rectangle((x, y, x + 1, y + 3), fill=(255, 246, 190))
    hero = ["...W...", "..WWWW.", "..WCCC.", "R.WWWW.", "RRRRR..", "R.WWW..", ".WWWWC.", "..W.W..", ".KK.KK."]
    tint = {"R": CORAL, "W": (240, 236, 250), "K": (70, 60, 110), "C": CYAN}                # an astronaut, a scarf
    for j, row in enumerate(hero):
        for i, c in enumerate(row):
            if c in tint:
                im.putpixel((44 + i, 51 + j), tint[c])
    foe = ["..MMM..", ".MMMMM.", "MKMMMKM", "MMMMMMM", "M.M.M.M"]
    for j, row in enumerate(foe):
        for i, c in enumerate(row):
            if c != ".":
                im.putpixel((64 + i, 55 + j), MINT if c == "M" else (16, 40, 40))
    for i in range(3):                                                  # lives
        d.rectangle((4 + i * 6, 4, 7 + i * 6, 6), fill=CORAL)
    return im


def rounded(d, box, r, **k):
    d.rounded_rectangle([v * S for v in box], r * S, **k)


def main():
    size = (W * S, H * S)
    im = vertical(size, [(0, (22, 13, 42)), (0.62, (47, 24, 74)), (1, (30, 16, 50))])
    im = ImageChops.add(im, glow(size, [v * S for v in (250, 40, 620, 300)], 70 * S, (150, 62, 128), .85))
    im = ImageChops.add(im, glow(size, [v * S for v in (330, 90, 560, 240)], 40 * S, (255, 140, 100), .38))
    d = ImageDraw.Draw(im)
    # wall panels, barely seen
    for x in range(0, W + 1, 76):
        d.line((x * S, 0, x * S, 292 * S), fill=(38, 20, 62), width=S)
    # a poster on the left wall
    rounded(d, (52, 44, 152, 178), 6, fill=(33, 19, 60))
    rounded(d, (58, 50, 146, 172), 3, fill=(52, 34, 96))
    d.ellipse([v * S for v in (80, 66, 124, 110)], fill=(255, 158, 92))
    d.polygon([v * S for v in (58, 150, 86, 112, 106, 138, 122, 118, 146, 150, 146, 172, 58, 172)], fill=(32, 20, 66))
    # the table
    table = vertical((W * S, 112 * S), [(0, (74, 38, 72)), (0.05, (54, 27, 62)), (1, (24, 13, 38))])
    im.paste(table, (0, 288 * S))
    im = ImageChops.add(im, glow(size, [v * S for v in (270, 300, 590, 344)], 16 * S, (190, 84, 96), .45))
    d = ImageDraw.Draw(im)

    # the television
    x0, y0, x1, y1 = 262, 52, 590, 300
    shade = Image.new("L", size)
    ImageDraw.Draw(shade).ellipse([v * S for v in (x0 - 6, 286, x1 + 6, 318)], fill=170)
    im = Image.composite(Image.new("RGB", size, (10, 5, 20)), im, shade.filter(ImageFilter.GaussianBlur(7 * S)))
    d = ImageDraw.Draw(im)
    d.line([v * S for v in (412, 54, 356, 8)], fill=(112, 86, 128), width=3 * S)            # aerials
    d.line([v * S for v in (440, 54, 502, 12)], fill=(112, 86, 128), width=3 * S)
    for x, y in ((356, 8), (502, 12)):
        d.ellipse([v * S for v in (x - 5, y - 5, x + 5, y + 5)], fill=CORAL)
    for x in (300, 530):
        rounded(d, (x, 292, x + 24, 308), 4, fill=(26, 14, 36))                              # feet
    body = Image.new("L", size)
    ImageDraw.Draw(body).rounded_rectangle([v * S for v in (x0, y0, x1, y1)], 30 * S, fill=255)
    im.paste(vertical(size, [(0, (120, 74, 110)), (0.13, (120, 74, 110)), (0.2, (92, 54, 96)), (0.75, (58, 32, 70)),
                             (1, (44, 24, 58))]), (0, 0), body)
    d = ImageDraw.Draw(im)
    rounded(d, (x0 + 14, y0 + 14, x1 - 74, y1 - 16), 26, fill=(24, 13, 34))                 # around the tube
    tube = (x0 + 24, y0 + 24, x1 - 84, y1 - 26)
    tw, th = (tube[2] - tube[0]) * S, (tube[3] - tube[1]) * S
    pic = game().resize((96 * 8, 72 * 8), Image.NEAREST).resize((tw, th), Image.LANCZOS)
    lines = Image.new("L", (1, th))
    for y in range(th):
        lines.putpixel((0, y), 255 if y % (th // 72 + 1) else 196)                           # scan lines
    pic = ImageChops.multiply(pic, Image.merge("RGB", [lines.resize((tw, th))] * 3))
    vig = Image.new("L", (tw, th), 120)
    ImageDraw.Draw(vig).rounded_rectangle((14 * S, 12 * S, tw - 14 * S, th - 12 * S), 40 * S, fill=255)
    pic = ImageChops.multiply(pic, Image.merge("RGB", [vig.filter(ImageFilter.GaussianBlur(15 * S))] * 3))
    mask = Image.new("L", (tw, th))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, tw - 1, th - 1), 22 * S, fill=255)
    light = Image.new("RGB", size)
    light.paste(pic, (tube[0] * S, tube[1] * S), mask)
    im = ImageChops.add(im, light.filter(ImageFilter.GaussianBlur(16 * S)).point(lambda v: v * .42))
    im.paste(pic, (tube[0] * S, tube[1] * S), mask)
    d = ImageDraw.Draw(im, "RGBA")
    d.polygon([v * S for v in (tube[0] + 26, tube[1] + 6, tube[0] + 86, tube[1] + 6, tube[0] + 40, tube[1] + 92,
                               tube[0] + 6, tube[1] + 92, tube[0] + 6, tube[1] + 30)], fill=(255, 255, 255, 15))
    kx = x1 - 38                                                                              # its buttons
    for y, turn in ((y0 + 46, -40), (y0 + 92, 60)):
        d.ellipse([v * S for v in (kx - 17, y - 17, kx + 17, y + 17)], fill=(30, 16, 42, 255))
        d.ellipse([v * S for v in (kx - 13, y - 13, kx + 13, y + 13)], fill=(154, 112, 140, 255))
        a = math.radians(turn - 90)
        d.line([v * S for v in (kx, y, kx + 11 * math.cos(a), y + 11 * math.sin(a))], fill=(30, 16, 42, 255), width=3 * S)
    for i in range(7):
        y = y0 + 134 + i * 9
        d.line([v * S for v in (kx - 17, y, kx + 17, y)], fill=(30, 16, 42, 255), width=4 * S)
    d.ellipse([v * S for v in (kx - 4, y1 - 42, kx + 4, y1 - 34)], fill=MINT + (255,))

    # the console: the two dots of the logo are its lights
    cx, cy = 318, 324
    shade = Image.new("L", size)
    ImageDraw.Draw(shade).ellipse([v * S for v in (cx - 12, cy + 26, cx + 172, cy + 52)], fill=160)
    im = Image.composite(Image.new("RGB", size, (10, 5, 20)), im, shade.filter(ImageFilter.GaussianBlur(6 * S)))
    d = ImageDraw.Draw(im)
    rounded(d, (cx, cy, cx + 160, cy + 40), 9, fill=(222, 212, 220))
    rounded(d, (cx, cy + 20, cx + 160, cy + 40), 9, fill=(164, 148, 172))
    rounded(d, (cx, cy + 17, cx + 160, cy + 30), 1, fill=(164, 148, 172))
    rounded(d, (cx + 44, cy - 9, cx + 116, cy + 8), 4, fill=(58, 40, 84))                    # a cartridge
    rounded(d, (cx + 52, cy - 5, cx + 108, cy + 4), 2, fill=CYAN)
    rounded(d, (cx + 40, cy + 6, cx + 120, cy + 11), 2, fill=(60, 44, 72))
    for x, c in ((cx + 134, CORAL), (cx + 147, MINT)):
        d.ellipse([v * S for v in (x - 4, cy + 26, x + 4, cy + 34)], fill=c)
    # its pad and the cable
    px, py = 500, 336
    pts = []
    for i in range(41):
        t = i / 40
        a, b, c, e = (cx + 158, cy + 30), (cx + 190, cy + 52), (px - 34, py - 34), (px + 10, py + 6)
        u = 1 - t
        pts.append(tuple(S * (u ** 3 * a[k] + 3 * u * u * t * b[k] + 3 * u * t * t * c[k] + t ** 3 * e[k])
                         for k in (0, 1)))
    d.line(pts, fill=(36, 20, 46), width=4 * S, joint="curve")
    shade = Image.new("L", size)
    ImageDraw.Draw(shade).ellipse([v * S for v in (px - 10, py + 24, px + 104, py + 48)], fill=160)
    im = Image.composite(Image.new("RGB", size, (10, 5, 20)), im, shade.filter(ImageFilter.GaussianBlur(6 * S)))
    d = ImageDraw.Draw(im)
    rounded(d, (px, py, px + 92, py + 38), 19, fill=(222, 212, 220))
    rounded(d, (px + 3, py + 3, px + 89, py + 33), 16, fill=(238, 230, 234))
    rounded(d, (px + 14, py + 14, px + 34, py + 21), 2, fill=(50, 34, 70))
    rounded(d, (px + 20, py + 8, px + 27, py + 27), 2, fill=(50, 34, 70))
    for x, y, c in ((px + 64, py + 22, CORAL), (px + 77, py + 14, CYAN)):
        d.ellipse([v * S for v in (x - 6, y - 6, x + 6, y + 6)], fill=c)
    for x in (px + 41, px + 50):
        rounded(d, (x, py + 20, x + 7, py + 23), 1.5, fill=(150, 134, 160))

    im = im.resize((W, H), Image.LANCZOS)
    # darker at the bottom left, under the words
    m = Image.new("L", (W, H))
    md = ImageDraw.Draw(m)
    md.ellipse((-260, 150, 330, 620), fill=235)
    im = Image.composite(Image.new("RGB", (W, H), (20, 10, 36)), im, m.filter(ImageFilter.GaussianBlur(56)))
    im.save(OUT, quality=88, subsampling=0, optimize=False, progressive=False)
    print(OUT, os.path.getsize(OUT), "bytes")


main()
