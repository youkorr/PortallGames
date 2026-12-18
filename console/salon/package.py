"""Reproduce the standalone upgrade from this checkout."""
import base64
import gzip
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

src=Path(__file__).resolve().parent
output=src.parents[1]/'downloads'/'Portall-Suite.sh'
files='Dockerfile salon.py deck.py shelf.py covers.py sound.py transport.py test_stream.py test_salon.py'.split()
blob=io.BytesIO()
with tempfile.TemporaryDirectory() as work:
    subprocess.run([sys.executable,'-B',str(src/'prepare.py'),work],check=True)
    with gzip.GzipFile(fileobj=blob,mode='wb',mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode='w',format=tarfile.USTAR_FORMAT) as tar:
            for path in [src/f for f in files]+[Path(work)/f for f in ('library.py','retro.py')]:
                data=path.read_bytes()
                info=tarfile.TarInfo(path.name)
                info.size=len(data)
                info.mode=0o644
                tar.addfile(info,io.BytesIO(data))
payload=base64.encodebytes(blob.getvalue()).decode().strip()
template=(src/'unraid.sh').read_text()
assert template.count('@ARCHIVE@')==1
output.write_text(template.replace('@ARCHIVE@',payload))
