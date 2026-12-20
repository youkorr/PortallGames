"""PortallRetro: add only open-source cores and their public data. No private file enters the build."""
import hashlib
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
for name in edition.FORBIDDEN_CORES:
    if (Path.cwd()/(name+'_libretro.so')).exists():
        raise SystemExit('Cœur exclu de l’édition publique : '+name)
