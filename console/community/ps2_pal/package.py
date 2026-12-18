"""Produce a tiny offline Docker context. No emulator binaries, games or user configuration."""
from pathlib import Path
import gzip
import subprocess
import tarfile
import tempfile

here = Path(__file__).resolve().parent
output = here.parents[2] / "downloads" / "Portall-PS2-PAL1.tar.gz"
with tempfile.TemporaryDirectory() as work:
    # Only the name of the existing input adapter goes into DT_NEEDED.
    # The actual adapter is provided by the user's Catalogue 3 layer.
    subprocess.run(['cc','-shared','-fPIC','-o','pg-play-input.so','-x','c','-'],
                   input=b'', check=True,cwd=work)
    subprocess.run(['cc','-std=c11','-O2','-fPIC','-shared','-Werror','-Wall','-Wextra',
                    '-fstack-protector-strong','-D_FORTIFY_SOURCE=2','-o','play_libretro.so',
                    str(here/'play_mode.c'),'-Wl,-z,now,-z,relro,-z,noexecstack,-rpath,$ORIGIN',
                    '-L.','-Wl,--no-as-needed','-l:pg-play-input.so','-ldl'],
                   check=True,cwd=work)
    with output.open('wb') as dst, gzip.GzipFile(fileobj=dst,filename='',mode='wb',mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode='w',format=tarfile.USTAR_FORMAT) as tar:
            for src in [here/'Dockerfile',here/'play_mode.c',here/'test_play_pal.py',
                        here.parent/'ps2card.py',Path(work)/'play_libretro.so']:
                with src.open('rb') as f:
                    info = tarfile.TarInfo(src.name)
                    info.mode = 0o644
                    info.size = src.stat().st_size
                    tar.addfile(info,f)
