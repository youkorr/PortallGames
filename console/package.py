"""Reproducible distribution archives, with no external ROMs, emulator binaries or host state."""
from pathlib import Path
import gzip
import io
import sys
import tarfile
import zipfile

src = Path(__file__).resolve().parent
repo = src.parent
out = repo / "downloads"
files = {name:src/name for name in (
    "app.py between.py edges.py frames.py psp.py retro.py ui.py library.py adapters.sh pad.c Dockerfile build.sh deps.sh "
    "start.sh cores.py smoke.py test_console.py README.md").split()}
files.update({"connect.py":repo/"auto/connect.py", "Comete.nes":repo/"nes/Comete.nes",
              "icon.png":repo/"client/icon.png", "LICENSE":repo/"LICENSE"})
with (out/"PortallGames-1-preview1-Unraid.tgz").open("wb") as stream:
    with gzip.GzipFile(filename="",fileobj=stream,mode="wb",mtime=0) as zipped:
        with tarfile.open(fileobj=zipped,mode="w") as archive:
            for name,path in sorted(files.items()):
                entry=tarfile.TarInfo("one/"+name)
                data=path.read_bytes()
                entry.size=len(data)
                entry.mode=0o755 if name.endswith(".sh") else 0o644
                archive.addfile(entry,io.BytesIO(data))
with zipfile.ZipFile(out/"PortallGames-1-preview1-SD.zip","w") as archive:
    for name,path in [("apps/PortallGames/PortallGames.papp",Path(sys.argv[1])),
                      ("apps/PortallGames/icon.png",files["icon.png"]),
                      ("README.md",src/"README.md"),("LICENSE",repo/"LICENSE"),
                      ("FONT-LICENSE",repo/"FONT-LICENSE")]:
        entry=zipfile.ZipInfo(name)
        entry.external_attr=0o100644 << 16
        archive.writestr(entry,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
