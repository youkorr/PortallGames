"""PG2 window: one picture in flight for older apps, two once the app answers 'W'.
Panel pictures: turned and in 4:2:2 once the app answers 'O'.
Answers by UDP: a lost one is made good by the next."""
import socket
import struct
import threading
import time
import io
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch
from PIL import Image, JpegImagePlugin
import transport


class Live:
    """A game that is running: a new picture is always due."""
    def __init__(self):
        self.dirty = True
        self.game = object()
        self.pending = None
        self.tracked = False
        self.retro = type('Retro', (), {'paused': False, 'sound_enabled': False, 'show_filter': lambda *a: None})()
        self.view = None

    def tick(self):
        pass

    def render(self):
        return Image.new('RGB', (64, 48), 'green')

    def pad(self, data):
        pass


class Window(unittest.TestCase):
    def run_pump(self, answer):
        server, screen = socket.socketpair()
        screen.settimeout(3)
        session = Live()
        done = threading.Event()

        def pump():
            try:
                transport.pump(server, session)
            except (OSError, EOFError, ValueError):
                pass
            finally:
                done.set()
        with patch('app.rate', return_value=1000):
            threading.Thread(target=pump, daemon=True).start()
            offers = [screen.recv(16, socket.MSG_WAITALL) for _ in range(4)]
            self.assertEqual(offers[1:], [transport.WINDOW, transport.PANEL, transport.TURNED])
            if answer:
                screen.sendall(b'W')
            pictures = []

            def picture():
                head = screen.recv(16, socket.MSG_WAITALL)
                kind, packed = head[2], struct.unpack_from('<I', head, 12)[0]
                self.assertEqual(kind, 3)
                screen.recv(packed >> 10, socket.MSG_WAITALL)
                pictures.append(packed & 1023)

            picture()
            screen.settimeout(.4)
            try:
                while len(pictures) < 5:
                    picture()
            except socket.timeout:
                pass
            in_flight = len(pictures)
            screen.settimeout(3)
            screen.sendall(b'J' + bytes(16))
            screen.sendall(b'R')
            picture()
            screen.close()
            done.wait(3)
            server.close()
        return in_flight, pictures

    def test_older_app_keeps_one_in_flight(self):
        in_flight, pictures = self.run_pump(False)
        self.assertEqual(in_flight, 1)
        self.assertEqual(pictures, [0, 1])

    def test_window_sends_the_next_picture_before_the_answer(self):
        with patch('transport.IN_FLIGHT', 2):
            in_flight, pictures = self.run_pump(True)
        self.assertEqual(in_flight, 2)
        self.assertEqual(pictures, [0, 1, 2])

    def test_three_in_flight_when_asked(self):
        with patch('transport.IN_FLIGHT', 3):
            in_flight, pictures = self.run_pump(True)
        self.assertEqual(in_flight, 3)
        self.assertEqual(pictures, [0, 1, 2, 3])

    def test_skipped_pictures_are_counted_apart(self):
        pace, out = transport.Pace(), io.StringIO()
        with redirect_stdout(out):
            for n in range(12):
                pace.record(n * .5, n * .5 - .02, n * .5 - .018, n * .5 - .016, 1024,
                            None if n % 4 == 3 else (9000, 100, 7000, 1000, 1000))
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertRegex(lines[0], r'^En jeu • 2\.0 ACK/s .* sautees=2$')
        self.assertIn('réception 9.00', lines[1])


    def test_a_silence_is_what_the_weight_does_not_explain(self):
        pace, out = transport.Pace(), io.StringIO()
        pace.arrived(10, 9, 80000)                      # how fast the Wi-Fi is, nobody knows yet
        pace.speed = 4e6
        # 20 ms each. The first meets a silence of 60 ms, the next waits behind it, the last is 10 ms late.
        for now, left in ((10.08, 10), (10.1, 10.033), (10.13, 10.1)):
            pace.arrived(now, left, 80000)
        with redirect_stdout(out):
            for n in range(25):
                pace.record(n * .5, n * .5 - .02, n * .5 - .018, n * .5 - .016, 1024, None)
                if n == 5:                              # the log has the usual quality of its five seconds, not the last one
                    for pace.q in 40, 50, 60:
                        pace.fit(30000, 65536)
                    pace.q = 60
        lines = out.getvalue().splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn(' • Q50 • ', lines[0])
        self.assertIn(' • Q60 • ', lines[1])
        self.assertIn(' silences=0.2/s de 60 ms voyage=80/1000/1000 ms', lines[0])
        self.assertNotIn('silences', lines[1])
        self.assertNotIn('voyage', lines[1])

    def test_the_log_tells_a_full_board_from_a_slow_wifi(self):
        listener = socket.create_server(('127.0.0.1', 0))
        screen = socket.create_connection(listener.getsockname())
        server = listener.accept()[0]
        for one in (listener, screen, server):
            self.addCleanup(one.close)
        pauses = transport.Pauses(server)
        self.assertEqual(pauses.held(), '')
        server.setblocking(False)
        for _ in range(20):                             # the board reads nothing: its window closes
            try:
                server.send(bytes(1 << 20))
            except BlockingIOError:
                time.sleep(.01)
        self.assertRegex(pauses.held(), r'^ carte=\d+%( renvois=\d+)?$')      # Tower asks now and then whether it has room
        pair = socket.socketpair()
        self.assertEqual(transport.Pauses(pair[0]).held(), '')
        for one in pair:
            one.close()


class Corner(Live):
    """A panel-sized picture with one red corner, top left."""
    panel = (64, 48)

    def render(self):
        im = Image.new('RGB', (64, 48), 'green')
        im.paste('red', (0, 0, 16, 16))
        return im


class Panel(unittest.TestCase):
    def first_picture(self, session, answer):
        server, screen = socket.socketpair()
        screen.settimeout(3)
        with patch('app.rate', return_value=1000):
            threading.Thread(target=lambda: self.pump(server, session), daemon=True).start()
            for _ in range(4):
                screen.recv(16, socket.MSG_WAITALL)
            if answer is not None:
                screen.sendall(b'O' + bytes([answer]))
            # The picture sent before the answer, then (dirty again) the one after it.
            pictures = []
            for _ in range(2 if answer is not None else 1):
                head = screen.recv(16, socket.MSG_WAITALL)
                self.assertEqual(head[2], 3)
                data = screen.recv(struct.unpack_from('<I', head, 12)[0] >> 10, socket.MSG_WAITALL)
                pictures.append(Image.open(io.BytesIO(data)))
                screen.sendall(b'R')
            screen.close()
            server.close()
        return pictures[-1]

    def pump(self, server, session):
        try:
            transport.pump(server, session)
        except (OSError, EOFError, ValueError):
            pass

    def test_older_app_gets_upright_4_2_0(self):
        im = self.first_picture(Corner(), None)
        self.assertEqual(JpegImagePlugin.get_sampling(im), 2)
        self.assertGreater(im.convert('RGB').getpixel((4, 4))[0], 200)

    def test_the_menu_has_no_pace_and_gets_its_picture(self):
        session = Corner()
        session.game = None
        self.assertGreater(self.first_picture(session, None).convert('RGB').getpixel((4, 4))[0], 200)

    def test_panel_turned_half_way_gets_upside_down_4_2_2(self):
        im = self.first_picture(Corner(), 2)
        self.assertEqual(JpegImagePlugin.get_sampling(im), 1)
        rgb = im.convert('RGB')
        self.assertGreater(rgb.getpixel((59, 43))[0], 200)     # the red corner, now bottom right
        self.assertLess(rgb.getpixel((4, 4))[0], 100)

    def test_panel_turned_a_quarter_gets_upright_4_2_2(self):
        # The red corner, top left for the player: bottom left once turned 90 degrees
        # counter-clockwise, top right the other way.
        for turn, corner, opposite in ((1, (4, 59), (43, 4)), (3, (43, 4), (4, 59))):
            im = self.first_picture(Corner(), turn)
            self.assertEqual(im.size, (48, 64))
            self.assertEqual(JpegImagePlugin.get_sampling(im), 1)
            rgb = im.convert('RGB')
            self.assertGreater(rgb.getpixel(corner)[0], 200)
            self.assertLess(rgb.getpixel(opposite)[0], 100)

    def test_other_sizes_stay_as_they_are(self):
        session = Corner()
        session.panel = (1024, 600)                            # pictures smaller than the panel
        im = self.first_picture(session, 2)
        self.assertEqual(JpegImagePlugin.get_sampling(im), 2)
        self.assertGreater(im.convert('RGB').getpixel((4, 4))[0], 200)


class Datagrams(unittest.TestCase):
    """The app's side of the answers by UDP, on this machine's own network."""
    def setUp(self):
        self.session = Live()
        self.session.tracked = True
        self.pads = []
        self.session.pad = self.pads.append
        listener = socket.create_server(('127.0.0.1', 0))
        self.screen = socket.create_connection(listener.getsockname(), 3)
        self.server, _ = listener.accept()
        listener.close()
        self.out = io.StringIO()
        self.error = []
        self.heard = 0
        self.number = 0
        for one in (patch('app.rate', return_value=1000), patch('transport.IN_FLIGHT', 2), redirect_stdout(self.out)):
            one.__enter__()
            self.addCleanup(one.__exit__, None, None, None)
        self.thread = threading.Thread(target=self.pump, daemon=True)
        self.thread.start()
        self.assertEqual([self.head()[4:8] for _ in range(4)], [b'PG4\x01', b'PG5\x02', b'PG6\x03', b'PG7\x04'])
        offer = self.head()
        self.assertEqual(offer[:8], transport.FAST)
        self.assertEqual(offer[12:], bytes(4))      # nothing follows: older apps step over it
        port, self.token = struct.unpack_from('<HH', offer, 8)
        self.assertEqual(self.head(), transport.RHYTHMIC + bytes(transport.RULE) + bytes(6))
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.connect(('127.0.0.1', port))
        self.screen.sendall(b'W')

    def tearDown(self):
        self.screen.close()
        self.thread.join(3)
        self.server.close()
        self.udp.close()

    def pump(self):
        try:
            transport.pump(self.server, self.session)
        except (OSError, EOFError) as err:
            self.error.append(err)
        except ValueError as err:
            self.error.append(err)

    def head(self):
        return self.screen.recv(16, socket.MSG_WAITALL)

    def picture(self):
        """The next picture's number, or None when none comes."""
        self.screen.settimeout(.3)
        try:
            while True:
                head = self.head()
                if head == transport.HEARD:
                    self.heard += 1
                    continue
                packed = struct.unpack_from('<I', head, 12)[0]
                self.screen.recv(packed >> 10, socket.MSG_WAITALL)
                return packed & 1023
        except socket.timeout:
            return None

    def answer(self, count, token=None, number=None, pads=b'J' + bytes(81), arrived=0):
        self.number += 1
        slots = [b''] * 4
        for i in range(max(0, count - 4), count):
            slots[i % 4] = b'M' + transport.DETAIL.pack(i, 1, 2, 3, 4, 5)
        self.udp.send(transport.REPORT.pack(b'PGU1', self.token if token is None else token, arrived, number or self.number, count)
                      + b''.join(s.ljust(23, b'\0') for s in slots) + pads)

    def test_one_datagram_makes_good_those_lost_before_it(self):
        self.assertEqual([self.picture(), self.picture(), self.picture()], [0, 1, None])
        self.answer(2)                              # the one that said 1 never arrived
        self.assertEqual([self.picture(), self.picture(), self.picture()], [2, 3, None])
        self.assertEqual(self.heard, 1)
        self.answer(4)
        self.assertEqual([self.picture(), self.picture()], [4, 5])
        self.assertFalse(self.error)

    def test_foreign_and_late_datagrams_change_nothing(self):
        self.assertEqual([self.picture(), self.picture()], [0, 1])
        self.answer(1, token=self.token ^ 1)
        self.udp.send(b'PGU1')
        self.assertEqual((self.picture(), self.heard, self.pads), (None, 0, []))
        self.answer(1, number=9)
        self.assertEqual(self.picture(), 2)
        self.answer(2, number=8, pads=b'J' + b'\1' * 81)
        self.assertIsNone(self.picture())
        self.assertEqual(self.pads, [bytes(16)])

    def test_an_answer_that_comes_both_ways_counts_once(self):
        self.assertEqual([self.picture(), self.picture()], [0, 1])
        self.answer(1)
        self.assertEqual(self.picture(), 2)
        self.screen.sendall(b'M' + transport.DETAIL.pack(0, 1, 2, 3, 4, 5))     # the same, late
        self.assertIsNone(self.picture())
        self.screen.sendall(b'M' + transport.DETAIL.pack(1, 1, 2, 3, 4, 5))     # the next, first this way
        self.assertEqual(self.picture(), 3)
        self.answer(2)
        self.assertIsNone(self.picture())
        self.assertFalse(self.error)

    def test_more_answers_than_pictures_end_the_session(self):
        self.assertEqual(self.picture(), 0)
        self.answer(40)
        self.thread.join(3)
        self.assertIsInstance(self.error[0], ValueError)

    def test_the_log_names_the_cause_of_a_pause(self):
        self.picture(), self.picture()
        self.answer(1)
        self.picture()
        for _ in range(30):                         # the pads go on, the picture does not
            time.sleep(.02)
            self.answer(1)
        self.answer(2)
        self.picture()
        time.sleep(.6)                              # nothing at all
        self.answer(3)
        self.picture()
        lines = [line for line in self.out.getvalue().splitlines() if line.startswith('Pause')]
        self.assertEqual(len(lines), 2, lines)
        self.assertRegex(lines[0], r'^Pause • \d+ ms • le P4 répond sans afficher • image confirmée après \d+ ms • 3\d messages')
        self.assertRegex(lines[1], r'^Pause • \d+ ms • application du P4 muette • image confirmée')


if __name__ == '__main__':
    unittest.main()
