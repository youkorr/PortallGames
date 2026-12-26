#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Checks a build. verifie.py reglages <sdkconfig> [set] : every line of sdkconfig.defaults, then of sdkconfig.<set>, is in it.
verifie.py image <file.bin> [set] : Gil's launcher will take it (its lx_update.c), and it is the one of version.txt.
verifie.py complet <all.bin> <file.bin> : the whole flash, for a USB cable at 0x0: bootloader, table and that same image."""
from hashlib import md5, sha256
from pathlib import Path
import struct
import sys

ICI = Path(__file__).resolve().parent.parent
PROJET, PLACE = "launcher_waveshare_p4_7b", 0x680000


def reglages(chemin, jeu=""):
    eus = {}
    for ligne in Path(chemin).read_text().splitlines():
        if ligne.startswith("CONFIG_"):
            nom, _, v = ligne.partition("=")
            eus[nom] = v
        elif ligne.endswith(" is not set"):
            eus[ligne.split()[1]] = "n"
    voulus = {}
    for f in ["sdkconfig.defaults", *([f"sdkconfig.{jeu}"] if jeu else [])]:
        voulus.update(x.partition("=")[::2] for x in (ICI / f).read_text().splitlines() if x.startswith("CONFIG_"))
    # A setting that is hidden by another one, or gone with its patch, counts as off.
    faux = [f"{n} : voulu {v}, obtenu {eus.get(n, 'absent')}" for n, v in voulus.items() if eus.get(n, v if v in ("n", "0") else "") != v]
    if faux:
        raise SystemExit("réglages non pris :\n" + "\n".join(faux))
    print(f"{len(voulus)} réglages pris")


def image(chemin, jeu=""):
    b = Path(chemin).read_bytes()
    texte = lambda a, n: b[a:a + n].split(b"\0")[0].decode()
    version, projet = texte(48, 32), texte(80, 32)
    voulue = "PortallOS-" + (ICI / "version.txt").read_text().split()[0] + (f"-{jeu}" if jeu else "")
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


def complet(chemin, appli):
    b, a = Path(chemin).read_bytes(), Path(appli).read_bytes()
    vide = lambda d, f: b[d:f].count(0xFF) == f - d
    # The bootloader: this chip, DIO, 80 MHz, 16 MB, whole.
    assert vide(0, 0x2000) and b[0x2000] == 0xE9 and b[0x200C] == 18, "chargeur"
    assert (b[0x2002], b[0x2003]) == (2, 0x4F), b[0x2002:0x2004].hex()
    mini, maxi = struct.unpack_from("<HH", b, 0x200F)
    assert mini <= 100 and 100 <= maxi < 300, (mini, maxi)
    o = 0x2018
    for _ in range(b[0x2001]):
        o += 8 + struct.unpack_from("<I", b, o + 4)[0]
    o = 0x2000 + ((o - 0x2000) // 16 + 1) * 16           # its last byte is the sum
    assert b[0x2017] == 1 and sha256(b[0x2000:o]).digest() == b[o:o + 32], "empreinte du chargeur"
    assert o + 32 <= 0x8000 and vide(o + 32, 0x8000), "après le chargeur"
    # The table: the lines of partitions.csv, and its own sum.
    voulues = [[x.strip() for x in ligne.split(",")] for ligne in (ICI / "partitions.csv").read_text().splitlines()
               if ligne and ligne[0] != "#"]
    places, o = {}, 0x8000
    while b[o:o + 2] == b"\xaa\x50":
        debut, taille = struct.unpack_from("<II", b, o + 4)
        places[b[o + 12:o + 28].split(b"\0")[0].decode()] = debut, taille
        o += 32
    assert b[o:o + 2] == b"\xeb\xeb" and b[o + 16:o + 32] == md5(b[0x8000:o]).digest(), "somme de la table"
    assert places == {v[0]: (int(v[3], 0), int(v[4], 0)) for v in voulues}, places
    # No settings, nothing chosen: the bootloader starts the first place. The image is there, and the file ends with it.
    assert vide(places["nvs"][0], sum(places["nvs"])) and vide(places["otadata"][0], sum(places["otadata"])), "pas vierge"
    assert b[places["ota_0"][0]:] == a, "l'image n'est pas la même"
    print(f"complet : {len(b)} octets, à écrire en 0x0")
    print("SHA-256", sha256(b).hexdigest())


if __name__ == "__main__":
    {"reglages": reglages, "image": image, "complet": complet}[sys.argv[1]](*sys.argv[2:])
