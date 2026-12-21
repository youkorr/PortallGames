"""PortallRetro: optional files of the Atari and Amiga systems. Nothing here is ever shipped.

A player's own BIOS files go in roms/bios/<folder> (for example roms/bios/lynx/lynxboot.img).
They are linked read-only into the emulator's system folder, without replacing an existing file.
The Atari ST falls back to EmuTOS, a free TOS replacement (GPL-2.0) downloaded from its
official site when the image is built. PUAE starts the Amiga with its built-in AROS
when no Kickstart is present.
"""
from pathlib import Path

FOLDERS = ('atari7800', 'lynx', 'atarist', 'amiga')
MAX_SIZE = 2*1024*1024
EMUTOS = 'emutos/etos192us.img'


def own_files(platform, roms):
    source = roms/'bios'/platform
    if source.is_symlink() or source.parent.is_symlink() or not source.is_dir():
        return []
    files = []
    for path in sorted(source.iterdir()):
        if path.name.startswith('.') or path.is_symlink() or not path.is_file():
            continue
        if 0 < path.stat().st_size <= MAX_SIZE:
            files.append(path)
    return files


def prepare(platform, data, roms, bundle):
    """Link the player's own files, then the free fallback. Never blocks a launch."""
    system = data/'system'
    if system.is_symlink():
        return None
    system.mkdir(parents=True, exist_ok=True)
    fallback = (bundle/EMUTOS).absolute()
    for path in own_files(platform, roms):
        target = system/path.name
        if target.is_symlink() and Path(target.readlink()) == fallback:
            target.unlink()  # the player's own TOS replaces EmuTOS
        if not target.exists() and not target.is_symlink():
            target.symlink_to(path.absolute())
    if platform == 'atarist':
        tos = system/'tos.img'
        if not tos.exists() and not tos.is_symlink() and fallback.is_file():
            tos.symlink_to(fallback)
    return None
