"""Install additional x86-64 libretro modules from the official HTTPS buildbot."""
import hashlib
from pathlib import Path
import re
import zipfile


def modules(source, dest, keys):
    index = {}
    for line in (source / "index").read_text().splitlines():
        match = re.fullmatch(r"\S+ ([0-9a-f]{8}) (\w+)_libretro\.so\.zip", line)
        if match:
            index[match[2]] = int(match[1], 16)

    for core in keys:
        name = core + "_libretro.so"
        with zipfile.ZipFile(source / (core + ".zip")) as archive:
            item = archive.getinfo(name)
            if item.CRC != index[core] or item.file_size > 600 * 1024**2:
                raise ValueError("Index Libretro différent pour " + core + ", relancer l'installation")
            data = archive.read(item)
            if data[:6] != b"\x7fELF\x02\x01" or data[16:20] != b"\x03\0>\0":
                raise ValueError("Module x86-64 attendu")
            (dest / name).write_bytes(data)
            print("SHA256", name, hashlib.sha256(data).hexdigest())


def install_play(source,dest):
    modules(source,dest,('play',))

def install(source,dest):
    install_assets(source,dest)
    modules(source,dest,'play ppsspp genesis_plus_gx pcsx_rearmed mupen64plus_next azahar dolphin flycast mednafen_saturn fbneo mame pcsx2 cemu rpcs3'.split())


def install_assets(source,dest):
    # Hash names and contents, not ZIP timestamps, which change every day.
    with zipfile.ZipFile(source / "assets.zip") as archive:
        digest = hashlib.sha256()
        if sum(i.file_size for i in archive.infolist()) > 64 * 1024**2:
            raise ValueError("Ressources PPSSPP trop grandes")
        for name in sorted(archive.namelist()):
            if not name.startswith("PPSSPP/") or ".." in Path(name).parts:
                raise ValueError("Chemin PPSSPP")
            if not name.endswith("/"):
                digest.update(name.encode() + b"\0" + hashlib.sha256(archive.read(name)).digest())
        for key in ("PPSSPP/ppge_atlas.zim","PPSSPP/lang/fr_FR.ini","PPSSPP/compat.ini"):
            archive.getinfo(key)
        print("SHA256 ressources PPSSPP", digest.hexdigest())
        archive.extractall(dest / "system")
