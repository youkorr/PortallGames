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

FIRMWARE = {
    # Name expected by the core, accepted alternatives, diagnostic, installed folder.
    'xbox': ('xemu', (
        ('mcpx_1.0.bin', (), 'mcpx', None),
        ('Complex_4627v1.03.bin', ('Complex_4627.bin',), 'xboxbios', None),
    )),
    'psvita': ('vita3k', (
        ('firmware.pup', ('PSP2UPDAT.PUP', 'PSVUPDAT.PUP'), 'vitafw', 'vs0/sys/external'),
        ('preinst.pup', (), 'vitapre', 'pd0'),
        ('font.pup', (), None, 'sa0/data/font/pvf'),
    )),
}


def firmware(platform,data,roms,reference=None,inventory=False):
    """Keep writable state in /data. Only link individual read-only firmware files."""
    core, specs = FIRMWARE[platform]
    target = data/'system'/core
    if target.is_symlink() or (data/'system').is_symlink():
        raise OSError('Unsafe system directory')
    target.mkdir(parents=True, exist_ok=True)
    candidates = []
    if reference is not None and not (reference/'system').is_symlink():
        candidates.append(reference/'system'/core)
    if not (roms/'bios').is_symlink():
        candidates.extend(roms/'bios'/name for name in (platform,core))
    sources = {}
    for folder in (target,*candidates):
        if folder.is_symlink() or not folder.is_dir():
            continue
        for src in folder.iterdir():
            if not src.is_symlink() and src.is_file() and src.stat().st_size:
                sources.setdefault(src.name.lower(),src)
    issues = []
    for name,aliases,reason,installed_dir in specs:
        dest=target/name
        if installed_dir:
            paths=[target/installed_dir]
            if inventory and reference is not None:
                paths.append(reference/'system'/core/installed_dir)
            if any(p.is_dir() and not p.is_symlink() and any(p.iterdir()) for p in paths):
                continue
        if not dest.exists() and not dest.is_symlink():
            for candidate_name in (name,*aliases):
                src=sources.get(candidate_name.lower())
                if src:
                    dest.symlink_to(src.absolute())
                    break
        if not dest.is_file() or not os.access(dest,os.R_OK) or not dest.stat().st_size:
            print('PG système',platform,'•',name,'absent ou illisible' if reason else 'recommandé, absent',
                  '• roms/bios/'+platform,flush=True)
            if reason:
                issues.append(reason)
        elif platform=='xbox':
            n=dest.stat().st_size
            if n not in ((512,) if reason=='mcpx' else (262144,524288,1048576)):
                print('PG système xbox • taille inattendue',name,n,flush=True)
                issues.append(reason)
    return issues[0] if issues else None


def ensure(platform,data,roms,bundle=APP/'system',reference=None):
    system=data/'system'
    if platform in FIRMWARE:
        return firmware(platform,data,roms,reference)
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

def select_core(game,data,roms,mode=None,reference=None):
    from dataclasses import replace
    issue=ensure(game.platform,data,roms,reference=reference)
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
