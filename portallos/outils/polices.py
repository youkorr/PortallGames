#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Makes main/ui/polices.cpp: the launcher's fonts, 4 bits a pixel.

    python3 outils/polices.py /usr/share/fonts/opentype/inter

The glyphs are drawn from Inter (https://github.com/rsms/inter, SIL Open Font
License 1.1, main/ui/INTER-OFL.txt), so polices.cpp stays under that licence.
"""
import os
import sys
from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "..", "main", "ui", "polices.cpp")

TEXT = "".join(map(chr, range(32, 127)))
FRENCH = "ÀÂÆÇÉÈÊËÎÏÔŒÙÛÜàâæçéèêëîïôœùûüÿ«»°·×’…–—•→←−"
FONTS = [                       # name, file, size, characters
    ("police_geante", "InterDisplay-SemiBold.otf", 68, " 0123456789,.%-−+"),
    ("police_titre", "InterDisplay-SemiBold.otf", 38, TEXT + FRENCH),
    ("police_grande", "InterDisplay-SemiBold.otf", 26, TEXT + FRENCH),
    ("police_forte", "Inter-SemiBold.otf", 19, TEXT + FRENCH),
    ("police_texte", "Inter-Regular.otf", 18, TEXT + FRENCH),
    ("police_petite", "Inter-Medium.otf", 15, TEXT + FRENCH),
]


def one(folder, name, file, size, chars):
    font = ImageFont.truetype(os.path.join(folder, file), size)
    big = ImageFont.truetype(os.path.join(folder, file), size * 16)     # advances in 1/16 px
    chars = sorted(set(chars), key=ord)
    glyphs, bits = [], bytearray()
    for c in chars:
        x0, y0, x1, y1 = font.getbbox(c, anchor="ls")
        w, h = max(0, x1 - x0), max(0, y1 - y0)
        offset = len(bits)
        if c == " " or not w or not h:
            w = h = 0
        else:
            m = Image.new("L", (w, h))
            ImageDraw.Draw(m).text((-x0, -y0), c, fill=255, font=font, anchor="ls")
            px = [(v * 15 + 127) // 255 for v in m.getdata()]
            for y in range(h):                              # each row starts on a byte
                row = px[y * w:(y + 1) * w] + [0]
                bits += bytes(row[i] << 4 | row[i + 1] for i in range(0, w, 2))
        glyphs.append((ord(c), offset, round(big.getlength(c)), x0, y0, w, h))
    pairs = []
    letters = [c for c in chars if c.isalpha() or c in "’.,-«»"]
    single = {c: big.getlength(c) for c in letters}
    for a in letters:
        for b in letters:
            k = round(big.getlength(a + b) - single[a] - single[b])
            if abs(k) >= 6:                                 # under 0.4 px: not seen
                pairs.append((ord(a) << 16 | ord(b), k))
    up, down = font.getmetrics()
    out = [f"static const uint8_t {name}_bits[] = {{"]
    for i in range(0, len(bits), 32):
        out.append(" " + ",".join(map(str, bits[i:i + 32])) + ",")
    out.append("};")
    out.append(f"static const Glyphe {name}_glyphes[] = {{")
    out += [f" {{{u},{o},{a},{x},{y},{w},{h}}}," for u, o, a, x, y, w, h in glyphs]
    out.append("};")
    out.append(f"static const Paire {name}_paires[] = {{")
    line = " "
    for k, v in sorted(pairs):
        line += f"{{{k}u,{v}}},"
        if len(line) > 150:
            out.append(line)
            line = " "
    out.append(line + "{0,0}")
    out.append("};")
    out.append(f"const Police {name} = {{{name}_glyphes, {len(glyphs)}, {name}_bits, {name}_paires, "
               f"{len(pairs)}, {up}, {down}}};")
    print(f"{name}: {len(glyphs)} glyphs, {len(bits)} bytes, {len(pairs)} pairs, {up}+{down}")
    return "\n".join(out)


def main():
    folder = sys.argv[1]
    text = ["// SPDX-License-Identifier: OFL-1.1",
            "// Glyphs of Inter, Copyright 2016-2023 The Inter Project Authors, SIL Open Font License 1.1",
            "// (INTER-OFL.txt). Made by outils/polices.py: do not edit.",
            '#include "polices.h"', ""]
    text += [one(folder, *f) for f in FONTS]
    with open(OUT, "w") as f:
        f.write("\n".join(text) + "\n")


main()
