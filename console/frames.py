"""Tells when the game draws a picture on its virtual display, with the X server's DAMAGE extension.

Taken on Tower's own clock, pictures are from 0 to 17 ms old when they leave, now and then one of the game's is missed, and
the movement goes by small jerks even over a perfect Wi-Fi. The protocol is spoken here: the image has no library for it."""
import socket
import struct

BURST = .004    # a picture drawn in several pieces: they follow each other within this time
SETTLE = .0008  # nothing more for this long: the picture is whole


def padded(data):
    return data + bytes(-len(data) % 4)


class Frames:
    def __init__(self, number, cookie):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(3)
        try:
            self.watch(number, cookie)
        except (OSError, struct.error, IndexError) as err:
            self.sock.close()
            raise OSError(f"DAMAGE : {err}") from err
        self.sock.setblocking(False)
        self.rest = b""
        self.count = 0              # pictures the game has drawn
        self.first = self.last = 0  # when it drew the first and the last piece of this one

    def watch(self, number, cookie):
        path = f"/tmp/.X11-unix/X{number}"
        try:
            self.sock.connect(path)
        except OSError:
            self.sock.connect("\0" + path)      # without the folder, only Linux's own kind of address is there
        name = b"MIT-MAGIC-COOKIE-1"
        self.sock.sendall(struct.pack("<BxHHHHxx", 0x6c, 11, 0, len(name), len(cookie)) + padded(name) + padded(cookie))
        head = self.read(8)
        body = self.read(struct.unpack_from("<H", head, 6)[0] * 4)
        if head[0] != 1:
            raise OSError("accès refusé")
        base, _, _, vendor = struct.unpack_from("<IIIH", body, 4)
        root, = struct.unpack_from("<I", body, 32 + len(padded(bytes(vendor))) + 8*body[21])
        self.sock.sendall(struct.pack("<BxHHxx", 98, 4, 6) + padded(b"DAMAGE"))
        found = self.read(32)
        if not found[8]:
            raise OSError("extension absente")
        major, self.event = found[9], found[10]
        self.sock.sendall(struct.pack("<BBHII", major, 0, 3, 1, 1))
        self.read(32)
        # Level 3: one event when something is drawn, then none until we ask again, however much a program draws.
        self.sock.sendall(struct.pack("<BBHIIBxxx", major, 1, 4, base, root, 3))
        self.again = struct.pack("<BBHIII", major, 3, 4, base, 0, 0)

    def read(self, size):
        data = b""
        while len(data) < size:
            part = self.sock.recv(size - len(data))
            if not part:
                raise OSError("connexion fermée")
            data += part
        return data

    def fileno(self):
        return self.sock.fileno()

    def update(self, now):
        """Reads what the X server has to say, without waiting. now: time.monotonic(), the X server's clock too."""
        try:
            part = self.sock.recv(65536)
        except BlockingIOError:
            return
        if not part:
            raise OSError("Écran virtuel fermé")
        data = self.rest + part
        whole = len(data)//32*32
        self.rest = data[whole:]
        for at in range(0, whole, 32):
            if data[at] & 127 != self.event:
                continue
            # The event's own time, in whole milliseconds on 32 bits: we may have been busy since.
            age = (int(now*1000) - struct.unpack_from("<I", data, at + 12)[0] & 0xffffffff)/1000
            drawn = now - age if age < 1 else now
            if drawn - self.first > BURST:
                self.count += 1
                self.first = drawn
            self.last = drawn
            self.sock.send(self.again)

    def close(self):
        self.sock.close()
