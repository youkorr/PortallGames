"""Inspect every configured adapter in its own child and report system coverage."""
import ctypes as C
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from library import APP, SYSTEMS
import psp
from retro import FINE, PACE, WIDE

class Info(C.Structure):
    _fields_=[('name',C.c_char_p),('version',C.c_char_p),('extensions',C.c_char_p),
              ('fullpath',C.c_bool),('block_extract',C.c_bool)]

def probe(key):
    mod=C.CDLL(str(APP/'pad'/(key+'_libretro.so')))
    for symbol in ('retro_init','retro_load_game','retro_run','retro_set_input_state',
                   'retro_set_input_poll','retro_set_video_refresh','retro_deinit'):
        getattr(mod,symbol)
    if mod.retro_api_version()!=1:
        raise RuntimeError('API')
    info=Info()
    mod.retro_get_system_info(C.byref(info))
    if not info.name or not info.extensions:
        raise RuntimeError('Missing core metadata')
    formats=set(info.extensions.decode().lower().split('|'))
    if key=='play' and not {'iso','chd','elf','cso','cue','isz'}.issubset(formats):
        raise RuntimeError('Play! formats changed')
    if key=='yabause' and not {'cue','chd','ccd'}.issubset(formats):
        raise RuntimeError('Yabause formats changed')
    systems={'play':['ps2 (Play!)'],'yabause':['saturn (Yabause, sans BIOS)']}.get(key,[])
    for system,(_,core,exts) in SYSTEMS.items():
        if core==key:
            systems.append(system)
            expected=set(exts.split())
            if key=='pcsx2':
                expected.discard('isz') # routed to Play! only
            if not formats & expected:
                raise RuntimeError(system+' has no usable format')
            if expected-formats:
                print('Format non déclaré',system,*sorted(expected-formats),flush=True)
    # A renamed option is ignored by the core: say so, the games still run.
    wanted={**FINE.get(key,{}),**WIDE.get(key,{}),**PACE.get(key,{}),**(psp.OPTIONS if key=='ppsspp' else {})}
    code=(APP/(key+'_libretro.so')).read_bytes() if wanted else b''
    for name,value in wanted.items():
        found=all(text.encode() in code for text in (name,value))
        print('Réglage OK' if found else 'RÉGLAGE ABSENT',key,name,value,flush=True)
    print('API OK',key,'•',info.name.decode(errors='replace'),'•',','.join(systems),flush=True)

def main():
    if len(sys.argv)>1:
        probe(sys.argv[1])
        return
    failed=[]
    # Yabause, the Saturn core without BIOS, is in the public edition only.
    extra={'play'}|({'yabause'} if (APP/'pad'/'yabause_libretro.so').exists() else set())
    cores=sorted({v[1] for v in SYSTEMS.values()}|extra)
    for key in cores:
        try:
            with tempfile.TemporaryDirectory() as work:
                subprocess.run([sys.executable,'-B',__file__,key],timeout=18,check=True,
                               env=dict(os.environ,HOME=work,XDG_RUNTIME_DIR=work))
        except subprocess.SubprocessError as e:
            print('ÉCHEC',key,e,flush=True)
            failed.append(key)
    print(f'API libretro {len(cores)-len(failed)}/{len(cores)} • {len(SYSTEMS)} systèmes • démarrage des jeux à tester')
    if failed or len(cores)!=22 or len(SYSTEMS)!=28:
        raise SystemExit(1)

if __name__=='__main__':
    main()
