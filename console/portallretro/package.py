"""Build downloads/PortallRetro.sh, the public edition installer, from the shared sources.

python3 -B console/portallretro/package.py            write the installer and the PSP trial
python3 -B console/portallretro/package.py --stage D  write the build context to D, for local tests
"""
import base64
import gzip
import hashlib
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

TRIALS = {'essai-psp': ('1', "la PSP envoyée à sa taille d'origine, en couleurs complètes."),
          'essai-psp-hd': ('hd', "la PSP dessinée deux fois plus finement (960×544) et affichée sans agrandissement.")}
TRIAL = 'retro.py salon.py transport.py test_stream.py test_original.py'.split()


def context():
    files = {}
    for folder, names in [
        (community, 'pad.c probe.py dol.py games.py cards.py ps2card.py diagnostic.py cores.py'),
        (repo/'console', 'app.py ui.py adapters.sh'),
        (salon, 'salon.py deck.py shelf.py covers.py sound.py transport.py test_stream.py test_salon.py test_window.py '
                'test_resources.py test_team.py test_original.py strings.txt language.py players.py resources.py bios.py'),
        (repo/'auto', 'connect.py'), (repo/'client', 'icon.png'),
        (here, 'Dockerfile install.py edition.py extras.py menu.py test_edition.py test_extras.py test_menu.py '
                'MENTIONS-LEGALES.md LICENCES.md')]:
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
    # Gearsystem starts its VDP in Master System mode: the SG-1000 test sets registers 0 to 6 like real software.
    cards = edition.replace_once(files['cards.py'].decode(),
        "code=bytes.fromhex('f3 3e 02 d3 bf 3e 87 d3 bf 3e 40 d3 bf 3e 81 d3 bf 18 fe')",
        "code=bytes.fromhex('f3 3e 00 d3 bf 3e 80 d3 bf 3e 00 d3 bf 3e 82 d3 bf 3e 00 d3 bf 3e 83 d3 bf "
        "3e 00 d3 bf 3e 84 d3 bf 3e 00 d3 bf 3e 85 d3 bf 3e 00 d3 bf 3e 86 d3 bf 3e 02 d3 bf 3e 87 d3 bf "
        "3e 40 d3 bf 3e 81 d3 bf 18 fe')")
    files['cards.py'] = cards.encode()
    # ClownMDEmu shows full Mega Drive green at about 125 (measured on Tower), not 255.
    probes = edition.replace_once(files['games.py'].decode(),
        "(game.platform!='gb' and g>165 and r<75 and b<95)",
        "(game.platform!='gb' and g>(100 if game.platform=='megadrive' else 165) and r<75 and b<95)")
    files['games.py'] = probes.encode()
    # Atari and Amiga: optional own BIOS, EmuTOS and AROS fallbacks (extras.py).
    res = edition.replace_once(files['resources.py'].decode(), "    system=data/'system'\n",
        "    system=data/'system'\n"
        "    if platform in ('atari7800','lynx','atarist','amiga'):\n"
        "        import extras\n"
        "        return extras.prepare(platform,data,roms,bundle)\n")
    files['resources.py'] = res.encode()
    covers = edition.replace_once(files['covers.py'].decode(), "REPOS['3ds']='Nintendo_-_Nintendo_3DS'\n",
        "REPOS['3ds']='Nintendo_-_Nintendo_3DS'\n" + "".join(
            f"REPOS['{key}']='{name}'\n" for key, name in edition.ADDED_COVERS.items()))
    files['covers.py'] = covers.encode()
    hall = edition.replace_once(files['salon.py'].decode(), "print('PortallGames • catalogue 4 •'",
                                 "print('PortallRetro • catalogue 4 •'")
    # PortallRetro menu (menu.py): one shelf per console, top bar, eased motion, Animations setting.
    hall = edition.replace_once(hall, "from deck import Deck\n", "from menu import Deck\n")
    hall = edition.replace_once(hall, "        if self.page:\n            self.panel_action(event)\n        elif event=='refresh':",
        "        if self.page:\n            self.panel_action(event)\n"
        "        elif (event:=self.view.navigate(self.lib,event)) is True:\n            pass\n"
        "        elif event=='refresh':")
    hall = edition.replace_once(hall, "    def tick(self):\n        super().tick()\n",
        "    def tick(self):\n        super().tick()\n"
        "        if not self.game and not self.pending and self.view.moving():\n            self.dirty=True\n")
    # Touch on the home screen: drag the carousel, lift to choose (menu.Deck.gesture).
    hall = edition.replace_once(hall, "    def keys(self):\n",
        "    def fingers(self,data):\n"
        "        if self.game or self.pending or self.page or not hasattr(self.view,'gesture'):\n"
        "            return super().fingers(data)\n"
        "        points=[(x,y) for _,x,y in app.struct.iter_unpack('<BHH',data)]\n"
        "        fresh=not self.contact\n"
        "        self.contact=bool(points)\n"
        "        for event in self.view.gesture(points,fresh):\n"
        "            self.action(event)\n"
        "            if self.page or self.pending:\n"
        "                break\n"
        "\n"
        "    def keys(self):\n")
    hall = edition.replace_once(hall, "count=5 if settings else", "count=6 if settings else")
    hall = edition.replace_once(hall, "self.toggle(('small','online','audio')[self.option-2])",
                                "self.toggle(('small','online','audio','still')[self.option-2])")
    files['salon.py'] = hall.encode()
    pump = edition.replace_once(files['transport.py'].decode(), "packet=app.picture(im,number,pace.q if live else 91)",
                                "packet=app.picture(im,number,pace.q if live else getattr(session.view,'quality',91))")
    files['transport.py'] = pump.encode()
    check = edition.replace_once(files['test_salon.py'].decode(),
        "            s.action('back')\n            s.action('page_next')\n            self.assertEqual(lib.pos,s.view.slots)\n"
        "            s.action('page_back')\n            self.assertEqual(lib.pos,0)\n",
        "            s.action('back')\n            self.assertIs(lib.current,lib.all[0])\n")
    # No tabs any more: favourites are a shelf, L and R turn a page.
    check = edition.replace_once(check, "        s.action('next')\n        self.assertEqual(len(lib.games),1)\n",
        "        s.action('next')\n        self.assertEqual(lib.current.platform,'gamecube')\n")
    files['test_salon.py'] = check.encode()
    # The stream test finds the pause card by colour, and the menu again after the game.
    # The PortallRetro pause card is graphite with a light selected button, and the menu
    # gains a Reprendre shelf after Comète: compare the title area, which stays the same.
    stream = edition.replace_once(files['test_stream.py'].decode(),
        "        def paused(im):\n            r,g,b=im.getpixel((size[0]*332//1024,size[1]*275//600))\n"
        "            return g>198 and b>180 and r<140\n",
        "        def near(im,x,y,colour):\n"
        "            return all(abs(a-b)<24 for a,b in zip(im.getpixel((size[0]*x//1024,size[1]*y//600)),colour))\n"
        "        def paused(im):\n"
        "            return near(im,332,275,(233,228,218)) and near(im,293,159,(28,29,33))\n")
    stream = edition.replace_once(stream,
        "                until(lambda im:not ImageChops.difference(menu,im).getbbox())\n",
        "                top=(0,0,size[0],size[1]*144//600)\n"
        "                until(lambda im:not ImageChops.difference(menu.crop(top),im.crop(top)).getbbox())\n")
    files['test_stream.py'] = stream.encode()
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
    # The PSP trials: the same sources over the local image, each under its own tag (essai-psp.sh).
    payload = base64.encodebytes(archive({n: files[n] for n in TRIAL})).decode().strip()
    same = '\n'.join(f'{hashlib.sha256(data).hexdigest()}  {n}' for n, data in sorted(files.items())
                     if n.endswith('.py') and n not in TRIAL and n != 'install.py')
    template = edition.replace_once((here/'essai-psp.sh').read_text(), '@ARCHIVE@', payload)
    template = edition.replace_once(template, '@SOMMES@', same)
    for tag, (mode, title) in TRIALS.items():
        (repo/f'downloads/PortallRetro-{tag}.sh').write_text(
            template.replace('@TAG@', tag).replace('@MODE@', mode).replace('@TITRE@', title))


if __name__ == '__main__':
    main(sys.argv[1:])
