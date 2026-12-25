#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Checks a build. verifie.py reglages <sdkconfig> : every line of sdkconfig.defaults is in it.
verifie.py image <file.bin> : Gil's launcher will take it (its lx_update.c), and it is the one of version.txt."""
from hashlib import sha256
from pathlib import Path
import sys

ICI = Path(__file__).resolve().parent.parent
PROJET, PLACE = "launcher_waveshare_p4_7b", 0x680000


def reglages(chemin):
    eus = {}
    for ligne in Path(chemin).read_text().splitlines():
        if ligne.startswith("CONFIG_"):
            nom, _, v = ligne.partition("=")
            eus[nom] = v
        elif ligne.endswith(" is not set"):
            eus[ligne.split()[1]] = "n"
    voulus = [x.partition("=")[::2] for x in (ICI / "sdkconfig.defaults").read_text().splitlines() if x.startswith("CONFIG_")]
    faux = [f"{n} : voulu {v}, obtenu {eus.get(n, 'absent')}" for n, v in voulus if eus.get(n, "n") != v]
    if faux:
        raise SystemExit("réglages non pris :\n" + "\n".join(faux))
    print(f"{len(voulus)} réglages pris")


def image(chemin):
    b = Path(chemin).read_bytes()
    texte = lambda a, n: b[a:a + n].split(b"\0")[0].decode()
    version, projet = texte(48, 32), texte(80, 32)
    voulue = "PortallOS-" + (ICI / "version.txt").read_text().split()[0]
    assert b[0] == 0xE9 and int.from_bytes(b[12:14], "little") == 18, "pas une image ESP32-P4"
    assert b[32:36] == bytes.fromhex("3254cdab"), "pas de description"
    assert projet == PROJET, projet
    assert version == voulue, version
    # The revisions of the chip it accepts: this board has a v1.x.
    mini, maxi = int.from_bytes(b[15:17], "little"), int.from_bytes(b[17:19], "little")
    assert mini <= 100 and 100 <= maxi < 300, (mini, maxi)
    assert len(b) <= PLACE, len(b)
    # Its own checksum: SHA-256 of all that comes before.
    assert b[23] == 1 and sha256(b[:-32]).digest() == b[-32:], "empreinte interne"
    print(f"{projet} {version}, {len(b)} octets sur {PLACE}, puces {mini} à {maxi}")
    print("SHA-256", sha256(b).hexdigest())


if __name__ == "__main__":
    {"reglages": reglages, "image": image}[sys.argv[1]](sys.argv[2])
