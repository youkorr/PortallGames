"""Build downloads/PortallRetro.sh, the public edition installer, from the shared sources.

python3 -B console/portallretro/package.py            write the installer
python3 -B console/portallretro/package.py --stage D  write the build context to D, for local tests
"""
import base64
import gzip
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

here = Path(__file__).resolve().parent
repo = here.parents[1]
community = repo/'console/community'
salon = repo/'console/salon'
sys.path.insert(0, str(here))
import edition  # noqa: E402


def context():
    files = {}
    for folder, names in [
        (community, 'pad.c probe.py dol.py games.py cards.py ps2card.py diagnostic.py cores.py'),
        (repo/'console', 'app.py ui.py adapters.sh'),
        (salon, 'salon.py deck.py shelf.py covers.py sound.py transport.py test_stream.py test_salon.py '
                'test_resources.py test_team.py strings.txt language.py players.py resources.py bios.py'),
        (repo/'auto', 'connect.py'), (repo/'client', 'icon.png'),
        (here, 'Dockerfile install.py edition.py test_edition.py MENTIONS-LEGALES.md LICENCES.md')]:
        for name in names.split():
            files[name] = (folder/name).read_bytes()
    with tempfile.TemporaryDirectory() as work:
        subprocess.run([sys.executable, '-B', str(salon/'prepare.py'), work], check=True)
        library = (Path(work)/'library.py').read_text()
        files['retro.py'] = (Path(work)/'retro.py').read_bytes()
    files['library.py'] = edition.library(library).encode()
    with tarfile.open(repo/'downloads/PortallGames-1-preview1-Unraid.tgz') as old:
        files['Comete.nes'] = old.extractfile('one/Comete.nes').read()
    systems = len(edition.library(library).split('SYSTEMS = {')[1].split('\n}')[0].strip().splitlines())
    cores = len(set(edition.BUILDBOT) | {'nestopia', 'gambatte', 'mgba', 'bsnes_mercury_performance', 'desmume'})
    probe = files['probe.py'].decode()
    probe = edition.replace_once(probe, "len(cores)!=22 or len(SYSTEMS)!=28", f"len(cores)!={cores} or len(SYSTEMS)!={systems}")
    files['probe.py'] = probe.encode()
    diag = files['diagnostic.py'].decode()
    diag = edition.replace_once(diag, "for system in ('psvita','xbox','saturn','xbox360'):", "for system in ('saturn',):")
    files['diagnostic.py'] = diag.encode()
    bios = files['bios.py'].decode()
    bios = edition.replace_once(bios, "    for platform in SPECS:\n        try:", "    for platform in ('saturn',):\n        try:")
    bios = edition.replace_once(bios, "    vita_status(data, roms)\n    try:\n        shelf", "    try:\n        shelf")
    bios = edition.replace_once(bios, "    for platform in ('xbox','saturn','psvita'):", "    for platform in ('saturn',):")
    bios = edition.replace_once(bios, "print('PortallGames •',", "print('PortallRetro •',")
    files['bios.py'] = bios.encode()
    files['strings.txt'] = edition.strings(files['strings.txt'].decode()).encode()
    deck = edition.replace_once(files['deck.py'].decode(), "label(d,(77,40),'PortallGames',23,WHITE,True)",
                                "label(d,(77,40),'PortallRetro',23,WHITE,True)")
    files['deck.py'] = deck.encode()
    ui = edition.replace_once(files['ui.py'].decode(), 'label(d, (84,42), "PortallGames", 27, bold=True)',
                              'label(d, (84,42), "PortallRetro", 27, bold=True)')
    files['ui.py'] = ui.encode()
    files['icon.png'] = (here/'icon.png').read_bytes()
    hall = edition.replace_once(files['salon.py'].decode(), "print('PortallGames • catalogue 4 •'",
                                 "print('PortallRetro • catalogue 4 •'")
    files['salon.py'] = hall.encode()
    covers = edition.replace_once(files['covers.py'].decode(), "'User-Agent':'PortallGames/1.0'",
                                  "'User-Agent':'PortallRetro/1.0'")
    files['covers.py'] = covers.encode()
    return files


def archive(files):
    blob = io.BytesIO()
    with gzip.GzipFile(fileobj=blob, mode='wb', mtime=0, compresslevel=9) as zipped:
        with tarfile.open(fileobj=zipped, mode='w', format=tarfile.USTAR_FORMAT) as tar:
            for name, data in sorted(files.items()):
                info = tarfile.TarInfo(name)
                info.size = len(data)
                info.mode = 0o644
                tar.addfile(info, io.BytesIO(data))
    return blob.getvalue()


def main(args):
    files = context()
    if args[:1] == ['--stage']:
        target = Path(args[1])
        target.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (target/name).write_bytes(data)
        return
    payload = base64.encodebytes(archive(files)).decode().strip()
    template = (here/'installer.sh').read_text()
    template = edition.replace_once(template, '@ARCHIVE@', payload)
    (repo/'downloads/PortallRetro.sh').write_text(template)


if __name__ == '__main__':
    main(sys.argv[1:])
