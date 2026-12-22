"""PG2 window: one picture in flight for older apps, two once the app answers 'W'.
Panel pictures: turned and in 4:2:2 once the app answers 'O'."""
import socket
import struct
import threading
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
        self.retro = type('Retro', (), {'paused': False, 'sound_enabled': False})()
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


if __name__ == '__main__':
    unittest.main()
