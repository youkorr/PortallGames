"""The game's rhythm: when its pictures are taken, which ones leave, how many wait and where."""
from contextlib import redirect_stdout
import ctypes as C
import io
from pathlib import Path
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from PIL import Image
import frames
import retro
import transport
from test_window import Datagrams


class Drawing(unittest.TestCase):
    def setUp(self):
        Path('/tmp/.X11-unix').mkdir(mode=0o700, parents=True, exist_ok=True)       # as salon.py does

    def test_every_picture_is_counted_when_it_is_drawn(self):
        """On a real virtual display, with the program this image has for it."""
        with tempfile.TemporaryDirectory() as data:
            game = retro.Retro(Path(data), (320, 240))
            try:
                game.screen()
                seen, x = game.frames, game.x
                self.assertIsNotNone(seen)
                x.XDefaultRootWindow.argtypes = [C.c_void_p]
                x.XDefaultRootWindow.restype = root = C.c_ulong
                root = x.XDefaultRootWindow(game.conn)
                x.XDefaultGC.argtypes, x.XDefaultGC.restype = [C.c_void_p, C.c_int], C.c_void_p
                pen = x.XDefaultGC(game.conn, 0)
                x.XFillRectangle.argtypes = [C.c_void_p, C.c_ulong, C.c_void_p] + [C.c_int]*4
                x.XSync.argtypes = [C.c_void_p, C.c_int]
                time.sleep(.05)
                seen.update(time.monotonic())
                before, late = seen.count, []
                for _ in range(8):
                    at = time.monotonic()
                    for piece in range(3):                      # a picture drawn in three pieces is one picture
                        x.XFillRectangle(game.conn, root, pen, 0, piece*80, 320, 80)
                        x.XSync(game.conn, 0)
                    time.sleep(.02)
                    seen.update(time.monotonic())
                    late.append(seen.first - at)
                self.assertEqual(seen.count - before, 8)
                self.assertGreater(min(late), -.002)
                self.assertLess(sorted(late)[4], .006)
            finally:
                game.close()

    def test_a_display_without_the_extension_is_said(self):
        with tempfile.TemporaryDirectory():
            with self.assertRaises(OSError):
                frames.Frames(987654, bytes(16))


class Drawn:
    """What frames.py says, at times chosen by the test."""
    def __init__(self):
        self.count, self.first, self.last = 0, 0, 0

    def update(self, now):
        pass

    def draw(self, at):
        self.count += 1
        self.first = self.last = at


class Shutter(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.rhythm = Path(folder.name)/'rythme'
        one = patch('transport.RHYTHM', self.rhythm)
        one.start()
        self.addCleanup(one.stop)

    def play(self, pictures, seconds=2, busy=lambda at: False, fps=60, step=.0005, drawn=True, work=0, short=False, timed=False):
        """A game that draws 60 pictures a second: pictures(n) is what the n-th shows. busy: when the Wi-Fi is full.
        work: how long Tower takes to send one. timed: the app shows each at its time. Returns what left, (time, age, number)."""
        seen = Drawn() if drawn else None
        shutter = transport.Shutter(seen, fps, 100)
        shutter.short, shutter.timed = short, timed
        left, n, now, waited = [], 0, 100.0, False
        while now < 100+seconds:
            while now >= 100+n/60:
                n += 1
                if seen:
                    seen.draw(100+(n-1)/60)
            waited |= busy(now-100)
            ready = shutter.open(now, waited)
            if ready and not busy(now-100):
                waited = False
                im = pictures(n-1)
                if shutter.new(Image.new('RGB', (4, 4), im) if isinstance(im, (str, tuple)) else im, now, False):
                    left.append((now, now-(100+(n-1)/60), n-1))
                    now += work
            now += step
        return left, shutter

    def test_each_picture_leaves_once_just_after_it_was_drawn(self):
        left, shutter = self.play(lambda n: (n % 250, n//250, 0))
        self.assertEqual([n for *_, n in left], list(range(len(left))))
        self.assertGreaterEqual(len(left), 119)
        self.assertLess(max(age for _, age, _ in left), .002)
        self.assertEqual(shutter.rate(), 60)
        self.assertAlmostEqual(shutter.game, 60, delta=1.5)

    def test_a_game_s_first_pictures_do_not_set_the_app_s_clock(self):
        # They come late, while the game loads: the app shows them at once.
        for seconds, said in ((.6, False), (1, True)):
            left, shutter = self.play(lambda n: (n % 250, n//250, 0), seconds=seconds)
            self.assertEqual(len(left) >= transport.START, said)
            self.assertEqual(shutter.stamp != 0, said)

    def test_when_the_way_was_busy_the_next_one_leaves_rather_than_an_old_one(self):
        # The way is free again 10 ms after a picture was drawn: that one would be late on the panel.
        left, _ = self.play(lambda n: (n % 250, n//250, 0), busy=lambda at: at % .1 < .06)
        self.assertLess(max(age for _, age, _ in left[1:]), transport.YOUNG[0])  # the very first one does not wait
        # But one that has just been drawn does not wait.
        left, _ = self.play(lambda n: (n % 250, n//250, 0), busy=lambda at: at % .1 < .0533)
        self.assertTrue(any(age > .002 for _, age, _ in left))

    def test_an_app_that_keeps_the_rhythm_gets_the_old_one_too(self):
        # Silences of 25 ms: the way is free again 8 ms after a picture was drawn.
        def silent(at):
            return .0333 < at % .1 < .0583
        fewer, more = (self.play(lambda n: (n % 250, n//250, 0), busy=silent, timed=timed)[0] for timed in (False, True))
        self.assertGreaterEqual(len(more)-len(fewer), 15)       # one each time
        self.assertGreater(max(age for _, age, _ in more), transport.YOUNG[0])
        self.assertEqual(len({n for *_, n in more}), len(more))

    def test_without_and_with_computed_pictures_take_turns(self):
        self.rhythm.write_text('tour')
        shutter = transport.Shutter(Drawn(), 60, 100)
        self.assertEqual([(shutter.bare, 'calcul=sans' in shutter.note()) for _ in range(8)],
                         [(True, True)]*2+[(False, False)]*2+[(True, True)]*2+[(False, False)]*2)
        for said, former, bare in (('', 0, 0), ('envoi', 1, 0), ('envoi 24 30 A', 1, 0), ('sans', 0, 1), ('1', 0, 0)):
            self.rhythm.write_text(said)
            shutter.settings()
            self.assertEqual((shutter.former, shutter.bare, shutter.held), (former, bare, said == '1'))
        self.rhythm.write_text('envoi 24 30 A')
        shutter.settings()
        self.assertEqual((shutter.rule, shutter.letter), ((24, 30), 'A'))

    def test_a_slow_server_does_not_wait_for_the_next_one(self):
        left, _ = self.play(lambda n: (n % 250, n//250, 0), work=.0195)
        self.assertGreater(len(left)/2, 46)                     # 50 with no wait at all, 43 when it waited

    def test_a_game_of_30_pictures_is_not_sent_twice_and_gets_finer_ones(self):
        left, shutter = self.play(lambda n: (n//2 % 250, n//500, 0), seconds=3)
        self.assertEqual({n % 2 for *_, n in left}, {0})
        self.assertAlmostEqual(len(left)/3, 30, delta=1)
        self.assertEqual((shutter.rate(), round(shutter.game)), (transport.LEAST, 30))
        self.assertEqual(shutter.note(), ' tourne=60/s jeu=30/s')

    @staticmethod
    def race(world):
        """The n-th picture of a race: the world has moved world(n) times, the stopwatch n times."""
        def picture(n):
            im = Image.new('RGB', (256, 150), (world(n)*37 % 251, 90, 40))
            im.paste((n*5 % 256, n//50, 255), (200, 10, 230, 20))
            return im
        return picture

    def test_a_stopwatch_does_not_take_the_place_of_the_world(self):
        # 30 or 20 pictures of the world a second, and a stopwatch at each of the 60.
        for step in (2, 3):
            left, shutter = self.play(self.race(lambda n: n//step), seconds=3, short=True)
            left = [n for *_, n in left if n > 20]                  # it learns first
            self.assertEqual({n % step for n in left}, {0})
            self.assertEqual(len(left), len(range(21+-21 % step, 180, step)))
            self.assertAlmostEqual(shutter.game, 60/step, delta=1)
            self.assertEqual(shutter.rate(), transport.LEAST)
            self.assertRegex(shutter.note(), f'^ tourne=60/s jeu={60//step}/s ecartees={60-60//step}/s$')
            # With enough room on the Wi-Fi, everything leaves.
            left, shutter = self.play(self.race(lambda n: n//step), seconds=3)
            self.assertGreaterEqual(len(left), 179)
            self.assertRegex(shutter.note(), f'^ tourne=60/s jeu=60/s detail={60-60//step}/s$')

    def test_a_stopwatch_is_known_for_what_it_is_while_pictures_are_missing(self):
        # The Wi-Fi is full now and then: two pictures out of three are looked at, until this one knows better.
        full = lambda at: at < 1.5 and round(at*60-.3) % 3 == 2
        left, _ = self.play(self.race(lambda n: n//2), seconds=3, busy=full, short=True)
        self.assertEqual({n % 2 for *_, n in left if n > 95}, {0})
        self.assertGreater(len([n for *_, n in left if n > 95]), 40)

    def test_small_things_are_seen_when_only_they_move(self):
        # The world stops: the stopwatch must not. And one that moves at every picture has nothing to leave behind.
        left, _ = self.play(self.race(lambda n: min(n, 90)//2), seconds=3, short=True)
        after = [n for *_, n in left if n > 90]
        self.assertGreaterEqual(len(after), 179-90-4)
        self.assertLessEqual(max(b-a for a, b in zip(after, after[1:])), 2)
        left, _ = self.play(self.race(lambda n: n), short=True)
        self.assertGreaterEqual(len(left), 119)
        # Walks for half a second, stands for half a second.
        left, _ = self.play(self.race(lambda n: n//60*30+min(n % 60, 30)), seconds=4, short=True)
        self.assertGreaterEqual(len(left), 239-8)

    def test_the_wifi_is_short_until_the_pictures_are_really_better(self):
        shutter, pace = transport.Shutter(Drawn(), 60, 100), transport.Pace()
        weigh = lambda q: transport.WEIGHS[q-transport.GROWTH[0][0]]
        pace.limit, pace.top = 1, 78
        pace.budget = 65*1024
        shutter.crowded(pace)
        self.assertFalse(shutter.short)                         # nobody knows yet
        # The quality all the pictures would have if none stayed behind, whatever the present one is.
        for q, short in ((78, 0), (70, 0), (69, 1), (75, 1), (76, 0), (71, 0), (40, 1)):
            pace.dense = pace.budget/weigh(q)
            shutter.crowded(pace)
            self.assertEqual(shutter.short, bool(short), q)
        # A game of 30 that has a stopwatch: the pictures left behind do not make room for themselves.
        shutter.pace, shutter.short = 60, True
        shutter.pairs.extend([0, 1]*30)
        shutter.count()
        self.assertEqual((shutter.game, shutter.rate()), (30, transport.LEAST))
        pace.speed = 4e6
        pace.dense = pace.budget/weigh(75)
        self.assertGreater(pace.allowed(shutter.rate()), pace.budget*1.7)
        shutter.crowded(pace)
        self.assertTrue(shutter.short)
        shutter.plain = True
        shutter.crowded(pace)
        self.assertFalse(shutter.short)
        self.assertEqual((shutter.game, shutter.rate()), (60, 60))      # known at once

    def test_a_crowded_wifi_does_not_make_a_game_a_slow_one(self):
        # Every other picture finds the way taken: nothing says that the game draws only 30.
        _, shutter = self.play(lambda n: (n % 250, n//250, 0), seconds=4, busy=lambda at: round(at*60) % 2)
        self.assertEqual((shutter.rate(), shutter.game), (60, 0))

    def test_a_drawing_that_nobody_tells_of_goes_back_to_tower_s_own_clock(self):
        seen, count, now = Drawn(), 0, 100.0
        shutter = transport.Shutter(seen, 60, now)
        with redirect_stdout(io.StringIO()) as out:
            while now < 105:
                now += .001
                if shutter.open(now, False) and shutter.new(Image.new('RGB', (4, 4), (int(now*60) % 250, 0, 0)), now, False):
                    count += now > 103
        self.assertAlmostEqual(count/2, 60, delta=2)
        self.assertIn('horloge de Tower', out.getvalue())
        self.assertEqual(shutter.stamp, 0)

    def test_a_still_picture_goes_out_ten_times_a_second(self):
        left, _ = self.play(lambda n: 'red')
        self.assertAlmostEqual(len(left)/2, 10, delta=1.5)

    def test_a_picture_sent_again_is_shown_at_once(self):
        # Its old time would tell the app that the game's pictures now come late.
        seen = Drawn()
        shutter = transport.Shutter(seen, 60, 100)
        shutter.passed = transport.START
        im = Image.new('RGB', (4, 4), 'red')
        for at, draws, sent, said in ((100, True, True, True), (100.05, False, False, False), (100.11, False, True, False),
                                      (100.22, False, True, False), (100.23, True, False, True)):
            if draws:
                seen.draw(at)
            self.assertEqual(shutter.new(im, at, False), sent)
            self.assertEqual(shutter.stamp, (int(at*4000) & 0xffff) if said else 0)

    def test_the_rate_asked_for_is_kept(self):
        left, _ = self.play(lambda n: (n % 250, n//250, 0), fps=30)
        self.assertAlmostEqual(len(left)/2, 30, delta=1)

    def test_without_events_or_when_asked_it_is_tower_s_own_clock(self):
        left, shutter = self.play(lambda n: 'red', drawn=False)
        self.assertAlmostEqual(len(left)/2, 60, delta=2)
        self.assertEqual((shutter.stamp, shutter.rate(), shutter.note()), (0, 60, ''))
        self.rhythm.write_text('1\n')
        left, shutter = self.play(lambda n: 'red')
        self.assertAlmostEqual(len(left)/2, 60, delta=2)
        self.assertEqual((shutter.stamp, shutter.rate(), shutter.note()[-13:]), (0, 60, ' rythme=avant'))

    def test_the_rule_comes_from_the_file_and_nothing_else_does(self):
        for said, rule in (('24 30', (24, 30)), ('300 7', (99, 7)), ('', transport.RULE), ('x y', transport.RULE), ('3', transport.RULE)):
            self.rhythm.write_text(said)
            _, shutter = self.play(lambda n: 'red', seconds=.1)
            self.assertEqual((shutter.rule, shutter.held, shutter.letter), (rule, False, ''))
        for said, rule, held in (('1 A', transport.RULE, True), ('B', transport.RULE, False), ('24 30 C', (24, 30), False)):
            self.rhythm.write_text(said)
            _, shutter = self.play(lambda n: 'red', seconds=.1)
            self.assertEqual((shutter.rule, shutter.held, shutter.letter), (rule, held, said[-1]))

    def test_the_letter_is_in_the_corner(self):
        im = Image.new('RGB', (1024, 600), 'red')
        transport.mark(im, 'A')
        corner = im.crop((0, 0, 75, 75)).getcolors(9999)
        self.assertGreater(max(n for n, c in corner if c == (16, 26, 45)), 2000)
        self.assertGreater(max(n for n, c in corner if c == (255, 255, 255)), 300)
        self.assertEqual(im.crop((100, 0, 1024, 600)).getcolors(), [(924*600, (255, 0, 0))])

    def test_the_jerks_are_counted_on_the_board_s_own_clock(self):
        for shown in (None, True):
            pace = transport.Pace()
            for n in range(60):
                drawn = 10+n/60
                at = drawn+.05+(.015 if n % 10 == 5 else 0)     # one picture in ten comes 15 ms late
                pace.record(at, drawn, drawn, drawn, 9000, (1, 1, 1, 1, 1), 0, drawn, int(at*4000) & 0xffff if shown else None)
            self.assertEqual(pace.jerks, 12)                    # too long before it, too short after


class Rhythm(Datagrams):
    """The sending loop with an app that keeps the game's rhythm."""
    # Those of Datagrams have run in their own class.
    for name in dir(Datagrams):
        if name.startswith('test_'):
            locals()[name] = None
    del name

    WORDS = ''

    def session_frames(self):
        """A game that draws whenever the test says so."""
        wake, self.wake = socket.socketpair()
        wake.setblocking(False)
        self.addCleanup(wake.close)
        self.addCleanup(self.wake.close)

        class Live(Drawn):
            def fileno(self):
                return wake.fileno()

            def update(self, now):
                try:
                    for at in struct.iter_unpack('<d', wake.recv(4096)):
                        self.draw(*at)
                except BlockingIOError:
                    pass
        return Live()

    def setUp(self):
        self.colour = 0
        self.gone = threading.Event()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        rhythm = Path(folder.name)/'rythme'
        rhythm.write_text(self.WORDS)
        for one in patch('transport.START', 0), patch('transport.RHYTHM', rhythm):
            one.start()
            self.addCleanup(one.stop)
        super().setUp()

    def pump(self):
        self.session.retro.frames = self.session_frames()

        def render():
            self.session.dirty = False
            self.colour += 1
            return Image.new('RGB', (64, 48), (self.colour*5 % 250, 0, 0))
        self.session.render = render
        super().pump()

    def draw(self):
        at = time.monotonic()
        self.wake.send(struct.pack('<d', at))
        return at

    def head_of_picture(self):
        """(number, stamp) of the next picture, or None."""
        self.screen.settimeout(.09)                             # still ones go out every 0.1 s
        try:
            while True:
                head = self.head()
                if head[2] == 255:
                    continue
                packed = struct.unpack_from('<I', head, 12)[0]
                self.screen.recv(packed >> 10, socket.MSG_WAITALL)
                return packed & 1023, struct.unpack_from('<H', head)[0]
        except socket.timeout:
            return None

    def begin(self):
        """Two pictures as before, then the app says that it keeps the rhythm."""
        self.assertEqual(self.head_of_picture()[0], 0)
        self.draw()
        self.assertEqual(self.head_of_picture()[0], 1)
        self.draw()
        self.assertIsNone(self.head_of_picture())               # as many as an app without the clock may get
        self.screen.sendall(b'C')
        time.sleep(.02)
        self.answer(2, arrived=2)
        self.assertEqual(self.head_of_picture()[0], 2)          # nothing had left for a while
        self.answer(3, arrived=3)
        time.sleep(.01)

    def test_pictures_that_wait_on_the_board_do_not_hold_the_next_ones(self):
        self.begin()
        got = []
        for n in range(3, 12):
            at = self.draw()
            one = self.head_of_picture()
            if one:
                got.append(one[0])
                self.assertLess(((one[1]-int(at*4000)+8) & 0xffff), 16)     # says when it was drawn, within 2 ms
                self.answer(3, arrived=n+1)                     # it has arrived, and is not shown yet
                time.sleep(.01)
        self.assertEqual(got, list(range(3, 3+transport.DEPTH)))
        self.answer(5, arrived=9)
        time.sleep(.01)
        self.draw()
        self.assertEqual(self.head_of_picture()[0], 9)
        self.assertFalse(self.error)

    def test_the_way_of_each_picture_is_timed(self):
        # From its leaving to the datagram that says it has arrived. Those of the menu and of the game's start are not.
        self.begin()
        timed = []
        with patch('transport.Pace.arrived', lambda pace, now, left, length: timed.append((now-left, length))):
            for n, silence in ((3, .06), (4, 0)):
                self.draw()
                self.assertEqual(self.head_of_picture()[0], n)
                time.sleep(silence)
                self.answer(3, arrived=n)                       # not yet
                time.sleep(.01)
                self.answer(3, arrived=n+1)
                self.answer(3, arrived=n+1)
                time.sleep(.01)
        self.assertEqual(len(timed), 2)
        self.assertGreater(timed[0][0], .06)
        self.assertLess(timed[1][0], .05)
        self.assertGreater(min(length for _, length in timed), 300)
        self.assertFalse(self.error)

    def few(self):
        """The pictures that leave while none is said to have arrived."""
        self.begin()
        got = []
        for _ in range(5):
            self.draw()
            one = self.head_of_picture()
            if one:
                got.append(one[0])
        self.assertFalse(self.error)
        return got

    def test_no_more_than_three_share_the_wifi(self):
        self.assertEqual(self.few(), [3, 4] if self.WORDS else [3, 4, 5])


class Former(Rhythm):
    """Two as before, with the word."""
    WORDS = 'envoi'
    for name in dir(Rhythm):
        if name.startswith('test_') and 'share_the_wifi' not in name:
            locals()[name] = None
    del name



if __name__ == '__main__':
    unittest.main()
