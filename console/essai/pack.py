"""Pack only the PAPP and its matching icon with instructions and notices."""
from pathlib import Path
import sys
import zipfile

src = Path(__file__).resolve().parent
repo = src.parents[1]
folder = Path(sys.argv[1])
with zipfile.ZipFile(repo/'downloads/PortallGames-091-SD.zip','w') as archive:
    for name,path in [('apps/PortallGames/PortallGames.papp',folder/'PortallGames.papp'),
                      ('apps/PortallGames/icon.png',folder/'icon.png'),
                      ('README.md',src/'README.md'),('LICENSE',repo/'LICENSE'),
                      ('FONT-LICENSE',repo/'FONT-LICENSE')]:
        info = zipfile.ZipInfo(name)
        info.external_attr = 0o100644 << 16
        archive.writestr(info,path.read_bytes(),compress_type=zipfile.ZIP_DEFLATED)
