"""Read-only inventory and a real Xvfb → RetroArch → capture check for each graphics path."""
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import time

from PIL import ImageStat
from library import APP, Game, SYSTEMS
from shelf import Shelf
from sound import SoundRetro
from retro import driver_for
from bios import SPECS, vita_status
from resources import FIRMWARE, firmware


def inventory(roms, reference):
    with tempfile.TemporaryDirectory() as work:
        data=Path(work)
        settings=reference/'salon.json'
        if settings.is_file():
            (data/'salon.json').symlink_to(settings)
        shelf=Shelf(roms,data)
        for system in ('psvita','xbox','saturn','xbox360'):
            name,core,_=SYSTEMS[system]
            count=sum(g.platform==system for g in shelf.all)
            print(f'PG inventaire • {name} • {core} • {driver_for(system)} • {count} jeu(x)',flush=True)
            if system in SPECS:
                firmware(system,data,roms,reference,inventory=True)
            elif system in FIRMWARE:
                vita_status(reference,roms)
                if not firmware(system,data,roms,reference,inventory=True):
                    print(f'PG {name} • fichiers obligatoires trouvés, contenu à valider',flush=True)
            else:
                print('PG Xbox 360 • aucun BIOS requis',flush=True)
        if shelf.unresolved:
            print('À associer dans Ajouter',len(shelf.unresolved),flush=True)


def frame(profile):
    # Exercise the actual per-platform presentation path with an original NES
    # program. This does not claim that a Vita or Xbox game has been played.
    Path('/tmp/.X11-unix').mkdir(mode=0o700,parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as work:
        data=Path(work)
        os.environ.update(HOME=work,XDG_RUNTIME_DIR=work,MESA_SHADER_CACHE_DISABLE='true')
        retro=SoundRetro(data,(1024,600))
        try:
            retro.start(Game('@video',APP/'Comete.nes',profile,'Comète','nestopia'))
            deadline=time.monotonic()+12
            seen=0
            while time.monotonic()<deadline and retro.process.poll() is None:
                time.sleep(.2)
                im=retro.frame().convert('L')
                if im.size==(1024,600) and ImageStat.Stat(im).stddev[0]>8:
                    seen+=1
                    if seen>=3:
                        return
                else:
                    seen=0
            raise RuntimeError('Comète • capture non confirmée')
        finally:
            retro.close()


def video(profile):
    driver=driver_for(profile)
    try:
        proc=subprocess.run([sys.executable,'-Bu',__file__,'--frame',profile],
            timeout=24,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,errors='replace')
    except subprocess.TimeoutExpired:
        print('PG vidéo • délai dépassé',driver,flush=True)
        return False
    marker='[Vulkan]: Using GPU:' if driver=='vulkan' else '[GLCore]: Vendor:'
    devices=[line for line in proc.stdout.splitlines() if marker in line]
    hw=os.getenv('PG_RENDER')=='intel'
    if proc.returncode or not devices or (hw and 'intel' not in devices[-1].lower()):
        print(f'PG vidéo ÉCHEC • {driver} • Comète',flush=True)
        for line in proc.stdout.splitlines():
            if marker in line or any(term in line.lower() for term in ('error','failed','dri3','traceback','fatal')):
                print(line[:300])
        return False
    print('PG vidéo OK •',driver,'• Comète 1024x600 •',devices[-1],flush=True)
    return True


if __name__=='__main__':
    if sys.argv[1:]==['--inventory']:
        inventory(Path('/roms'),Path('/reference'))
    elif sys.argv[1:]==['--video']:
        checks=[video(platform) for platform in ('xbox','xbox360')]
        raise SystemExit(0 if all(checks) else 1)
    elif len(sys.argv)==3 and sys.argv[1]=='--frame':
        frame(sys.argv[2])
    else:
        raise SystemExit('diagnostic.py --video | --inventory')
