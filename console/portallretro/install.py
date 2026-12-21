"""PortallRetro: add only open-source cores and their public data. No private file enters the build."""
import hashlib
import tarfile
from pathlib import Path
import zipfile
import cores
import edition
from resources import DOLPHIN

inputs = Path('inputs')
system = Path('system')
cores.install_assets(inputs, Path.cwd())
cores.modules(inputs, Path.cwd(), edition.BUILDBOT)
for stem, prefix, required in (
    ('Dolphin', 'dolphin-emu/Sys', DOLPHIN),
    ('LRPS2', 'pcsx2/resources', ('GameIndex.yaml',))
):
    with zipfile.ZipFile(inputs/(stem+'.zip')) as z:
        if sum(i.file_size for i in z.infolist()) > 128*1024**2:
            raise ValueError(stem)
        for f in z.infolist():
            if f.is_dir():
                continue
            if stem == 'Dolphin' and f.filename == 'dolphin-emu/license.txt':
                z.extract(f, system)
                continue
            if not f.filename.startswith(prefix+'/') or '..' in Path(f.filename).parts:
                raise ValueError(f.filename)
            z.extract(f, system)
        for name in required:
            if not (system/prefix/name).exists():
                raise ValueError(name)
    print(stem, hashlib.sha256((inputs/(stem+'.zip')).read_bytes()).hexdigest())
# EmuTOS, the free TOS replacement for the Atari ST. Pinned release, checked before use.
url, digest, member = edition.EMUTOS
data = (inputs/'emutos.zip').read_bytes()
if hashlib.sha256(data).hexdigest() != digest:
    raise SystemExit('EmuTOS : empreinte inattendue')
with zipfile.ZipFile(inputs/'emutos.zip') as z:
    folder = member.rsplit('/', 1)[0]
    (system/'emutos').mkdir(parents=True, exist_ok=True)
    (system/'emutos/etos192us.img').write_bytes(z.read(member))
    (system/'emutos/license.txt').write_bytes(z.read(folder+'/doc/license.txt'))
    (system/'emutos/readme.txt').write_bytes(z.read(folder+'/readme.txt'))
if (system/'emutos/etos192us.img').stat().st_size != 196608:
    raise SystemExit('EmuTOS : taille inattendue')
print('EmuTOS', digest)
# IBM Plex Sans for the menu. Only the four WOFF weights and the licence are kept.
url, digest, folder, weights = edition.PLEX_FONT
if hashlib.sha256((inputs/'plex-sans.tgz').read_bytes()).hexdigest() != digest:
    raise SystemExit('IBM Plex : empreinte inattendue')
(system/'plex').mkdir(parents=True, exist_ok=True)
with tarfile.open(inputs/'plex-sans.tgz') as tar:
    for name, member in [('IBMPlexSans-'+w+'.woff', folder+'IBMPlexSans-'+w+'.woff') for w in weights] + [
            ('LICENSE.txt', 'package/LICENSE.txt')]:
        data = tar.extractfile(member).read()
        if not 0 < len(data) < 2*1024**2:
            raise SystemExit('IBM Plex : taille inattendue')
        (system/'plex'/name).write_bytes(data)
print('IBM Plex', digest)
for name in edition.FORBIDDEN_CORES:
    if (Path.cwd()/(name+'_libretro.so')).exists():
        raise SystemExit('Cœur exclu de l’édition publique : '+name)
