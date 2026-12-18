"""Reproduce the two client archives and the server installer without user content."""
import base64
import gzip
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import zipfile

src=Path(__file__).resolve().parent
repo=src.parents[1]
salon=src.parent/'salon'
out=repo/'downloads'
papp=src/'portallgames'

def script():
    files={}
    for folder,names in [
        (src,'Dockerfile pad.c install.py probe.py dol.py games.py'),
        (src.parent,'app.py ui.py adapters.sh'),
        (salon,'salon.py deck.py shelf.py covers.py sound.py transport.py test_stream.py test_salon.py test_resources.py test_team.py strings.txt language.py players.py resources.py'),
        (repo/'auto','connect.py'),(repo/'client','icon.png')]:
        for name in names.split():
            files[name]=(folder/name).read_bytes()
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sys.executable,'-B',str(salon/'prepare.py'),work],check=True)
        for f in ('library.py','retro.py'):
            files[f]=(Path(work)/f).read_bytes()
    with tarfile.open(out/'PortallGames-1-preview1-Unraid.tgz') as old:
        files['Comete.nes']=old.extractfile('one/Comete.nes').read()
    cores=(src.parent/'cores.py').read_text()
    cores=cores.replace('for core in ("ppsspp", "genesis_plus_gx", "pcsx_rearmed"):',
        'for core in sorted(p.stem for p in source.glob("*.zip") if p.stem not in ("Dolphin","LRPS2","assets")):')
    cores=cores.replace('item.file_size > 64','item.file_size > 600')
    assert 'item.file_size > 600' in cores and 'for core in sorted' in cores
    files['cores.py']=cores.encode()
    blob=io.BytesIO()
    with gzip.GzipFile(fileobj=blob,mode='wb',mtime=0,compresslevel=9) as zipped:
        with tarfile.open(fileobj=zipped,mode='w',format=tarfile.USTAR_FORMAT) as tar:
            for name,data in sorted(files.items()):
                info=tarfile.TarInfo(name)
                info.size=len(data)
                info.mode=0o644
                tar.addfile(info,io.BytesIO(data))
    payload=base64.encodebytes(blob.getvalue()).decode().strip()
    template=(src/'unraid.sh').read_text()
    assert template.count('@ARCHIVE@')==1
    (out/'Portall-Community.sh').write_text(template.replace('@ARCHIVE@',payload))

def archive(role,files):
    with zipfile.ZipFile(out/f'PortallGames-0100-{role}.zip','w') as z:
        for name,data in sorted(files.items()):
            info=zipfile.ZipInfo(name)
            info.external_attr=0o100644<<16
            z.writestr(info,data,compress_type=zipfile.ZIP_DEFLATED)

script()
if '--server' not in sys.argv:
    files={'apps/PortallGames/PortallGames.papp':(papp/'portallgames.papp').read_bytes(),
           'apps/PortallGames/icon.png':(papp/'icon.png').read_bytes(),
           'README.md':(papp/'README.md').read_bytes()}
    with zipfile.ZipFile(out/'PortallGames-091-SD.zip') as old:
        for f in ('LICENSE','FONT-LICENSE'):
            files[f]=old.read(f)
    archive('SD',files)
    archive('Store',{'community/portallgames/'+name:(papp/name).read_bytes()
           for name in ('app.json','icon.png','portallgames.papp','screenshot.png','README.md')})
