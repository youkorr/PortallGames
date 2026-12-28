"""Pictures between the game's: which moment is shown when, and what the graphics chip computes."""
from contextlib import redirect_stdout
import io
import os
import random
import socket
import struct
import threading
import time
import unittest
from unittest.mock import Mock, patch
from PIL import Image, ImageChops, ImageStat
import between
import transport
from test_rhythm import Rhythm


class Fake:
    """An engine whose pictures are numbers: where the world is."""
    ready = True

    def __init__(self):
        self.last, self.took = [], []

    def prepare(self, size):
        pass

    def reset(self):
        self.last = []

    def push(self, size, pixels):
        self.last = [*self.last, pixels][-2:]

    def picture(self, f):
        if len(self.last) < 2:
            return None
        return Shown(self.last[0]+(self.last[1]-self.last[0])*f)


class Shown(float):
    size = None


class Timeline(unittest.TestCase):
    def play(self, world, rate=60, seconds=5, small=lambda n: 0, missed=()):
        """The emulator draws rate pictures a second, and its n-th shows the world at world(n). Returns what is shown during the
        last second, (time, world), and how late."""
        flow, shown, before, at = between.Flow(Fake()), [], None, 100
        for n in range(1, int(rate*seconds)+1):
            now, at = at, 100+n/rate
            while flow.late and (now := now+max(.0005, flow.wait(now))) < at-1e-6:
                if flow.tick(now):
                    shown.append((flow.stamp, flow.picture()))
            if n in missed:
                continue
            here, tiny = world(n), small(n)
            kind = 0 if before is None or here != before[0] else 1 if tiny != before[1] else 2
            flow.learn(n, (.8, .01, 0)[kind])
            before = here, tiny
            if n % round(rate) == 0:
                flow.settle(rate, True)
            if flow.late:
                flow.look(Shown(here+tiny), here, n, at, kind)
                if flow.tick(at):
                    shown.append((flow.stamp, flow.picture()))
            elif kind < 2:
                shown.append((at, here+tiny))
        return [one for one in shown if one[0] > shown[-1][0]-1+1e-6], flow.late

    def check(self, shown, count, step, tick=1/60):
        self.assertEqual(len(shown), count)
        for (t0, a), (t1, b) in zip(shown, shown[1:]):
            self.assertAlmostEqual(t1-t0, tick, places=4)
            self.assertAlmostEqual(b-a, step, places=4)

    def test_sixty_even_steps_whatever_the_game_draws(self):
        for draws, late in ((1, 0), (2, 1), (3, 2)):
            shown, delay = self.play(lambda n: n//draws*draws)
            self.check(shown, 60, 1)
            self.assertEqual(delay, late)
        # 41 a second, now after one turn of the screen, now after two.
        shown, late = self.play(lambda n: n-(n*7 % 19 < 6))
        self.check(shown, 60, 1)
        self.assertEqual(late, 1)
        # A game for European televisions.
        shown, _ = self.play(lambda n: n//2*2, rate=50)
        self.check(shown, 50, 1, 1/50)

    def test_an_emulator_that_draws_only_when_the_game_does(self):
        for rate in (30, 20):
            shown, late = self.play(lambda n: n*60//rate, rate=rate)
            self.check(shown, 60, 1)
            self.assertEqual(late, 60//rate-1)

    def test_a_slower_game_still_gets_more(self):
        shown, late = self.play(lambda n: n//4*4)
        self.assertEqual((len(shown), late), (45, 2))
        shown, _ = self.play(lambda n: n//6*6)              # too long to guess what happened: as the game draws it
        self.assertEqual(len(shown), 10)

    def test_a_stopwatch_goes_on(self):
        shown, _ = self.play(lambda n: n//2*2, small=lambda n: n/10000)
        self.check([(t, round(world)) for t, world in shown], 60, 1)
        # The world stops, not the stopwatch.
        shown, _ = self.play(lambda n: min(n, 200)//2*2, small=lambda n: n/10000)
        self.assertEqual(len({world for _, world in shown}), 60)

    def test_pictures_missed_do_not_make_the_world_go_back(self):
        shown, _ = self.play(lambda n: n//2*2, missed=set(range(200, 300, 7)))
        self.assertGreaterEqual(len(shown), 55)
        self.assertTrue(all(0 < b-a < 2.1 for (_, a), (_, b) in zip(shown, shown[1:])))

    def test_it_begins_at_once_and_ends_when_the_game_is_really_faster(self):
        flow, count = between.Flow(Fake()), iter(range(1, 9999))

        def plays(draws, seconds):
            """How late it is after each second of a game that draws every so many pictures of the emulator."""
            said = []
            for _ in range(seconds):
                for n in range(60):
                    flow.learn(next(count), 0 if n % draws else .8)
                began = flow.settle(60, True)
                said.append((flow.late, began))
            return said
        self.assertEqual(plays(1, 3), [(0, False)]*3)
        self.assertEqual(plays(2, 3), [(0, False), (1, True), (1, False)])
        self.assertAlmostEqual(flow.delay, 1/60)
        back = plays(1, 6)
        self.assertEqual([late for late, _ in back], sorted((late for late, _ in back), reverse=True))
        self.assertEqual((back[1], back[-1]), ((1, False), (0, False)))
        self.assertEqual(plays(3, 3)[-1], (2, False))
        self.assertTrue(flow.settle(60, False))             # the Wi-Fi is no longer good enough
        self.assertEqual((flow.late, flow.delay), (0, 0))

    def test_what_moves_the_world(self):
        def usual(change, count=240):
            flow = between.Flow(Fake())
            for n in range(1, count+1):
                part = change(n)
                if part is not None:
                    flow.learn(n, part)
            return flow.usual
        self.assertEqual(usual(lambda n: .9 if n % 2 else .025), 2)         # a race and its stopwatch
        self.assertEqual(usual(lambda n: 0 if n % 2 else .04), 2)           # someone walks in a still room
        self.assertEqual(usual(lambda n: 0 if n % 8 else .05), 0)           # torches on the walls of a game that draws 60
        self.assertEqual(usual(lambda n: 0 if n % 4 else .05), 0)
        self.assertEqual(usual(lambda n: 0 if n % 4 else .9), 4)
        self.assertEqual(usual(lambda n: .9), 1)
        self.assertEqual(usual(lambda n: 0), 0)
        self.assertEqual(usual(lambda n: .9 if n % 2 else 0, 30), 0)        # too early to say
        self.assertEqual(usual(lambda n: None if n % 5 == 0 else 0 if n % 2 else .9), 2)      # not all of them were looked at


class Pictures(unittest.TestCase):
    """What the chip computes, with the processor in its place."""
    SIZE = 512, 320

    @classmethod
    def setUpClass(cls):
        try:
            cls.work = between.Between(between.Chip(), cls.SIZE)
        except OSError as err:
            raise unittest.SkipTest(str(err))
        cls.addClassCleanup(cls.work.chip.leave)
        same = random.Random(7)             # a world without large shapes: nothing to hold on to for a coarse search
        cls.world = Image.merge('RGB', [Image.frombytes('L', (100, 60), same.randbytes(6000)).resize((1000, 600), Image.Resampling.BICUBIC)
                                        for _ in range(3)])

    def setUp(self):
        self.work.light = False
        self.work.reset()

    def seen(self, x, y=0, count=None):
        im = self.world.crop((100+x, 100+y, 100+x+self.SIZE[0], 100+y+self.SIZE[1]))
        if count is not None:           # a display over the world, and a number that changes on it
            im.paste('black', (20, 20, 180, 60))
            for n in range(6):
                im.paste('white', (30+24*n, 28, 42+24*n, 52))
            im.paste('white' if count % 2 else 'black', (150, 28, 170, 52))
        return im

    def far(self, a, b, box=None):
        """How far apart two pictures are, away from the borders: 0 to 255."""
        box = box or (40, 40, self.SIZE[0]-40, self.SIZE[1]-40)
        return sum(ImageStat.Stat(ImageChops.difference(a.crop(box), b.crop(box))).mean)/3

    def test_half_way_is_where_the_world_was_in_the_middle(self):
        for light in (False, True):
            self.work.light = light
            for step in ((12, 0), (-30, 14), (90, 0)):
                self.work.reset()
                for n in range(3):
                    self.work.push(self.seen(n*step[0], n*step[1]).tobytes())
                    if n:
                        got = self.work.picture(.5)
                truth = self.seen(1.5*step[0], 1.5*step[1])
                self.assertLess(self.far(got, truth), 3, step)
                self.assertGreater(self.far(self.seen(2*step[0], 2*step[1]), truth), 15)
        # A third of the way, then two thirds, from the same search.
        for f in (1/3, 2/3):
            self.assertLess(self.far(self.work.picture(f), self.seen(90+90*f)), 3)

    def test_a_display_stays_in_place(self):
        for n in range(14):
            self.work.push(self.seen(n*16, count=n).tobytes())
            if n:
                got = self.work.picture(.5)
        self.assertLess(self.far(got, self.seen(0, count=13), (22, 22, 178, 58)), 6)
        self.assertLess(self.far(got, self.seen(200, count=13), (40, 100, 470, 280)), 3)

    def test_nothing_is_made_of_two_places(self):
        self.work.push(self.seen(0).tobytes())
        other = self.world.transpose(Image.Transpose.ROTATE_180).crop((0, 0, *self.SIZE)).point(lambda v: 255-v//3)
        self.work.push(other.tobytes())
        self.assertLess(self.far(self.work.picture(.5), other), 1)

    def test_another_size(self):
        self.addCleanup(self.work.resize, self.SIZE)
        self.work.resize((320, 240))
        for n in range(2):
            self.work.push(self.seen(8*n).resize((320, 240)).tobytes())
        self.assertEqual(self.work.picture(.5).size, (320, 240))


class Engine(unittest.TestCase):
    def setUp(self):
        self.out = io.StringIO()
        for one in (redirect_stdout(self.out), patch.dict(os.environ, PG_RENDER='intel', PG_BETWEEN='')):
            one.__enter__()
            self.addCleanup(one.__exit__, None, None, None)

    def make(self, name='Mesa Intel(R) UHD Graphics 770', trials=(.004,), **more):
        work = Mock(size=(64, 48), light=False, pictures=2, **more)
        work.chip.name = name
        engine = between.Engine()
        with patch('between.Chip'), patch('between.Between', return_value=work), patch.object(between.Engine, 'trial', side_effect=trials):
            engine.prepare((64, 48))
            if engine.maker:
                engine.maker.join()
        return engine, work

    def test_without_a_chip_games_go_on_as_they_are(self):
        for name in ('llvmpipe (LLVM 19.1.7, 256 bits)', 'softpipe'):
            engine, _ = self.make(name)
            self.assertFalse(engine.ready)
            self.assertIsNone(engine.picture(.5))
        self.assertEqual(self.out.getvalue().count('arrêtées'), 2)
        with patch.dict(os.environ, PG_RENDER='cpu'):
            engine, _ = self.make()
            self.assertIsNone(engine.maker)
        with patch('between.Chip', side_effect=OSError('EGL sans écran refusé')):
            engine = between.Engine()
            engine.prepare((64, 48))
            engine.maker.join()
            self.assertFalse(engine.ready)

    def test_a_slower_chip_has_less_to_do_or_nothing(self):
        for trials, ready, light in (((.004,), True, False), ((.0105, .007), True, True), ((.0105, .0104), True, True), ((.02, .014), False, True)):
            engine, work = self.make(trials=trials)
            self.assertEqual((engine.ready, work.light), (ready, light))

    def test_it_is_judged_during_the_game_too(self):
        engine, work = self.make()
        clock = [0.]
        with patch('between.time.perf_counter', lambda: clock[0]):
            def slow(seconds):
                work.picture.side_effect = lambda f: clock.__setitem__(0, clock[0]+seconds) or 'picture'
                return [engine.picture(.5) for _ in range(120)]
            slow(.006)
            self.assertFalse(work.light)
            slow(.0105)
            self.assertTrue(work.light)
            self.assertTrue(engine.ready)
            slow(.015)
            self.assertFalse(engine.ready)
        self.assertEqual(len(engine.took), 360)
        self.assertIn('trop lent', self.out.getvalue())

    def test_a_failure_ends_it_for_good(self):
        engine, work = self.make()
        work.picture.side_effect = OSError('OpenGL ES 0x505')
        self.assertIsNone(engine.picture(.5))
        self.assertIsNone(engine.picture(.5))
        self.assertEqual((engine.ready, work.picture.call_count), (False, 1))
        self.assertEqual(self.out.getvalue().count('0x505'), 1)


class Blend(Fake):
    """Pictures of one colour, half way between two others."""
    def push(self, size, pixels):
        self.last = [*self.last, Image.frombytes('RGB', size, pixels)][-2:]

    def picture(self, f):
        self.took.append(.001)
        return Image.blend(*self.last, f) if len(self.last) > 1 else None


class Loop(Rhythm):
    """The sending loop, with a game that draws every second picture only."""
    for name in dir(Rhythm):
        if name.startswith('test_'):
            locals()[name] = None
    del name

    def setUp(self):
        self.enterContext(patch('transport.Flow', lambda: between.Flow(Blend())))
        self.enterContext(patch('transport.BUDGET_PER_PIXEL', 9))       # tiny pictures weigh more than theirs
        super().setUp()

    def pump(self):
        worlds = [Image.effect_noise((64, 48), 90).convert('RGB') for _ in range(20)]
        session = self.session

        def render():
            session.dirty = False
            return worlds[session.retro.frames.count//2 % 20]
        session.retro.frames = self.session_frames()
        session.render = render
        try:
            transport.pump(self.server, session)
        except (OSError, EOFError, ValueError) as err:
            self.error.append(err)

    def test_sixty_a_second_reach_the_app_at_even_moments(self):
        self.screen.sendall(b'C')
        got, stop = [], threading.Event()

        def board():
            """Reads and answers at once, as a very good Wi-Fi would."""
            self.screen.settimeout(.5)
            try:
                while not stop.is_set():
                    head = self.head()
                    if len(head) < 16 or head[2] == 255:
                        continue
                    packed = struct.unpack_from('<I', head, 12)[0]
                    self.screen.recv(packed >> 10, socket.MSG_WAITALL)
                    got.append((time.monotonic(), struct.unpack_from('<H', head)[0]))
                    self.answer(len(got), arrived=len(got))
            except OSError:
                pass
        reader = threading.Thread(target=board, daemon=True)
        reader.start()

        def draw(count):
            """Returns how many reached the app in the last second, and the share of even steps between them."""
            begin = time.monotonic()
            for n in range(count):
                time.sleep(max(0, begin+n/60-time.monotonic()))
                self.draw()
            last = [stamp for at, stamp in got if at > time.monotonic()-1]
            steps = [(b-a & 0xffff)/4000 for a, b in zip(last, last[1:]) if a and b]
            return len(last), sum(abs(step-1/60) < .005 for step in steps)/max(1, len(steps))
        seen = [draw(220)]
        while (seen[-1][0] < 54 or seen[-1][1] < .85) and len(seen) < 6:       # the machine may have had something else to do
            seen.append(draw(70))
        self.assertGreaterEqual(seen[-1][0], 54, seen)                          # 30 without
        self.assertGreaterEqual(seen[-1][1], .85, seen)
        # The emulator draws nothing for a while, and the menu asks for a picture: the last one is sent again and again.
        still = time.monotonic()
        self.session.dirty = True
        time.sleep(.6)
        self.assertGreaterEqual(sum(at > still+.05 for at, _ in got), 4)
        stop.set()
        reader.join()
        self.assertFalse(self.error)


if __name__ == '__main__':
    unittest.main()
