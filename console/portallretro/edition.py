"""PortallRetro public edition: legal catalogue derived from the shared PortallGames sources.

No game, BIOS, firmware, key or game licence is ever part of this edition. The
catalogue leaves out systems that require personal licences or Xbox firmware,
and every core whose licence forbids commercial use.
"""
import re

NAME = "PortallRetro"
IMAGE = "portallretro:1.0"
OWNER = "portallretro-1"
# Systems removed from the public catalogue.
EXCLUDED = ("psvita", "xbox", "xbox360", "fbneo")
# Non-commercial cores replaced by GPL or AGPL cores.
REPLACED = {
    "megadrive": "clownmdemu",
    "megacd": "clownmdemu",
    "mastersystem": "gearsystem",
    "gamegear": "gearsystem",
    "sg1000": "gearsystem",
    "neogeo": "mame",
}
FORBIDDEN_CORES = ("vita3k", "xemu", "xenia_edge", "genesis_plus_gx", "fbneo", "picodrive", "snes9x")
# Cores downloaded from the Libretro buildbot. The Debian package provides
# Nestopia, Gambatte, mGBA, bsnes Mercury and DeSmuME.
BUILDBOT = ("play", "ppsspp", "clownmdemu", "gearsystem", "pcsx_rearmed", "mupen64plus_next", "azahar",
            "dolphin", "flycast", "mednafen_saturn", "mame", "pcsx2", "cemu", "rpcs3")
LICENCES = {
    "nestopia": "GPL-2.0-or-later", "bsnes_mercury_performance": "GPL-3.0", "gambatte": "GPL-2.0-only",
    "mgba": "MPL-2.0", "desmume": "GPL-2.0", "pcsx_rearmed": "GPL-2.0", "ppsspp": "GPL-2.0",
    "mupen64plus_next": "GPL-2.0", "azahar": "GPL-3.0-or-later", "dolphin": "GPL-2.0-or-later",
    "cemu": "MPL-2.0", "flycast": "GPL-2.0", "mednafen_saturn": "GPL-2.0-or-later",
    "clownmdemu": "AGPL-3.0", "gearsystem": "GPL-3.0-or-later", "mame": "GPL-2.0-or-later",
    "pcsx2": "GPL-3.0-or-later", "play": "MIT", "rpcs3": "GPL-2.0",
}

ROW = re.compile(r'^    "(\w+)": \("([^"]+)", "(\w+)", "([^"]*)"\),$')


def library(text):
    """Rewrite the SYSTEMS table of library.py for the public edition."""
    out, seen = [], set()
    for line in text.splitlines(keepends=True):
        match = ROW.match(line.rstrip("\n"))
        if not match:
            out.append(line)
            continue
        key, name, core, exts = match.groups()
        seen.add(key)
        if key in EXCLUDED:
            continue
        core = REPLACED.get(key, core)
        out.append(f'    "{key}": ("{name}", "{core}", "{exts}"),\n')
    missing = (set(EXCLUDED) | set(REPLACED)) - seen
    if missing:
        raise ValueError("library.py ne contient plus " + ", ".join(sorted(missing)))
    return "".join(out)


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError("Motif attendu une fois : " + old)
    return text.replace(old, new)


# Player-facing texts of the public edition. Columns: en fr es de it pt nl pl tr ja.
STRINGS = {
    "frompc": ("Open the private PortallRetro share on your PC.", "Ouvre le partage privé PortallRetro sur ton PC.",
               "Abre la carpeta privada PortallRetro en el PC.", "Öffne die private Freigabe PortallRetro auf dem PC.",
               "Apri la condivisione privata PortallRetro sul PC.", "Abra a pasta privada PortallRetro no PC.",
               "Open de privémap PortallRetro op je pc.", "Otwórz prywatny udział PortallRetro na komputerze.",
               "Bilgisayarda özel PortallRetro paylaşımını aç.", "PC で非公開の共有フォルダー PortallRetro を開きます。"),
    "drop": ("Copy your own games into PortallRetro\\roms, then refresh.",
             "Copie tes propres jeux dans PortallRetro\\roms puis actualise.",
             "Copia tus propios juegos en PortallRetro\\roms y actualiza.",
             "Eigene Spiele nach PortallRetro\\roms kopieren, dann neu laden.",
             "Copia i tuoi giochi in PortallRetro\\roms e aggiorna.",
             "Copie os seus próprios jogos para PortallRetro\\roms e atualize.",
             "Kopieer je eigen games naar PortallRetro\\roms en ververs.",
             "Skopiuj własne gry do PortallRetro\\roms i odśwież.",
             "Kendi oyunlarını PortallRetro\\roms klasörüne kopyala ve yenile.",
             "自分のゲームを PortallRetro\\roms にコピーして更新します。"),
}


def strings(text):
    """Replace whole rows of strings.txt, keeping their column count."""
    out = []
    done = set()
    for line in text.splitlines(keepends=True):
        key = line.split("|", 1)[0]
        if key in STRINGS:
            if line.count("|") != len(STRINGS[key]):
                raise ValueError("strings.txt • colonnes inattendues pour " + key)
            line = "|".join((key,) + STRINGS[key]) + "\n"
            done.add(key)
        out.append(line)
    if done != set(STRINGS):
        raise ValueError("strings.txt • lignes absentes")
    return "".join(out)
