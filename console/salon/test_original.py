"""A console sent at its own size: the server connects again when its game starts and when it ends."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
from queue import Queue
import socket
import struct
import tempfile
import time
import unittest
from unittest.mock import patch
from PIL import Image, JpegImagePlugin
import app
import salon
from covers import Covers
from shelf import Shelf
from transport import Pace, budget, original_size, render_size, ORIGINAL_TOP

ON = {'PORTALL_ORIGINAL': '1'}


class FakeRetro:
    """Stands for RetroArch: green pictures of the size it was given."""
    made = []

    def __init__(self, data, size):
        self.size, self.paused, self.exact, self.sound_enabled = size, False, False, False
        self.core_options = {}
        self.process = None
        self.closed = False
        self.started = 0
        self.made.append(self)

    def start(self, game):
        self.game, self.started = game, time.monotonic()
        self.process = type('P', (), {'pid': 1, 'poll': lambda s: None})()

    def frame(self):
        return Image.new('RGB', self.size, (20, 200, 40))

    def keys(self, state):
        pass

    def pause(self, value):
        self.paused = value

    def stop(self):
        self.process, self.paused = None, False

    def close(self):
        self.closed = True


class Sizes(unittest.TestCase):
    def test_off_by_default(self):
        with patch.dict(os.environ):
            os.environ.pop('PORTALL_ORIGINAL', None)
            self.assertIsNone(original_size('psp', (1024, 600)))

    @patch.dict(os.environ, PORTALL_ORIGINAL='hd')
    def test_fine(self):
        self.assertEqual(original_size('psp', (1024, 600)), (1024, 600))
        self.assertEqual(original_size('psp', (1280, 720)), (1280, 720))
        self.assertIsNone(original_size('psp', (800, 480)))
        self.assertIsNone(original_size('ps2', (1024, 600)))

    @patch.dict(os.environ, ON)
    def test_sizes(self):
        self.assertEqual(original_size('psp', (1024, 600)), (480, 280))
        self.assertEqual(original_size('psp', (1280, 720)), (480, 272))
        self.assertEqual(original_size('psp', (800, 480)), (480, 288))
        for platform, panel in (('ps2', (1024, 600)), ('psp', (600, 1024)), ('psp', (480, 320))):
            self.assertIsNone(original_size(platform, panel), (platform, panel))

    def test_quality(self):
        self.assertEqual(budget((480, 280), True), 45*1024)
        for pace, top in ((Pace(), 78), (Pace(ORIGINAL_TOP), 90)):
            for _ in range(24*20):
                pace.adapt(.015)
            self.assertEqual(pace.top, top)


class RoundTrip(unittest.TestCase):
    def play(self, small, mode='1'):
        """Menu, PSP game, pause, leave, menu. Returns what the app received on each connection."""
        FakeRetro.made = []
        links, seen = Queue(), []
        with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
            data = Path(tmp)
            roms = data/'roms'
            (roms/'psp').mkdir(parents=True)
            (roms/'psp/Essai.iso').write_bytes(b'x')
            games = Shelf(roms, data)
            games.cfg.update(small=small)
            games.pos = next(i for i, g in enumerate(games.games) if g.platform == 'psp')

            def server():
                before = None
                for _ in range(3):
                    ours, theirs = socket.socketpair()
                    links.put(theirs)
                    with ours:
                        try:
                            before = salon.serve(ours, games, Covers(data), before)
                        except EOFError:
                            return

            def connect():
                screen = links.get(timeout=5)
                screen.settimeout(5)
                screen.sendall(struct.pack('<3sHH', b'PG2', 1024, 600))
                return screen

            def frame(screen):
                while True:
                    kind, w, h, packed = struct.unpack('<2xB5xHHI', app.read(screen, 16))
                    if kind != 255:
                        im = Image.open(io.BytesIO(app.read(screen, packed >> 10)))
                        self.assertEqual(im.size, (w, h))
                        screen.sendall(b'R')
                        return im

            def pad(screen, mask):
                screen.sendall(b'J'+struct.pack('<I4h2H', mask, *app.ZERO))

            def drain(screen):
                """Pictures until the server hangs up."""
                last = None
                while True:
                    try:
                        last = frame(screen)
                    except (EOFError, ConnectionError):
                        screen.close()
                        return last

            real = Path.is_file
            with patch.object(salon, 'SoundRetro', FakeRetro), patch.dict(os.environ, PORTALL_ORIGINAL=mode), \
                    patch.object(app, 'using_render_node', return_value=True), \
                    patch.object(salon, 'select_core', lambda g, *a: (g, None)), \
                    patch.object(Path, 'is_file', lambda p: p.suffix == '.so' or real(p)):
                future = pool.submit(server)
                screen = connect()
                seen.append(frame(screen))
                pad(screen, 1)                              # A: play, and A stays held
                drain(screen)
                screen = connect()
                pad(screen, 1)
                seen.append(frame(screen))                  # the launch card, at the console's size
                pad(screen, 0)
                stop = time.monotonic()+4
                while (im := frame(screen)).convert('RGB').getpixel((240, 140))[1] < 150:
                    self.assertLess(time.monotonic(), stop)
                seen.append(im)
                pad(screen, app.BOTH)                       # pause
                pad(screen, 0)
                while (im := frame(screen)).convert('RGB').getpixel((240, 240))[1] > 150:
                    self.assertLess(time.monotonic(), stop)
                seen.append(im)
                pad(screen, 1 << 17)
                pad(screen, 0)
                pad(screen, 1)                              # Leave, and A stays held
                drain(screen)
                screen = connect()
                pad(screen, 1)
                seen.append(frame(screen))
                screen.settimeout(.6)                       # A held: the game does not start again
                quiet = False
                try:
                    while struct.unpack('<2xB5xHHI', app.read(screen, 16))[0] == 255:
                        pass
                except (socket.timeout, TimeoutError):
                    quiet = True
                screen.close()
                future.result(timeout=8)
        self.assertTrue(quiet)
        self.assertTrue(all(r.closed for r in FakeRetro.made))
        return seen

    def test_menu_game_menu(self):
        for small in (False, True):
            with self.subTest(small=small):
                menu, card, game, pause, back = self.play(small)
                usual = render_size((1024, 600), small)     # Natif or Fluide, as chosen in the settings
                self.assertEqual([menu.size, back.size], [usual]*2)
                self.assertEqual({card.size, game.size, pause.size}, {(480, 280)})
                self.assertEqual([JpegImagePlugin.get_sampling(im) for im in (menu, card, game, pause, back)],
                                 [2, 0, 0, 0, 2])
                self.assertEqual([r.exact for r in FakeRetro.made], [False, True, False])

    def test_fine_game(self):
        """hd: the panel's size while the game runs, the core told to draw finer, then Fluide again."""
        menu, card, game, pause, back = self.play(True, 'hd')
        self.assertEqual([im.size for im in (menu, card, game, pause, back)],
                         [(816, 480), (1024, 600), (1024, 600), (1024, 600), (816, 480)])
        self.assertEqual([r.core_options for r in FakeRetro.made],
                         [{}, {'ppsspp_internal_resolution': '960x544'}, {}])


if __name__ == '__main__':
    unittest.main()
