"""PortallRetro • diagnostic en lecture seule : image produite par ClownMDEmu et Gearsystem avec des programmes de test originaux."""
import os, sys, time, tempfile
sys.path.insert(0, '/opt/pg'); os.chdir('/opt/pg')
from pathlib import Path
Path('/tmp/.X11-unix').mkdir(mode=0o700, parents=True, exist_ok=True)
from library import Game
from cards import CARDS
from sound import SoundRetro
from resources import select_core

def sg():
    code = bytearray([0xf3])
    for value, reg in ((0, 0), (0, 2), (0, 3), (0, 4), (0, 5), (0, 6), (2, 7), (0x40, 1)):
        code += bytes((0x3e, value, 0xd3, 0xbf, 0x3e, 0x80 | reg, 0xd3, 0xbf))
    code += b'\x18\xfe'
    data = bytearray(32768); data[:len(code)] = code
    return bytes(data)

for system, ext, build in (('megadrive', 'md', CARDS['megadrive'][1]), ('sg1000', 'sg', sg),
                           ('mastersystem', 'sms', CARDS['mastersystem'][1])):
    with tempfile.TemporaryDirectory() as work:
        data = Path(work); os.environ.update(HOME=work, XDG_RUNTIME_DIR=work)
        path = data / ('test.' + ext); path.write_bytes(build())
        game, reason = select_core(Game('@test', path, system, 'Portall'), data, Path('/roms'), 'play', reference=None)
        if reason:
            print('DIAG', system, 'bloqué', reason, flush=True); continue
        retro = SoundRetro(data, (640, 480))
        try:
            retro.start(game)
            for wait in (3, 5, 6):
                time.sleep(wait)
                im = retro.frame().convert('RGB')
                colours = sorted(im.getcolors(65536) or [], reverse=True)[:4]
                state = 'arrêté' if retro.process.poll() is not None else 'actif'
                print('DIAG', system, game.core.name, state, 'centre', im.getpixel((320, 240)), 'couleurs', colours, flush=True)
            im.save('/out/%s.png' % system)
        finally:
            retro.close()
