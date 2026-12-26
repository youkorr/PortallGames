#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""The Bluetooth engine on this PC, with dongles that exist only here: an old CSR, a recent one, an Atom Lite that loses
bytes, boards that are no dongle at all, one swapped for another. See cles.cpp.
  cles.py <work folder>              builds, then runs every scenario at once
  cles.py <work folder> <scenario>   one of them, already built
Needs g++."""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ICI = Path(__file__).resolve().parent
OS = ICI.parent.parent
MOTEUR = OS / 'components/usb_bluetooth'
SHIM = OS / 'components/esphome'
SCENARIOS = ('moderne', 'csr', 'csr11_court', 'csr11_statut', 'copie', 'atom', 'atom_pertes', 'atom_chute', 'ancien', 'bavard',
             'muet', 'autre', 'coupee', 'reste_muette', 'presse', 'listes', 'ecran', 'son', 'radio', 'radio_atom',
             'sans')
la = Path(sys.argv[1]).resolve()


def fabrique():
    faux = la / 'faux'
    # The engine, and the one file of the launcher that speaks to it.
    main = [OS / 'main' / n for n in ('bluetooth.cpp', 'manettes.cpp', 'pad.cpp')]
    sources = [*sorted(MOTEUR.glob('*.cpp')), SHIM / 'esphome.cpp', *main]
    dossiers = [MOTEUR, SHIM / 'include', OS / 'main']
    # Every header that is neither the engine's nor the shim's is ESP-IDF's or CherryUSB's: here, all of them are cles.h.
    for f in [*sources, *MOTEUR.glob('*.h'), *(SHIM / 'include').rglob('*.h')]:
        for nom in re.findall(r'^#include "([^"]+)"', f.read_text(), re.M):
            if not any((d / nom).is_file() for d in [f.parent, *dossiers]):
                (faux / nom).parent.mkdir(parents=True, exist_ok=True)
                (faux / nom).write_text('#pragma once\n#include "%s"\n' % (ICI / 'cles.h'))
    subprocess.run([sys.executable, '-B', str(OS / 'outils/firmware_rtl.py'), str(MOTEUR / 'firmware'),
                    str(faux / 'firmware_rtl.h')], check=True, stdout=subprocess.DEVNULL)
    # GARDE=thread looks for races instead.
    garde = os.getenv('GARDE', 'address,undefined')
    commun = ['g++', '-std=gnu++17', '-O1', '-g', '-Wall', '-Wextra', '-Wno-unused-parameter', '-Wno-missing-field-initializers',
              f'-fsanitize={garde}', '-DCONFIG_BT_BLUEDROID_ENABLED=1', '-DCONFIG_BT_A2DP_ENABLE=1', *[f'-I{d}' for d in dossiers], f'-I{faux}',
              f'-I{ICI}']
    if 'undefined' in garde:
        commun.append('-fno-sanitize-recover=undefined')
    objets, en_cours, rate = [], [], False
    for f in [*sources, ICI / 'cles.cpp']:
        while len(en_cours) >= (os.cpu_count() or 2):
            rate |= en_cours.pop(0).wait() != 0
        objets.append(la / f'{f.stem}.o')
        en_cours.append(subprocess.Popen([*map(str, commun), '-c', str(f), '-o', str(objets[-1])]))
    rate |= any([p.wait() for p in en_cours])
    if rate:
        sys.exit('compilation ratée')
    subprocess.run(['g++', f'-fsanitize={garde}', *map(str, objets), '-lpthread', '-o', str(la / 'cles')], check=True)


def court(nom):
    """One scenario; "listes" is three starts of the panel."""
    d = la / nom
    d.mkdir(exist_ok=True)
    (d / 'nvs.txt').unlink(missing_ok=True)
    env = {**os.environ, 'ASAN_OPTIONS': 'detect_leaks=0', 'TSAN_OPTIONS': 'report_signal_unsafe=0'}
    with open(la / f'{nom}.log', 'w') as journal:
        for etape in ('1', '2', '3') if nom == 'listes' else ('',):
            try:
                r = subprocess.run([str(la / 'cles'), str(d), nom, etape], stderr=journal, env=env, timeout=150).returncode
            except subprocess.TimeoutExpired:
                print(f'  RATE {nom} : pas fini', flush=True)
                r = 1
            if r:
                print(f'  RATE {nom}{etape} : code {r}, journal {la / nom}.log', flush=True)
                return r
    return 0


if len(sys.argv) > 2:
    sys.exit(court(sys.argv[2]))
la.mkdir(parents=True, exist_ok=True)
t = time.monotonic()
fabrique()
print(f'compilé ({time.monotonic() - t:.0f} s)', flush=True)
courent = [(n, subprocess.Popen([sys.executable, '-B', __file__, str(la), n])) for n in SCENARIOS]
rates = [n for n, p in courent if p.wait()]
print('clés :', 'tout est bon' if not rates else 'raté : ' + ', '.join(rates), f'({time.monotonic() - t:.0f} s)')
sys.exit(bool(rates))
