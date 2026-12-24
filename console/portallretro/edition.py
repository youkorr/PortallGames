"""PortallRetro public edition: legal catalogue derived from the shared PortallGames sources.

No game, BIOS, firmware, key or game licence is ever part of this edition. The
catalogue leaves out systems that require personal licences or Xbox firmware,
and every core whose licence forbids commercial use.
"""
import re

NAME = "PortallRetro"
IMAGE = "portallretro:1.3"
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
# Systems only in the public edition, with free-licence cores. Folder: (name, core, extensions).
ADDED = {
    "atari2600": ("Atari 2600", "stella", "a26 bin"),
    "atari7800": ("Atari 7800", "prosystem", "a78"),
    "lynx": ("Atari Lynx", "handy", "lnx"),
    "atarist": ("Atari ST", "hatari", "st msa stx dim"),
    "amiga": ("Amiga", "puae", "adf adz dms ipf hdf hdz lha"),
}
# Thumbnail collections of the added systems (libretro-thumbnails names).
ADDED_COVERS = {
    "atari2600": "Atari_-_2600", "atari7800": "Atari_-_7800", "lynx": "Atari_-_Lynx",
    "atarist": "Atari_-_ST", "amiga": "Commodore_-_Amiga",
}
# Optional personal BIOS files, taken from roms/bios/<folder>. Never shipped.
OWN_BIOS = {
    "atari7800": "7800 BIOS (U).rom",
    "lynx": "lynxboot.img",
    "atarist": "tos.img",
    "amiga": "kick34005.A500, kick40068.A1200 …",
}
# Free replacements used when the player has no BIOS of their own:
# EmuTOS (GPL-2.0) for the Atari ST, downloaded from its official site at build time,
# and AROS, built into PUAE, for the Amiga.
EMUTOS = ("https://downloads.sourceforge.net/project/emutos/emutos/1.4/emutos-192k-1.4.zip",
          "59abac06a2d29b0864c5a7cfb2af65f022c337aed34188e174a9a08cc737e4bc",
          "emutos-192k-1.4/etos192us.img")
# IBM Plex Sans (OFL-1.1) for the menu, from IBM's own npm package: Debian 13 has no fonts-ibm-plex.
PLEX_FONT = ("https://registry.npmjs.org/@ibm/plex-sans/-/plex-sans-2.0.0.tgz",
             "2d3fe0bd0261a1941562bf9b793436ca66d97e334759ca316178d1b84cd2cf59",
             "package/fonts/complete/woff/", ("Regular", "Medium", "SemiBold", "Bold"))
# Cores downloaded from the Libretro buildbot. The Debian package provides
# Nestopia, Gambatte, mGBA, bsnes Mercury and DeSmuME.
BUILDBOT = ("play", "ppsspp", "clownmdemu", "gearsystem", "pcsx_rearmed", "mupen64plus_next", "azahar",
            "dolphin", "flycast", "mednafen_saturn", "yabause", "mame", "pcsx2", "cemu", "rpcs3",
            "stella", "prosystem", "handy", "hatari", "puae")
LICENCES = {
    "nestopia": "GPL-2.0-or-later", "bsnes_mercury_performance": "GPL-3.0", "gambatte": "GPL-2.0-only",
    "mgba": "MPL-2.0", "desmume": "GPL-2.0", "pcsx_rearmed": "GPL-2.0", "ppsspp": "GPL-2.0",
    "mupen64plus_next": "GPL-2.0", "azahar": "GPL-3.0-or-later", "dolphin": "GPL-2.0-or-later",
    "cemu": "MPL-2.0", "flycast": "GPL-2.0", "mednafen_saturn": "GPL-2.0-or-later",
    "yabause": "GPL-2.0-or-later",
    "clownmdemu": "AGPL-3.0", "gearsystem": "GPL-3.0-or-later", "mame": "GPL-2.0-or-later",
    "pcsx2": "GPL-3.0-or-later", "play": "MIT", "rpcs3": "GPL-2.0",
    "stella": "GPL-2.0-or-later", "prosystem": "GPL-2.0-or-later", "handy": "Zlib",
    "hatari": "GPL-2.0-or-later", "puae": "GPL-2.0-only",
}

ROW = re.compile(r'^    "(\w+)": \("([^"]+)", "(\w+)", "([^"]*)"\),$')


def library(text):
    """Rewrite the SYSTEMS table of library.py for the public edition."""
    out, seen, last = [], set(), None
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
        last = len(out)
    missing = (set(EXCLUDED) | set(REPLACED)) - seen
    if missing:
        raise ValueError("library.py ne contient plus " + ", ".join(sorted(missing)))
    if seen & set(ADDED):
        raise ValueError("library.py contient déjà " + ", ".join(sorted(seen & set(ADDED))))
    rows = [f'    "{key}": ("{name}", "{core}", "{exts}"),\n' for key, (name, core, exts) in ADDED.items()]
    out[last:last] = rows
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

# New rows for the PortallRetro menu (menu.py), appended after the shared rows.
NEW_STRINGS = {
    "format": ("Picture format", "Format de l’image", "Formato de imagen", "Bildformat", "Formato immagine",
               "Formato da imagem", "Beeldformaat", "Format obrazu", "Görüntü biçimi", "画面の比率"),
    "asmade": ("Original", "Original", "Original", "Original", "Originale", "Original", "Origineel", "Oryginalny",
               "Orijinal", "オリジナル"),
    "filled": ("Full screen", "Plein écran", "Pantalla completa", "Vollbild", "Schermo intero", "Ecrã inteiro",
               "Volledig scherm", "Pełny ekran", "Tam ekran", "全画面"),
    "formathelp": ("Full screen widens the 4:3 picture of TV consoles (PS1, PS2, N64…).",
                   "Plein écran élargit l’image 4:3 des consoles de salon (PS1, PS2, N64…).",
                   "Pantalla completa ensancha la imagen 4:3 de las consolas (PS1, PS2, N64…).",
                   "Vollbild verbreitert das 4:3-Bild der TV-Konsolen (PS1, PS2, N64…).",
                   "Schermo intero allarga l’immagine 4:3 delle console da TV (PS1, PS2, N64…).",
                   "Ecrã inteiro alarga a imagem 4:3 das consolas de TV (PS1, PS2, N64…).",
                   "Volledig scherm verbreedt het 4:3-beeld van tv-consoles (PS1, PS2, N64…).",
                   "Pełny ekran poszerza obraz 4:3 konsol telewizyjnych (PS1, PS2, N64…).",
                   "Tam ekran, TV konsollarının 4:3 görüntüsünü genişletir (PS1, PS2, N64…).",
                   "全画面は据え置き機の 4:3 映像を横に広げます（PS1、PS2、N64…）。"),
    "continue": ("Continue", "Reprendre", "Continuar", "Weiterspielen", "Continua", "Continuar",
                 "Verder spelen", "Kontynuuj", "Devam et", "続きから"),
    "surprise": ("Surprise me", "Au hasard", "Al azar", "Zufall", "A caso", "Aleatório",
                 "Verras me", "Losuj", "Rastgele", "おまかせ"),
    "open": ("Open", "Ouvrir", "Abrir", "Öffnen", "Apri", "Abrir", "Openen", "Otwórz", "Aç", "開く"),
    "home": ("Home", "Accueil", "Inicio", "Start", "Home", "Início", "Start", "Start", "Ana sayfa", "ホーム"),
    "last": ("last played", "dernier jeu", "último juego", "zuletzt gespielt", "ultimo gioco", "último jogo",
             "laatst gespeeld", "ostatnia gra", "son oynanan", "前回のゲーム"),
    "onegame": ("1 game", "1 jeu", "1 juego", "1 Spiel", "1 gioco", "1 jogo", "1 game", "1 gra", "1 oyun", "1 本"),
    "manygames": ("{} games", "{} jeux", "{} juegos", "{} Spiele", "{} giochi", "{} jogos", "{} games", "Gry: {}",
                  "{} oyun", "{} 本"),
    "page": ("Page", "Page", "Página", "Seite", "Pagina", "Página", "Pagina", "Strona", "Sayfa", "ページ"),
    "welcome": ("Add your games", "Ajoute tes jeux", "Añade tus juegos", "Spiele hinzufügen",
                "Aggiungi i tuoi giochi", "Adicione os seus jogos", "Voeg je games toe", "Dodaj swoje gry",
                "Oyunlarını ekle", "ゲームを追加"),
    "motion": ("Animations", "Animations", "Animaciones", "Animationen", "Animazioni", "Animações",
               "Animaties", "Animacje", "Animasyonlar", "アニメーション"),
    "motionhelp": ("Turn off on a slow Wi-Fi network.", "Désactiver si le Wi-Fi est lent.",
                   "Desactívalas si el Wi-Fi es lento.", "Bei langsamem WLAN ausschalten.",
                   "Disattivale se il Wi-Fi è lento.", "Desative se o Wi-Fi for lento.",
                   "Uitzetten bij traag wifi.", "Wyłącz przy wolnym Wi-Fi.", "Wi-Fi yavaşsa kapatın.",
                   "Wi-Fi が遅い場合はオフにします。"),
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
    keys = {line.split("|", 1)[0] for line in out}
    for key, values in NEW_STRINGS.items():
        if key in keys or len(values) != 10:
            raise ValueError("strings.txt • ligne " + key)
        out.append("|".join((key,) + values) + "\n")
    return "".join(out)
