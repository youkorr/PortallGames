"""PortallRetro menu: shelves, moves, top bar and motion. Small fixtures, no network or game files."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from PIL import Image

import menu
from covers import Covers
from salon import Session
from shelf import Shelf


class Clock:
    def __init__(self):
        self.now = 100.0

    def __call__(self):
        return self.now


class Shelves(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name)
        roms = data / 'roms'
        for folder, names in [('snes', 'Alpha.sfc Bravo.sfc Charlie.sfc Delta.sfc'),
                              ('nes', 'Nova.nes Orbit.nes'), ('amiga', 'Zeta.adf')]:
            (roms / folder).mkdir(parents=True)
            for name in names.split():
                (roms / folder / name).write_bytes(b'x')
        self.clock = Clock()
        timer = patch('menu.time.monotonic', self.clock)
        timer.start()
        self.addCleanup(timer.stop)
        self.lib = Shelf(roms, data)
        covers = Covers(data)
        self.addCleanup(covers.local.cache_clear)
        self.s = Session((1024, 600), self.lib, Mock(), (1024, 600), covers)
        self.s.render()

    def keys(self):
        return [row[0] for row in self.s.view.shelves(self.lib)]

    def test_no_waves(self):
        """The background stays one colour on the P4's 16-bit panel, through the JPEG, for every console."""
        for tint in {*menu.TINTS.values(), '#8a8f98'}:
            im = menu.ground(tint, (256, 160))
            im.paste('white', (0, 0, 40, 40))
            for quality in (menu.QUICK, menu.CALM):
                for sampling in (1, 2):
                    out = io.BytesIO()
                    im.save(out, 'JPEG', quality=quality, subsampling=sampling)
                    seen = Image.open(out).convert('RGB').crop((64, 64, 256, 160))
                    steps = [v >> 3 for v in range(256)], [v >> 2 for v in range(256)], [v >> 3 for v in range(256)]
                    self.assertEqual(len(seen.point(sum(steps, [])).getcolors()), 1, (tint, quality, sampling))

    def test_shelves_by_console(self):
        self.assertEqual(self.keys(), ['nes', 'snes', 'amiga', 'demo'])
        self.lib.favorites.add('snes/Bravo.sfc')
        self.lib.recent = ['amiga/Zeta.adf']
        self.assertEqual(self.keys(), ['recent', 'favs', 'nes', 'snes', 'amiga', 'demo'])

    def test_moves_and_memory(self):
        self.assertEqual(self.lib.current.title, 'Nova')
        self.s.action('down')
        self.s.action('right')
        self.s.action('right')
        self.assertEqual(self.lib.current.title, 'Charlie')
        self.s.action('up')
        self.assertEqual(self.lib.current.title, 'Nova')
        self.s.action('down')
        self.assertEqual(self.lib.current.title, 'Charlie')
        self.s.action('next')
        self.assertEqual(self.lib.current.title, 'Delta')
        self.s.action('back')
        self.assertEqual(self.lib.current.title, 'Alpha')
        self.s.action('down')
        self.s.action('down')
        self.assertEqual(self.lib.current.uid, '@demo')
        self.s.action('down')
        self.assertEqual(self.lib.current.uid, '@demo')

    def test_top_bar(self):
        self.s.action('up')
        self.assertEqual(self.s.view.zone, 'bar')
        self.s.action('right')
        self.s.action('play')
        self.assertEqual(self.s.page, 'import')
        self.s.action('back')
        self.s.view.bar = 2
        self.s.action('play')
        self.assertEqual(self.s.page, 'settings')
        self.s.action('back')
        self.s.view.bar = 0
        for _ in range(8):
            self.s.action('play')
            self.assertNotEqual(self.lib.current.uid, '@demo')
            self.assertEqual(self.s.view.zone, 'shelves')
            self.s.action('up')
            while self.s.view.zone != 'bar':
                self.s.action('up')
        self.s.action('down')
        self.assertEqual(self.s.view.zone, 'shelves')

    def test_play_and_favourite_follow_focus(self):
        self.s.action('down')
        self.s.action('right')
        self.s.action('fav')
        self.assertEqual(self.lib.favorites, {'snes/Bravo.sfc'})
        self.s.render()
        self.assertEqual(self.lib.current.title, 'Bravo')
        self.s.action('play')
        self.assertEqual(self.s.pending.title, 'Bravo')
        self.assertEqual(self.s.render().size, (1024, 600))

    def test_touch(self):
        self.s.render()
        targets = self.s.view.targets
        self.assertIn('bar:2', targets)
        tile = next(k for k in targets if k.startswith('tile:') and k != 'tile:0:0' and k.endswith(':1'))
        self.s.action(tile)
        self.assertIsNone(self.s.pending)
        focused = self.lib.current
        self.s.render()
        mine = next(k for k in self.s.view.targets if k.startswith('tile:')
                    and self.s.view.shelves(self.lib)[int(k.split(':')[1])][3][int(k.split(':')[2])] == focused)
        self.s.action(mine)
        self.assertIs(self.s.pending, focused)

    def finger(self, *path):
        # Touch packets as the P4 client sends them: count, then id, x, y per finger; then lift.
        import struct
        for x, y in path:
            self.s.fingers(struct.pack('<BHH', 0, x, y))
        self.s.fingers(b'')

    def test_drag_and_tap(self):
        self.s.render()
        self.assertEqual(self.lib.current.title, 'Nova')
        # Finger up the screen: the next console; down again: back; never into the top bar.
        self.finger((300, 450), (300, 420), (300, 330))
        self.assertEqual(self.lib.current.title, 'Alpha')
        self.finger((300, 300), (300, 330), (300, 420))
        self.assertEqual(self.lib.current.title, 'Nova')
        self.finger((300, 300), (300, 420), (300, 540))
        self.assertEqual(self.s.view.zone, 'shelves')
        # Finger to the left: the next game. A drag never plays.
        self.finger((400, 330), (370, 330), (290, 330))
        self.assertEqual(self.lib.current.title, 'Orbit')
        self.assertIsNone(self.s.pending)
        # Lift without moving: choose what was touched (here the settings button).
        self.s.render()
        l, t, r, b = self.s.view.targets['bar:2']
        self.finger(((l + r) // 2, (t + b) // 2), ((l + r) // 2 + 4, (t + b) // 2))
        self.assertEqual(self.s.page, 'settings')
        # A finger already down when the page changes does not choose on the new page.
        self.s.render()
        l, t, r, b = self.s.view.targets['back']
        import struct
        self.s.fingers(struct.pack('<BHH', 0, (l + r) // 2, (t + b) // 2))
        self.assertEqual(self.s.page, '')
        self.s.render()
        self.s.fingers(struct.pack('<BHH', 0, (l + r) // 2, (t + b) // 2 + 2))
        self.s.fingers(b'')
        self.assertEqual(self.s.page, '')
        # Touching the big cover plays the focused game.
        self.s.render()
        l, t, r, b = self.s.view.targets['hero']
        focused = self.lib.current
        self.finger(((l + r) // 2, (t + b) // 2))
        self.assertIs(self.s.pending, focused)

    def test_motion_settles(self):
        view = self.s.view
        self.s.action('right')
        self.assertEqual(self.lib.current.title, 'Orbit')
        self.assertTrue(view.moving())
        self.s.render()
        self.assertEqual(view.quality, menu.QUICK)
        self.clock.now += 1
        self.assertTrue(view.moving())
        self.s.render()
        self.assertFalse(view.moving())
        self.assertEqual(view.quality, menu.CALM)

    def test_still_setting(self):
        self.s.action('settings')
        self.s.action('option:6')
        self.assertTrue(self.lib.cfg['still'])
        self.s.action('back')
        self.s.render()
        self.s.render()
        self.s.action('down')
        self.s.render()
        self.assertFalse(self.s.view.moving())
        self.assertEqual(self.s.view.quality, menu.CALM)

    def test_welcome(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name)
        (data / 'roms').mkdir()
        lib = Shelf(data / 'roms', data)
        s = Session((800, 480), lib, Mock(), (800, 480), Covers(data))
        self.assertEqual(s.render().size, (800, 480))
        s.action('right')
        s.action('play')
        self.assertEqual(s.pending.uid, '@demo')


if __name__ == '__main__':
    unittest.main()
