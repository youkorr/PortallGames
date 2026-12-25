#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""The patch a Realtek dongle (TP-Link UB500) is given at start, made into C once for every ROM version:
firmware_rtl.py <folder of rtl8761bu_fw.bin and _config.bin> <header to write>"""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import rtlfw  # noqa: E402

ici, vers = Path(sys.argv[1]), Path(sys.argv[2])
images = rtlfw.images((ici / "rtl8761bu_fw.bin").read_bytes(), (ici / "rtl8761bu_config.bin").read_bytes())[0]
assert 0 < len(images) <= 4
texte = ["// Made by outils/firmware_rtl.py. The bytes are Realtek's: firmware/LICENCE.rtlwifi_firmware.txt",
         "#pragma once", "#include <stdint.h>"]
for rom, octets in sorted(images.items()):
    texte.append(f"static const uint8_t rtl_{rom}[] = {{")
    texte += [",".join(map(str, octets[i:i + 40])) + "," for i in range(0, len(octets), 40)]
    texte.append("};")
texte.append("static const struct { uint8_t rom; const uint8_t *octets; uint32_t n; } firmware_rtl[] = {")
texte += [f"  {{{rom}, rtl_{rom}, sizeof rtl_{rom}}}," for rom in sorted(images)]
texte.append("};\n")
nouveau = "\n".join(texte)
if not vers.is_file() or vers.read_text() != nouveau:
    vers.write_text(nouveau)
print(f"dongle Realtek : {len(images)} image(s), {sum(map(len, images.values()))} octets")
