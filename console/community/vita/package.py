"""Reproduce the offline update using only the PortallGames adapter and source files."""
import gzip
import hashlib
import platform
from pathlib import Path
import subprocess
import tarfile
import tempfile

here = Path(__file__).resolve().parent
community = here.parent
console = community.parent
salon = console/'salon'
output = console.parent/'downloads/Portall-Vita-BIOS1.tar.gz'
if platform.machine() != 'x86_64':
    raise SystemExit('Build on Debian 13 x86-64.')

with tempfile.TemporaryDirectory() as work:
    # Only the name of the dependency is needed at link time. Never distribute
    # the emulator, test firmware or any files from a user's game library.
    stub = 'vita3k_libretro.so'
    subprocess.run(['cc','-shared','-fPIC','-o',stub,'-x','c','-'],
                   input=b'', check=True,cwd=work)
    adapter = Path(work)/'pad'/stub
    adapter.parent.mkdir()
    subprocess.run(['cc','-std=c11','-O2','-Wall','-Wextra','-Werror','-shared','-fPIC',
                    '-DPG_VITA_OPTIONS_V1','-fstack-protector-strong','-D_FORTIFY_SOURCE=2',
                    '-o',str(adapter),str(community/'pad.c'),'-L.',
                    '-Wl,-z,now,-z,relro,-z,noexecstack,-rpath,$ORIGIN/..,--no-as-needed',
                    '-l:'+stub,'-ldl'], cwd=work,check=True)
    with output.open('wb') as dst, gzip.GzipFile(fileobj=dst,filename='',mode='wb',mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode='w',format=tarfile.USTAR_FORMAT) as tar:
            for src in [here/'Dockerfile',community/'pad.c',adapter,community/'diagnostic.py',
                        community/'test_platforms.py',console/'app.py',salon/'bios.py',
                        salon/'resources.py',salon/'strings.txt']:
                info=tarfile.TarInfo(src.name)
                info.mode=0o644
                info.size=src.stat().st_size
                with src.open('rb') as f:
                    tar.addfile(info,f)
print(hashlib.sha256(output.read_bytes()).hexdigest(),output.name)
