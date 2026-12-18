"""Supply the core's required files without overwriting user-provided data."""
import os
from pathlib import Path
from library import APP

DOLPHIN=('codehandler.bin','GC/dsp_coef.bin','GC/dsp_rom.bin','Wii','GameSettings')

def installed(p):
    return p.is_dir() or (p.is_file() and p.stat().st_size>0)

def fill(src,dst):
    # A user-supplied partial Sys takes precedence. Link only missing paths.
    if not dst.exists() and not dst.is_symlink():
        dst.symlink_to(src, target_is_directory=src.is_dir())
    elif src.is_dir() and dst.is_dir() and not dst.is_symlink() and dst!=src:
        for item in src.iterdir():
            fill(item,dst/item.name)

def candidate(path):
    # Do not decide the BIOS revision by its filename. The core validates its contents.
    return (path.is_file() and os.access(path,os.R_OK)
            and 4*1024**2 <= path.stat().st_size <= 8*1024**2)

def ensure(platform,data,roms,bundle=APP/'system'):
    system=data/'system'
    if platform in ('gamecube','wii'):
        root=system/'dolphin-emu'
        root.mkdir(parents=True,exist_ok=True)
        fill(bundle/'dolphin-emu/Sys',root/'Sys')
        if any(not installed(root/'Sys'/key) for key in DOLPHIN):
            return 'dolphin'
    if platform=='ps2':
        root=system/'pcsx2'
        bios=root/'bios'
        bios.mkdir(parents=True,exist_ok=True)
        fill(bundle/'pcsx2/resources',root/'resources')
        # Optional drag-and-drop path on the existing private, read-only ROM share.
        # Leave space for PCSX2 to create its own NVM files in the writable directory.
        source=roms/'bios/ps2'
        if source.is_dir() and not source.is_symlink() and not source.parent.is_symlink():
            for p in source.iterdir():
                if p.name.startswith('.') or p.is_symlink() or not p.is_file():
                    continue
                ext=p.suffix.lower()
                if candidate(p) or (ext in ('.rom1','.rom2','.erom') and p.stat().st_size<=4*1024**2):
                    fill(p.absolute(),bios/p.name)
        if not any(candidate(p) for p in bios.iterdir() if not p.name.startswith('.')):
            return 'ps2bios'
    return None


PLAY={'iso','cso','chd','cue','elf','isz'}

def select_core(game,data,roms,mode=None):
    from dataclasses import replace
    issue=ensure(game.platform,data,roms)
    if game.platform!='ps2':
        return game,issue
    mode=mode or os.environ.get('PG_PS2','auto')
    ext=game.path.suffix[1:].lower()
    if mode=='play' or (mode=='auto' and (issue=='ps2bios' or ext=='isz') and ext in PLAY):
        if ext not in PLAY:
            return game,'ps2format'
        print('PS2 • Play! •',ext,'•',issue or mode,flush=True)
        return replace(game,engine='play'),None
    if mode not in ('pcsx2','auto') or ext=='isz':
        return game,'ps2format'
    print('PS2 • PCSX2 •',ext,'•',issue or mode,flush=True)
    return game,issue
