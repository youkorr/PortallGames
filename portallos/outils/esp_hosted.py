#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""Puts Espressif's esp_hosted, with the patches of tiers/correctifs, in tiers/espressif__esp_hosted (not in git).
Run by CMakeLists.txt; nothing to do when it is there already. esp_hosted.py portall: without our receive engine."""
from hashlib import sha256
from pathlib import Path
import io
import os
import shutil
import subprocess
import sys
import urllib.request
import zipfile

VERSION = "3.1.0"
ADRESSE = ("https://components-file.espressif.com/components/espressif/esp_hosted/"
           f"{VERSION}/espressif__esp_hosted-v{VERSION}.zip")
EMPREINTE = "6879c4babc9c1b8888dec9a019c497980f660395950cbb0a342f95d1cbc591f0"

tiers = Path(__file__).resolve().parent.parent / "tiers"
la, marque = tiers / "espressif__esp_hosted", tiers / "espressif__esp_hosted" / ".portallos"
correctifs = [p for p in sorted((tiers / "correctifs").glob("*.patch")) if "portall" not in sys.argv[1:] or "ortho-rx" not in p.name]
voulu = " ".join([VERSION, *(sha256(p.read_bytes()).hexdigest()[:16] for p in correctifs)])
if not marque.is_file() or marque.read_text() != voulu:
    print(f"esp_hosted {VERSION}")
    paquet = urllib.request.urlopen(ADRESSE, timeout=120).read()
    if sha256(paquet).hexdigest() != EMPREINTE:
        raise SystemExit("esp_hosted : le paquet reçu n'est pas celui attendu")
    if la.is_dir():
        shutil.rmtree(la)
    with zipfile.ZipFile(io.BytesIO(paquet)) as z:
        for nom in z.namelist():
            # Its examples have paths too long for Windows; the host build needs one header of them.
            if nom.startswith(("examples/", "tests/", "docs/")) and "/esp_hosted_bt_host_stack/" not in nom:
                continue
            z.extract(nom, la)
    # A plain folder, whatever repository is around it.
    ailleurs = {**os.environ, "GIT_CEILING_DIRECTORIES": str(tiers)}
    for p in correctifs:
        subprocess.run(["git", "apply", "--whitespace=nowarn", str(p)], cwd=la, env=ailleurs, check=True)
    marque.write_text(voulu)
