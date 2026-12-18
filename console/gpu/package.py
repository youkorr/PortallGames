"""Small update for the existing Preview 1 image. No emulator downloads in the archive."""
import gzip
import io
import tarfile
from pathlib import Path
src = Path(__file__).resolve().parent
archive = src.parents[1] / "downloads/PortallGames-1-preview2-Unraid.tgz"
files = [src / name for name in ("Dockerfile","build.sh","check.sh","start.sh","README.md")]
files.extend(src.parent / name for name in ("app.py","retro.py","smoke.py","test_gpu.py"))
with archive.open("wb") as f, gzip.GzipFile(filename="", fileobj=f, mode="wb",mtime=0) as g:
    with tarfile.open(fileobj=g,mode="w") as tar:
        for path in files:
            entry=tarfile.TarInfo("gpu/"+path.name)
            data=path.read_bytes()
            entry.size=len(data)
            entry.mode=0o755 if path.suffix==".sh" else 0o644
            tar.addfile(entry,io.BytesIO(data))
