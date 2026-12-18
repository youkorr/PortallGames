#!/bin/bash
# PortallGames - local Unraid template. No service is stopped or removed.
set -euo pipefail
templates=/boot/config/plugins/dockerMan/templates-user
roms=/mnt/user/PortallGames/roms
baseimage=portall-games:1.0-preview2
image=$baseimage
name=PortallGames
case ${1:-simple} in
 simple) ;;
 complet) name=PortallGames-Plus; image=portall-games:1.0-catalogue1 ;;
 *) echo "Choisir simple ou complet"; exit 1 ;;
esac
[[ -f /etc/unraid-version && -d $roms && ! -L $roms ]] || { echo "Installation Unraid Preview requise"; exit 1; }
docker image inspect "$baseimage" >/dev/null
screen=$(docker inspect -f '{{range .Config.Env}}{{println .}}{{end}}' portall-games-one | sed -n 's/^PG_SCREEN=//p')
[[ $screen =~ ^[0-9A-F]{8}$ && $screen != 00000000 ]] || { echo 'ID écran incorrect'; exit 1; }
node=/dev/dri/renderD128
gid=$(stat -c %g "$node")
mkdir -p "$templates"
xml=$templates/my-$name.xml
[[ ! -e $xml ]] || { echo "Modèle déjà présent : $xml. Utiliser Modifier."; exit 1; }
if [[ $name == PortallGames-Plus ]]; then
tmp=$(mktemp -d /mnt/user/appdata/portall-games/.catalogue.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
cd "$tmp"

cat > library.py <<'END_PG'
"""Local read-only ROM catalogue. Never interpret a filename as an option or a core."""
from dataclasses import dataclass
import json
from pathlib import Path
import re

# Folder -> display name, module, accepted single-file formats.
SYSTEMS = {
    "psp": ("PSP", "ppsspp", "iso cso pbp"),
    "psx": ("PlayStation", "pcsx_rearmed", "chd pbp cue"),
    "nes": ("NES", "nestopia", "nes"),
    "snes": ("Super Nintendo", "bsnes_mercury_performance", "sfc smc"),
    "gb": ("Game Boy", "gambatte", "gb"),
    "gbc": ("Game Boy Color", "gambatte", "gbc"),
    "gba": ("Game Boy Advance", "mgba", "gba"),
    "nds": ("Nintendo DS", "desmume", "nds"),
    "megadrive": ("Mega Drive", "genesis_plus_gx", "md gen bin"),
    "mastersystem": ("Master System", "genesis_plus_gx", "sms"),
    "gamegear": ("Game Gear", "genesis_plus_gx", "gg"),
    "n64": ("Nintendo 64", "mupen64plus_next", "n64 z64 v64"),
    "3ds": ("Nintendo 3DS", "azahar", "3ds 3dsx cci cxi"),
    "gamecube": ("GameCube", "dolphin", "gcm iso rvz gcz"),
    "wii": ("Wii", "dolphin", "wbfs iso rvz gcz"),
    "wiiu": ("Wii U", "cemu", "wua wud wux rpx"),
    "dreamcast": ("Dreamcast", "flycast", "chd cdi cue gdi"),
    "saturn": ("Saturn", "mednafen_saturn", "cue chd ccd"),
    "fbneo": ("FinalBurn Neo", "fbneo", "zip 7z"),
    "neogeo": ("Neo Geo", "fbneo", "zip 7z"),
    "mame": ("MAME", "mame", "zip 7z"),
    "ps2": ("PlayStation 2", "pcsx2", "iso chd cso cue zso"),
    "ps3": ("PlayStation 3", "rpcs3", "iso self bin"),
    "xbox": ("Xbox", "xemu", "iso xiso chd"),
    "xbox360": ("Xbox 360", "xenia_edge", "iso xex"),
    "megacd": ("Mega-CD", "genesis_plus_gx", "cue chd"),
    "sg1000": ("SG-1000", "genesis_plus_gx", "sg"),
}
APP = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Game:
    uid: str
    path: Path
    platform: str
    title: str

    @property
    def system(self):
        return SYSTEMS[self.platform][0]

    @property
    def core(self):
        name = SYSTEMS[self.platform][1] + "_libretro.so"
        return APP / "pad" / name


def scan(root):
    games = []
    for folder, (_, _, formats) in SYSTEMS.items():
        path = root / folder
        if not path.is_dir() or path.is_symlink():
            continue
        for rom in path.rglob("*"):
            rel = rom.relative_to(root)
            if any(part.startswith(".") for part in rel.parts):
                continue
            if rom.suffix[1:].lower() not in formats.split() or rom.is_symlink():
                continue
            if not rom.is_file() or not rom.stat().st_size:
                continue
            if folder == "ps3" and rom.suffix.lower() == ".bin" and rom.name.upper() != "EBOOT.BIN":
                continue
            if folder == "xbox360" and len(rel.parts)>2 and rom.suffix.lower()==".xex" and rom.name.lower()!="default.xex":
                continue
            title = re.sub(r"(?:\s*\([^()]+\)|\s*\[[^\]]+\])+$", "", rom.stem)
            games.append(Game(str(rel), rom, folder, title.strip() or rom.stem))
    # Direct deposits use only unambiguous single-file extensions.
    if root.is_dir():
        for rom in root.iterdir():
            if rom.name.startswith(".") or rom.is_symlink() or not rom.is_file():
                continue
            ext = rom.suffix[1:].lower()
            matches = [f for f, (_, _, types) in SYSTEMS.items() if ext in types.split()]
            if len(matches) == 1 and ext not in {"bin","cue","ccd","gdi","rpx","self","xex"} and rom.stat().st_size:
                games.append(Game(rom.name, rom, matches[0], rom.stem))
    games.sort(key=lambda g: (g.title.casefold(), g.uid))
    games.append(Game("@demo", APP / "Comete.nes", "nes", "Comète"))
    return games


class Library:
    def __init__(self, root, data):
        self.root = root
        self.file = data / "library.json"
        self.favorites = set()
        self.recent = []
        if self.file.is_file():
            state = json.loads(self.file.read_text())
            self.favorites = set(state["favorites"])
            self.recent = state["recent"]
        self.all = scan(root)
        self.tab = self.pos = 0
        self.filter()

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(favorites=sorted(self.favorites), recent=self.recent)))
        tmp.replace(self.file)

    def filter(self):
        if self.tab == 1:
            self.games = [g for g in self.all if g.uid in self.favorites]
        elif self.tab == 2:
            games = {g.uid: g for g in self.all}
            self.games = [games[k] for k in self.recent if k in games]
        else:
            self.games = self.all
        self.pos = max(0, min(self.pos, len(self.games)-1))

    @property
    def current(self):
        return self.games[self.pos] if self.games else None

    def played(self, game):
        self.recent = [game.uid] + [uid for uid in self.recent if uid != game.uid][:31]
        self.save()
        if self.tab == 2:
            self.pos = 0
            self.filter()

    def action(self, event):
        if event == "refresh":
            self.all = scan(self.root)
        elif event == "fav" and self.current:
            self.favorites.symmetric_difference_update([self.current.uid])
            self.save()
        elif event in ("up", "down") and self.games:
            self.pos = (self.pos + (1 if event == "down" else -1)) % len(self.games)
        elif event in ("next", "prev"):
            self.pos += 4 if event == "next" else -4
        elif event in ("left", "right"):
            self.tab = (self.tab + (1 if event == "right" else -1)) % 3
            self.pos = 0
        elif event.startswith("tab:"):
            self.tab = int(event[4:])
            self.pos = 0
        elif event.startswith("row:"):
            self.pos = int(event[4:])
        self.filter()
END_PG
cat > pad.c <<'END_PG'
// SPDX-License-Identifier: MIT
// PortallGames. A libretro input adapter, linked to exactly one core per build.
// The ELF dependency supplies all other entry points, including retro_run.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdint.h>
#include <stdlib.h>
#include <unistd.h>

typedef void (*poll_cb)(void);
typedef int16_t (*state_cb)(unsigned, unsigned, unsigned, unsigned);
static poll_cb upstream_poll;
static state_cb upstream_state;
static int fd = -1;

// Direct copy of the PG2 little-endian J payload on x86-64.
struct pad {
    uint32_t buttons;
    int16_t axes[4];
    uint16_t triggers[2];
};
_Static_assert(sizeof(struct pad) == 16, "PG2 pad layout");
static struct pad last;

static void poll_pad(void) {
    if (upstream_poll) upstream_poll();
    if (fd >= 0 && pread(fd, &last, sizeof last, 0) != sizeof last)
        last = (struct pad){0};
}

static int16_t pad_state(unsigned port, unsigned device, unsigned index, unsigned id) {
    if (fd >= 0 && port == 0) {
        // RETRO_DEVICE_JOYPAD, in RetroPad order B Y Select Start U D L R A X ...
        static const uint8_t bits[] = {0, 2, 8, 9, 16, 17, 18, 19, 1, 3, 4, 5, 6, 7, 10, 11};
        if ((device & 255) == 1 && index == 0) {
            if (id < 16) return (last.buttons >> bits[id]) & 1;
            if (id == 256) { // RETRO_DEVICE_ID_JOYPAD_MASK
                uint16_t mask = 0;
                for (unsigned i = 0; i < 16; ++i)
                    mask |= ((last.buttons >> bits[i]) & 1) << i;
                return (int16_t)mask;
            }
        }
        // RETRO_DEVICE_ANALOG. Libretro expects signed axes and positive triggers.
        if ((device & 255) == 5) {
            if (index < 2 && id < 2) {
                int16_t v = last.axes[2*index + id];
                return v == INT16_MIN ? -32767 : v;
            }
            if (index == 2 && id < 16) {
                if ((id == 12 || id == 13) && last.triggers[id-12])
                    return last.triggers[id-12] >> 1;
                return ((last.buttons >> bits[id]) & 1) ? 32767 : 0;
            }
        }
    }
    return upstream_state ? upstream_state(port, device, index, id) : 0;
}

void retro_set_input_poll(poll_cb cb) {
    void (*next)(poll_cb) = dlsym(RTLD_NEXT, "retro_set_input_poll");
    if (!next) abort();
    const char *s = getenv("PG_PAD_FD");
    fd = s && atoi(s) >= 3 ? atoi(s) : -1;
    upstream_poll = cb;
    next(poll_pad);
}

void retro_set_input_state(state_cb cb) {
    void (*next)(state_cb) = dlsym(RTLD_NEXT, "retro_set_input_state");
    if (!next) abort();
    upstream_state = cb;
    next(pad_state);
}
END_PG
cat > install.py <<'END_PG'
from pathlib import Path
import zipfile, subprocess, hashlib, sys, ctypes
from library import SYSTEMS
base = Path.cwd()
(base/'pad').mkdir(exist_ok=True)
for path in sorted(Path('inputs').glob('*.zip')):
    core = path.stem
    assert core in {row[1] for row in SYSTEMS.values()}
    name = core + '_libretro.so'
    with zipfile.ZipFile(path) as z:
        info = z.getinfo(name)
        if info.file_size > 600*1024**2 or info.CRC != int(path.with_suffix('.crc').read_text(),16):
            raise ValueError('Index différent pour ' + core)
        data = z.read(info)
    if data[:6]!=b'\x7fELF\x02\x01' or data[16:20]!=b'\x03\0>\0':
        raise ValueError(name)
    print(name,hashlib.sha256(data).hexdigest(),flush=True)
    (base/name).write_bytes(data)
    del data
    subprocess.run(['cc','-fPIC','-O2','-shared','-o','pad/'+name,'pad.c','-Wl,-z,now,-z,relro,--no-as-needed','-Wl,-rpath,'+str(base),str(base/name),'-ldl'],check=True)
END_PG
cat > probe.py <<'END_PG'
import ctypes,sys,os
from pathlib import Path
for name in sorted(Path('pad').glob('*_libretro.so')):
    pid=os.fork()
    if not pid:
        try:
            mod=ctypes.CDLL(str(name.resolve()))
            for symbol in ('retro_init','retro_load_game','retro_run','retro_set_input_state'):
                getattr(mod,symbol)
            os._exit(0)
        except Exception as e:
            print(name,e,flush=True)
            os._exit(1)
    if os.waitpid(pid,0)[1]:
        raise RuntimeError(str(name))
    print("OK",name,flush=True)
END_PG

base=https://buildbot.libretro.com/nightly/linux/x86_64/latest
get(){ curl --proto '=https' --proto-redir '=https' -fsSL --retry 3 --max-time 300 --max-filesize 314572800 "$1" -o "$2"; }
mkdir inputs
get "$base/.index-extended?pg=$(date +%s)" inputs/index
for c in mupen64plus_next azahar dolphin flycast mednafen_saturn fbneo mame pcsx2 cemu xemu rpcs3 xenia_edge; do
    f=${c}_libretro.so.zip
    crc=$(awk -v f="$f" '$3==f{print $2}' inputs/index)
    [[ $crc =~ ^[0-9a-f]{8}$ ]] || { echo "Module absent de Libretro $c"; exit 1; }
    echo "$c $crc"
    echo "$crc" > "inputs/$c.crc"
    get "$base/$f?crc=$crc" "inputs/$c.zip"
done
cat > Dockerfile <<'EOF'
FROM portall-games:1.0-preview2 AS compile
USER root
WORKDIR /opt/pg
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY inputs/ inputs/
COPY pad.c install.py library.py ./
RUN python3 -B install.py
FROM portall-games:1.0-preview2
USER root
WORKDIR /opt/pg
RUN apt-get update && apt-get install -y --no-install-recommends libusb-1.0-0 libcurl4t64 libgomp1 libxi6 libudev1 libepoxy0 libsamplerate0 libvulkan1 libopengl0 liblz4-1 libfontconfig1 && rm -rf /var/lib/apt/lists/*
COPY --from=compile /opt/pg/*_libretro.so ./
COPY --from=compile /opt/pg/pad/ pad/
COPY --chmod=644 library.py probe.py ./
RUN python3 -c 'from library import SYSTEMS; assert len(set(s[1] for s in SYSTEMS.values()))==20' && sed -i '/^    size = resolution(read(sock,7))/a\    lib.action("refresh")' app.py && python3 -m py_compile app.py && sed -i 's/aperçu 2/catalogue 1/' app.py
USER 99:100
EOF
docker build -t "$image" .
opts=(--rm --network none --read-only --memory=2g --cap-drop=ALL --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777)
docker run "${opts[@]}" --entrypoint python3 "$image" -B probe.py
docker run "${opts[@]}" --device "$node:$node:rw" --group-add "$gid" "$image" --check 2>&1 | tee validation.log
grep -Fq 'DRM OK' validation.log && grep -Ei 'Renderer:.*Intel' validation.log || { echo "Rendu Intel non confirmé"; exit 1; }
for folder in psp psx nes snes gb gbc gba nds megadrive mastersystem gamegear n64 3ds gamecube wii wiiu dreamcast saturn fbneo neogeo mame ps2 ps3 xbox xbox360 megacd sg1000; do
    if [[ ! -e $roms/$folder && ! -L $roms/$folder ]]; then
        install -d -m 2775 -o nobody -g users "$roms/$folder"
    fi
done
fi

set -C
cat > "$xml" <<XML
<?xml version="1.0" encoding="utf-8"?>
<Container version="2">
<Name>$name</Name>
<Repository>$image</Repository>
<Registry/>
<Network>host</Network>
<MyIP/>
<Shell>sh</Shell>
<Privileged>false</Privileged>
<Support>https://github.com/youkorr/PortallGames</Support>
<Project>https://github.com/youkorr/PortallGames</Project>
<Overview>PortallGames. Image locale. Arrêter les autres versions avant utilisation. Le Launcher fournit les dimensions à chaque connexion. CPU Pinning en vue avancée. Limites dans Extra Parameters.</Overview>
<Category>GameServers:</Category>
<Icon>https://raw.githubusercontent.com/youkorr/PortallGames/1f9609cf25bb17dfca9e7b787123b0a83794552e/client/icon.png</Icon>
<ExtraParams>--init --read-only --cpus=2 --pids-limit 192 --group-add=$gid --cap-drop=ALL --security-opt=no-new-privileges --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --log-opt max-size=5m --log-opt max-file=2</ExtraParams>
<CPUset/>
<Memory>2g</Memory>
<Config Name="Jeux" Target="/roms" Default="$roms" Mode="ro" Description="Partage privé en lecture seule pour le conteneur" Type="Path" Display="always" Required="true" Mask="false">$roms</Config>
<Config Name="Sauvegardes et BIOS" Target="/data" Default="/mnt/user/appdata/portall-games/one-data" Mode="rw" Description="Écriture requise pour UID 99 et GID 100" Type="Path" Display="always" Required="true" Mask="false">/mnt/user/appdata/portall-games/one-data</Config>
<Config Name="ID écran" Target="PG_SCREEN" Default="" Mode="" Description="8 caractères affichés par la PAPP" Type="Variable" Display="always" Required="true" Mask="false">$screen</Config>
<Config Name="Rendu" Target="PG_RENDER" Default="intel|cpu" Mode="" Description="Intel EGL ou rendu logiciel" Type="Variable" Display="always" Required="true" Mask="false">intel</Config>
<Config Name="GPU Intel" Target="" Default="" Mode="" Description="Chemin hôte:chemin interne. Conserver renderD128 côté conteneur. Vérifier le groupe dans Extra Parameters si le GPU change." Type="Device" Display="always" Required="false" Mask="false">$node:$node:rw</Config>
<Config Name="Cadence cible" Target="PG_FPS" Default="60|45|30|0" Mode="" Description="0 pour cadence libre" Type="Variable" Display="always" Required="true" Mask="false">60</Config>
</Container>
XML
echo "Modèle créé : $xml. Quitter le jeu, arrêter les anciennes versions, Docker > Add Container > $name."
