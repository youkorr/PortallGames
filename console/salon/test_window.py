"""PG2 window: one picture in flight for older apps, two once the app answers 'W'."""
import socket
import struct
import threading
import unittest
from unittest.mock import patch
from PIL import Image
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
            offers = [screen.recv(16, socket.MSG_WAITALL) for _ in range(2)]
            self.assertEqual(offers[1], transport.WINDOW)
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
        in_flight, pictures = self.run_pump(True)
        self.assertEqual(in_flight, 2)
        self.assertEqual(pictures, [0, 1, 2])


if __name__ == '__main__':
    unittest.main()
