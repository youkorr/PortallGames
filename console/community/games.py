"""Real RetroArch launch probes. A fresh data directory for each tested title."""
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
from library import APP,Game,SYSTEMS
from shelf import Shelf
from resources import select_core
from cards import CARDS
from ps2card import ps2
from sound import SoundRetro
from dol import card

ROMS=Path('/roms')
DATA=Path('/reference')
def link_existing(data):
    src=DATA/'system'
    if not src.is_dir():
        return
    dst=data/'system'
    dst.mkdir(exist_ok=True)
    for path in src.iterdir():
        if path.is_symlink() or path.name in ('pcsx2','dolphin-emu','PPSSPP','vita3k','xemu','Xenia-Edge'):
            continue
        (dst/path.name).symlink_to(path)
    bios=src/'pcsx2/bios'
    if bios.is_dir():
        dest=dst/'pcsx2/bios'
        dest.mkdir(parents=True,exist_ok=True)
        for file in bios.iterdir():
            if file.is_file() and not file.is_symlink():
                (dest/file.name).symlink_to(file)

def test(data,game,fixture):
    if not fixture:
        link_existing(data)
    game,reason=select_core(game,data,ROMS,'play' if fixture else None,
                            reference=None if fixture else DATA)
    if reason:
        print('BLOQUÉ',game.platform,reason,'roms/bios/ps2' if reason=='ps2bios' else '',flush=True)
        return 2
    retro=SoundRetro(data,(640,480) if fixture else (1024,600))
    retro.sharp=retro.wide=os.getenv('PG_TEST_FINE')=='1'
    try:
        retro.start(game)
        began=time.monotonic()
        frames=0
        while time.monotonic()-began<(16 if fixture else 24):
            time.sleep(.28)
            if retro.process.poll() is not None:
                print('ARRÊT',game.platform,retro.process.returncode,flush=True)
                return 1
            im=retro.frame()
            if fixture:
                r,g,b=im.getpixel((320,110 if game.platform=='nds' else 240))
                if ((game.platform=='gb' and 135<g<190 and abs(g-r)<10 and abs(g-b)<10) or
                    (game.platform!='gb' and g>165 and r<75 and b<95)):
                    print('MIRE OK',game.platform,(r,g,b),flush=True)
                    return 0
            else:
                small=im.resize((40,24))
                if any(hi-lo>28 for lo,hi in small.getextrema()):
                    frames+=1
                if frames>=4 and time.monotonic()-began>=10:
                    print('IMAGE DÉTECTÉE',game.platform,'• jouabilité à vérifier',flush=True)
                    return 0
        print('IMAGE NON CONFIRMÉE',game.platform,flush=True)
        return 1
    finally:
        retro.close()

def child(args):
    with tempfile.TemporaryDirectory() as work:
        data=Path(work)
        os.environ.update(HOME=str(data),XDG_RUNTIME_DIR=str(data))
        system=args[0]
        if len(args)==1:
            if system=='ps2':
                ext,build='elf',ps2
            elif system in CARDS:
                ext,build=CARDS[system]
            else:
                ext,build='dol',lambda:card(system=='wii')
            p=data/('test.'+ext)
            p.write_bytes(build())
            return test(data,Game('@test',p,system,'Portall'),True)
        path=ROMS/args[1]
        if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROMS):
            raise ValueError('ROM')
        return test(data,Game(args[1],path,system,'Test'),False)

def launch(args):
    with tempfile.TemporaryFile() as logs:
        proc=subprocess.Popen([sys.executable,'-Bu',__file__,'--child',*args],
             start_new_session=True,stdout=logs,stderr=subprocess.STDOUT)
        try:
            status=proc.wait(timeout=42)
        except subprocess.TimeoutExpired:
            print('DÉLAI DÉPASSÉ',args[0])
            os.killpg(proc.pid,signal.SIGKILL)
            proc.wait()
            status=1
        logs.seek(0)
        lines=logs.read(2*1024**2).decode(errors='replace').splitlines()
        for line in lines:
            if line.startswith(('IMAGE ','ARRÊT','BLOQUÉ','MIRE OK','PS2 •','Image •','PG système','PG vidéo')) or any(
                k in line for k in ('Starting core =','[Vulkan]: Using GPU:', '[GLCore]: Vendor:')):
                print(line,flush=True)
        if status and status!=2:
            errors=[line for line in lines[:-22] if any(k in line.lower() for k in ('bios','failed to load','[error]','[libretro error]','firmware','fatal'))]
            for line in errors[-8:]+lines[-22:]:
                print(line[:300])
        return status

def main(args):
    Path('/tmp/.X11-unix').mkdir(mode=0o700,parents=True,exist_ok=True)
    if args and args[0]=='--child':
        return child(args[1:])
    if args==['--fixtures']:
        failed=any([launch([s]) for s in ('wii','gamecube','ps2',*CARDS)])
        # Again with the Sharp profile and the full-screen format.
        os.environ['PG_TEST_FINE']='1'
        return int(any([launch([s]) for s in ('ps2','psx')]) or failed)
    with tempfile.TemporaryDirectory() as work:
        data=Path(work)
        if (DATA/'salon.json').is_file():
            (data/'salon.json').symlink_to(DATA/'salon.json')
        books=Shelf(ROMS,data)
        if books.unresolved:
            print('À associer dans Ajouter',len(books.unresolved))
        count=images=0
        for system in args or SYSTEMS:
            if system not in SYSTEMS:
                raise SystemExit('Console inconnue '+system)
            games=[g for g in books.all if g.platform==system and g.uid!='@demo']
            if not games:
                print('NON TESTÉ',system,'• aucun jeu reconnu')
                continue
            if system=='psvita':
                # The disposable 256 MiB /tmp cannot hold a Vita installation.
                print('NON TESTÉ psvita • installer et lancer depuis la PAPP avec /data persistant')
                continue
            count+=1
            print('TEST',system,repr(games[0].uid),flush=True)
            if not launch([system,games[0].uid]):
                images+=1
        print('Systèmes avec image',images,'/',count,'• 1 jeu par système disponible')
        return int(images!=count or not count)

if __name__=='__main__':
    sys.exit(main(sys.argv[1:]))
