#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Compiles what does not need the board and tries it here: python3 outils/essais.py <work folder>"""
from pathlib import Path
import subprocess
import sys

ICI = Path(__file__).resolve().parent.parent
la = Path(sys.argv[1])
(la / "faux").mkdir(parents=True, exist_ok=True)
(la / "faux" / "esp_log.h").write_text(
    "#pragma once\n#include <cstdio>\n" + "".join(
        f"#define ESP_LOG{n}(tag, ...) ((void) (tag), (void) sizeof(printf(__VA_ARGS__)))\n" for n in "EWIDV"))
sources = ["outils/essais.cpp", "main/image.cpp", "main/pad.cpp", "main/essai.cpp", "main/ui/pages.cpp", "main/ui/toile.cpp",
           "main/ui/polices.cpp",
           *(f"components/usb_bluetooth/{n}.cpp" for n in ("hid_descriptor", "hci_ledger", "hci_quirks", "serial_line"))]
drapeaux = ["-std=gnu++17", "-O2", "-g", "-Wall", "-Wextra", "-Wno-unused-parameter", "-fsanitize=address,undefined",
            "-fno-sanitize-recover=undefined", f"-I{ICI}/main", f"-I{ICI}/components/esphome/include",
            f"-I{ICI}/components/usb_bluetooth", f"-I{la}/faux"]
travaux = []
for s in sources:
    o = la / (Path(s).stem + ".o")
    travaux.append((subprocess.Popen(["g++", *drapeaux, "-c", str(ICI / s), "-o", str(o)]), o))
if any([t.wait() for t, _ in travaux]):
    sys.exit("compilation ratée")
subprocess.run(["g++", "-fsanitize=address,undefined", *[str(o) for _, o in travaux], "-o", str(la / "essais")], check=True)
sys.exit(subprocess.run([str(la / "essais")]).returncode)
