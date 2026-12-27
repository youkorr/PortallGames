#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Draws the launcher's pages on this PC, with the board's own code.

    python3 outils/apercu.py <an existing folder>
"""
import os
import subprocess
import sys
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
UI = os.path.join(HERE, "..", "main", "ui")


def main():
    out = os.path.abspath(sys.argv[1])
    with open(os.path.join(out, "heros.rgb"), "wb") as f:
        f.write(Image.open(os.path.join(UI, "heros.jpg")).convert("RGB").tobytes())
    tool = os.path.join(out, "apercu")
    version = open(os.path.join(HERE, "..", "version.txt")).read().split()[0]
    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-fsanitize=address,undefined", f'-DVERSION="{version}"', "-o", tool,
                    os.path.join(HERE, "apercu.cpp")] + [os.path.join(UI, f) for f in ("pages.cpp", "toile.cpp", "polices.cpp")],
                   check=True)
    subprocess.run([tool, out, os.path.join(out, "heros.rgb")], check=True)
    for f in sorted(os.listdir(out)):
        if f.endswith(".ppm"):
            Image.open(os.path.join(out, f)).save(os.path.join(out, f[:-4] + ".png"))
            print(f[:-4])


main()
