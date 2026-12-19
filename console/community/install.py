"""Add public core data only. Private firmware stays out of the build context."""
import hashlib
from pathlib import Path
import zipfile
import cores
from resources import DOLPHIN

inputs=Path('inputs')
system=Path('system')
cores.modules(inputs,Path.cwd(),('vita3k','xemu','xenia_edge'))
if (inputs/'catalogue3').exists():
    # Keep the existing PS2 adapters (including PAL1), firmware and Dolphin data.
    raise SystemExit(0)
if (inputs/'assets.zip').exists():
    cores.install(inputs,Path.cwd())
else:
    # On a catalogue 1/2 upgrade install only the new PS2 alternative.
    cores.install_play(inputs,Path.cwd())
for stem,prefix,required in (
    ('Dolphin','dolphin-emu/Sys',DOLPHIN),
    ('LRPS2','pcsx2/resources',('GameIndex.yaml',))
):
    with zipfile.ZipFile(inputs/(stem+'.zip')) as z:
        if sum(i.file_size for i in z.infolist())>128*1024**2:
            raise ValueError(stem)
        for f in z.infolist():
            if f.is_dir():
                continue
            if stem=='Dolphin' and f.filename=='dolphin-emu/license.txt':
                z.extract(f,system)
                continue
            if not f.filename.startswith(prefix+'/') or '..' in Path(f.filename).parts:
                raise ValueError(f.filename)
            z.extract(f,system)
        for name in required:
            if not (system/prefix/name).exists():
                raise ValueError(name)
    print(stem,hashlib.sha256((inputs/(stem+'.zip')).read_bytes()).hexdigest())
