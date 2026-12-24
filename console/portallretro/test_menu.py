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
        for tint in {*menu.TINTS.values(), '#8a8f98', '#8a7350', '#d9d4c9'}:
            im = menu.ground(tint, (256, 160))
            im.paste('white', (0, 0, 40, 40))
            for quality in (menu.QUICK, menu.CALM):
                for sampling in (1, 2):
                    out = io.BytesIO()
                    im.save(out, 'JPEG', quality=quality, subsampling=sampling)
                    seen = Image.open(out).convert('RGB').crop((64, 64, 256, 160))
                    steps = [v >> 3 for v in range(256)], [v >> 2 for v in range(256)], [v >> 3 for v in range(256)]
                    self.assertEqual(len(seen.point(sum(steps, [])).getcolors()), 1, (tint, quality, sampling))

    def test_cover_colour(self):
        """The colour taken from a cover is dark enough for white type, and one the panel shows whole."""
        for colour in ('#ff2020', '#ffff40', '#20ff80', '#3040ff', '#ffffff', '#000000', '#808080'):
            seen = menu.tone(Image.new('RGB', (300, 420), colour), '#8e7cc3')
            self.assertEqual(seen, menu.flat(seen))
            self.assertLess(max(seen), 120, colour)

    def place(self):
        view = self.s.view
        return (view.place, view.card if view.place == 'home' else view.row_key, self.lib.current.title)

    def go(self, *events):
        for event in events:
            self.s.action(event)
            self.s.render()

    def test_shelves_by_console(self):
        self.assertEqual(self.keys(), ['nes', 'snes', 'amiga'])
        self.assertEqual([g.uid for g in self.s.view.shelves(self.lib)[0][3]][-1], '@demo')
        self.lib.favorites.add('snes/Bravo.sfc')
        self.lib.recent = ['amiga/Zeta.adf']
        self.assertEqual(self.keys(), ['nes', 'snes', 'amiga', 'favs'])
        self.lib.recent = ['amiga/Zeta.adf', 'gone/Old.adf', 'nes/Orbit.nes']
        self.assertEqual(self.keys(), ['nes', 'snes', 'amiga', 'favs', 'recent'])

    def test_home(self):
        self.assertEqual(self.place(), ('home', 'hero', 'Nova'))
        self.go('right', 'right')
        self.assertEqual(self.place(), ('home', 'snes', 'Alpha'))
        self.go('right', 'right', 'right', 'right')
        self.assertEqual(self.place()[:2], ('home', 'amiga'))
        self.go('back')
        self.assertEqual(self.place(), ('home', 'hero', 'Nova'))
        self.go('left', 'down')
        self.assertEqual(self.place(), ('home', 'hero', 'Nova'))

    def test_console_and_back(self):
        self.go('right', 'right', 'play')
        self.assertIsNone(self.s.pending)
        self.assertEqual(self.place(), ('shelf', 'snes', 'Alpha'))
        self.go('right', 'right')
        self.assertEqual(self.place(), ('shelf', 'snes', 'Charlie'))
        # Up and down change console, and each one keeps its place.
        self.go('up')
        self.assertEqual(self.place(), ('shelf', 'nes', 'Nova'))
        self.go('down', 'next')
        self.assertEqual(self.place(), ('shelf', 'snes', 'Delta'))
        self.go('down', 'down', 'down')
        self.assertEqual(self.place()[:2], ('shelf', 'amiga'))
        self.go('back')
        self.assertEqual(self.place(), ('home', 'hero', 'Nova'))
        self.go('right', 'right', 'play')
        self.assertEqual(self.place(), ('shelf', 'snes', 'Delta'))
        self.go('play')
        self.assertEqual(self.s.pending.title, 'Delta')

    def test_large_card_is_the_last_game(self):
        self.lib.recent = ['amiga/Zeta.adf']
        self.s.render()
        self.assertEqual(self.place(), ('home', 'hero', 'Zeta'))
        self.s.action('play')
        self.assertEqual(self.s.pending.title, 'Zeta')

    def test_back_to_the_start_after_a_game(self):
        """After a game, by pad or by finger: the home screen as it first appeared, with that game on the large card."""
        for place in (('card:3', 'tile:0'), ('right', 'right', 'right', 'play', 'play')):
            self.go(*place)
            self.assertEqual(self.s.pending.title, 'Zeta')
            self.s.game, self.s.pending = self.s.pending, None
            self.s.retro.paused = False
            self.s.retro.frame.return_value = Image.new('RGB', (1024, 600))
            self.s.render()
            self.lib.played(self.s.game)
            self.s.finish()
            self.s.render()
            self.assertEqual(self.place(), ('home', 'hero', 'Zeta'))
            self.assertEqual(self.s.view.scroll.value(self.clock()), 0)
            self.assertFalse(self.s.view.enter.busy(self.clock()))
        # The logo leads there from anywhere, even when the large card has left the screen.
        for name in ('logo', 'start'):
            for moves in (('right',) * 4, ('right', 'right', 'play', 'right')):
                self.go(*moves)
                self.clock.now += 1
                self.s.render()
                self.tap(name)
                self.clock.now += 1
                self.s.render()
                self.assertEqual(self.place()[:2], ('home', 'hero'))
                self.assertEqual(self.s.view.targets['hero'][0], self.s.view.u(menu.LEFT))

    def test_favourites(self):
        self.lib.favorites.update({'snes/Bravo.sfc', 'nes/Orbit.nes'})
        self.go('right', 'down')
        self.assertEqual(self.place(), ('shelf', 'favs', 'Bravo'))
        self.go('back')
        self.assertEqual(self.place()[:2], ('home', 'hero'))
        self.go('right')
        # A console is not a game: Y does nothing on its tile.
        self.go('fav')
        self.assertEqual(self.lib.favorites, {'snes/Bravo.sfc', 'nes/Orbit.nes'})
        # Taking a game out of the favourites stays there, until none is left.
        self.go('down', 'fav')
        self.assertEqual(self.place(), ('shelf', 'favs', 'Orbit'))
        self.go('fav')
        self.assertEqual(self.lib.favorites, set())
        self.assertEqual(self.place(), ('shelf', 'nes', 'Orbit'))

    def test_library_changes(self):
        """A game removed, a console removed, a game added elsewhere: always a valid place."""
        self.go('right', 'right', 'right', 'play')
        self.assertEqual(self.place(), ('shelf', 'amiga', 'Zeta'))
        (self.lib.root / 'amiga/Zeta.adf').unlink()
        self.go('refresh')
        self.assertIn(self.lib.current, self.lib.all)
        self.assertNotIn('amiga', self.keys())
        self.go('back', 'back')
        self.assertEqual(self.place(), ('home', 'hero', 'Nova'))
        # As the import page does once a console is chosen.
        self.lib.pos = next(i for i, g in enumerate(self.lib.all) if g.title == 'Delta')
        self.s.render()
        self.assertEqual(self.place(), ('shelf', 'snes', 'Delta'))
        for folder in ('snes', 'nes'):
            for rom in (self.lib.root / folder).iterdir():
                rom.unlink()
        self.go('refresh')
        self.assertEqual(self.place()[:2], ('home', 'hero'))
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
            self.go('play')
            self.assertNotEqual(self.lib.current.uid, '@demo')
            self.assertEqual((self.s.view.zone, self.s.view.place), ('shelves', 'shelf'))
            self.go('back', 'up')
            self.assertEqual(self.s.view.zone, 'bar')
        self.s.action('down')
        self.assertEqual(self.s.view.zone, 'shelves')

    def test_play_and_favourite_follow_focus(self):
        self.go('right', 'right', 'play', 'right', 'fav')
        self.assertEqual(self.lib.favorites, {'snes/Bravo.sfc'})
        self.assertEqual(self.lib.current.title, 'Bravo')
        self.s.action('play')
        self.assertEqual(self.s.pending.title, 'Bravo')
        self.assertEqual(self.s.render().size, (1024, 600))

    def test_touch(self):
        self.assertIn('bar:2', self.s.view.targets)
        self.go('card:2')
        self.assertEqual(self.place(), ('shelf', 'snes', 'Alpha'))
        self.assertIsNone(self.s.pending)
        self.go('tile:1')
        self.assertEqual(self.place(), ('shelf', 'snes', 'Bravo'))
        self.assertIsNone(self.s.pending)
        self.s.action('tile:1')
        self.assertEqual(self.s.pending.title, 'Bravo')

    def tap(self, name):
        l, t, r, b = self.s.view.targets[name]
        self.finger(((l + r) // 2, (t + b) // 2))
        self.s.render()

    def test_tap_the_key_hints(self):
        self.lib.favorites.add('snes/Bravo.sfc')
        self.s.render()
        self.tap('starred')
        self.assertEqual(self.place(), ('shelf', 'favs', 'Bravo'))
        self.tap('start')
        self.assertEqual(self.place()[:2], ('home', 'hero'))
        self.tap('settings')
        self.assertEqual(self.s.page, 'settings')

    def test_every_panel(self):
        """All that can be touched is on the panel and apart, on each size, in each language."""
        import language
        self.addCleanup(language.select, 'en')
        self.lib.favorites.add('snes/Bravo.sfc')
        self.lib.recent = ['snes/Delta.sfc', 'nes/Orbit.nes']
        for size in [(1024, 600), (1280, 720), (800, 480), (720, 1280), (800, 1280), (720, 720), (480, 320)]:
            s = Session(size, self.lib, Mock(), size, self.s.covers)
            for code in language.CODES:
                language.select(code)
                for event in ('back', 'right', 'right', 'play', 'right', 'down', 'back', 'back'):
                    s.action(event)
                    self.clock.now += 1
                    s.render()
                    self.assertEqual(s.render().size, size)
                    boxes = list(s.view.targets.items())
                    for n, (name, a) in enumerate(boxes):
                        self.assertTrue(0 <= a[0] < a[2] <= size[0] and 0 <= a[1] < a[3] <= size[1], (size, code, name, a))
                        for other, b in boxes[:n]:
                            apart = a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]
                            self.assertTrue(apart, (size, code, name, other))

    def finger(self, *path):
        # Touch packets as the P4 client sends them: count, then id, x, y per finger; then lift.
        import struct
        for x, y in path:
            self.s.fingers(struct.pack('<BHH', 0, x, y))
        self.s.fingers(b'')

    def test_drag_and_tap(self):
        self.s.render()
        self.assertEqual(self.lib.current.title, 'Nova')
        # Finger to the left: the next card. Up or down: nothing here, and never into the top bar.
        self.finger((600, 330), (570, 330), (490, 330))
        self.assertEqual(self.place(), ('home', 'nes', 'Nova'))
        self.finger((300, 300), (300, 420), (300, 540))
        self.assertEqual((self.s.view.zone, self.place()), ('shelves', ('home', 'nes', 'Nova')))
        self.go('play')
        # Among the games: left for the next one, up for the next console, down for the one before.
        self.finger((400, 330), (370, 330), (290, 330))
        self.assertEqual(self.place(), ('shelf', 'nes', 'Orbit'))
        self.assertIsNone(self.s.pending)
        self.finger((300, 450), (300, 420), (300, 330))
        self.assertEqual(self.place(), ('shelf', 'snes', 'Alpha'))
        self.finger((300, 300), (300, 330), (300, 420))
        self.assertEqual(self.place(), ('shelf', 'nes', 'Orbit'))
        self.finger((300, 300), (300, 420), (300, 540))
        self.assertEqual((self.s.view.zone, self.place()), ('shelves', ('shelf', 'nes', 'Orbit')))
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
        # Touching the large card plays the last game, wherever the focus is.
        self.go('back', 'right')
        self.assertEqual(self.place()[:2], ('home', 'nes'))
        l, t, r, b = self.s.view.targets['hero']
        self.finger(((l + r) // 2, (t + b) // 2))
        self.assertEqual(self.s.pending.title, 'Nova')

    def test_motion_settles(self):
        view = self.s.view
        self.go('card:1')
        self.clock.now += 1
        self.s.render()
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

    def test_demo_in_its_console(self):
        """Comète is a NES game with a cover of its own; it never takes the large card from the player's games."""
        for rom in (self.lib.root / 'nes').iterdir():
            rom.unlink()
        self.go('refresh', 'back')
        self.assertEqual(self.keys()[0], 'nes')
        self.assertNotEqual(self.lib.current.uid, '@demo')
        demo = next(g for g in self.lib.all if g.uid == '@demo')
        self.assertEqual(self.s.view.art(demo).size, (480, 672))
        self.go('right', 'play')
        self.assertEqual(self.place()[:2], ('shelf', 'nes'))
        self.go('play')
        self.assertEqual(self.s.pending.uid, '@demo')

    def test_welcome(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        data = Path(tmp.name)
        (data / 'roms').mkdir()
        lib = Shelf(data / 'roms', data)
        s = Session((800, 480), lib, Mock(), (800, 480), Covers(data))
        self.assertEqual(s.render().size, (800, 480))
        self.assertEqual([k for k in s.view.targets if k.startswith('card:')], [])
        s.action('right')
        s.render()
        s.action('play')
        self.assertEqual(s.pending.uid, '@demo')


if __name__ == '__main__':
    unittest.main()
