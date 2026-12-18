"""Offline unit tests. Run in the assembled image or via console/package.py."""
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock
import struct
from PIL import Image

import app
from library import Library, scan
from retro import controls


class Console(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for folder in ("psp","nes","gb","other"):
            (self.root / folder).mkdir()
        (self.root / "psp/A (Europe) (En,Fr).ISO").write_bytes(b"test")
        (self.root / "nes/Z.nes").write_bytes(b"test")
        self.lib = Library(self.root,self.root)

    def test_library(self):
        self.assertEqual(self.lib.current.title, "A")
        self.assertEqual(self.lib.current.core.name, "ppsspp_libretro.so")
        self.assertEqual(len(self.lib.all),3)
        for file in ("psp/.hidden.iso","other/b.iso","nes/x.iso","psp/shell.sh"):
            (self.root/file).write_bytes(b"ignored")
        (self.root / "psp/s.iso").symlink_to(self.root/"nes/Z.nes")
        self.assertEqual(scan(self.root),self.lib.all)
        self.lib.action("fav")
        self.lib.played(self.lib.current)
        other = Library(self.root,self.root)
        for _ in range(2):
            other.action("right")
            self.assertEqual(other.games,[self.lib.current])
        other.action("left")
        other.action("fav")
        self.assertIsNone(other.current)
        other.action("left")
        (self.root/"gb/t.gb").write_bytes(b"test")
        other.action("refresh")
        self.assertEqual(len(other.games),4)

    def test_invalid(self):
        for msg in (b"PG2",b"PG1PAD!",b"PG2"+bytes(4),b"PG2"+b"\xff"*4):
            with self.assertRaises(ValueError):
                app.resolution(msg)

    def test_video_touch(self):
        for w,h in [(1024,600),(1280,720),(800,480)]:
            size = app.resolution(struct.pack("<3sHH",b"PG2",w,h))
            session = app.Session(size,self.lib,Mock(paused=False))
            frame = app.picture(session.render(),1025,90)
            self.assertEqual(struct.unpack_from("<HBBHHHHI",frame),
                             (0,3,0,0,0,w,h,(len(frame)-16)*1024+1))
            self.assertEqual(Image.open(io.BytesIO(frame[16:])).size,size)
            session.fingers(struct.pack("<BHH",2,w//6,h*265//600))
            self.assertEqual(self.lib.current.title,"Z")
            session.fingers(b"")
            session.fingers(struct.pack("<BHH",2,w*2//3,h*4//5))
            self.assertEqual(session.pending.title,"Z")
            self.lib.pos=0

    def test_pad(self):
        s = app.Session((1024,600),self.lib,Mock(paused=False))
        def press(mask):
            s.pad(struct.pack("<I4h2H",mask,*app.ZERO))
        press(1<<17)
        press(1<<17)
        self.assertEqual(self.lib.pos,1)
        press(0)
        press(1)
        self.assertEqual(s.pending.title,"Z")
        self.assertEqual(controls(1,(18000,0,0,0,0,0),"psp"),struct.pack("<I4h2H",1,18000,0,0,0,0,0))
        self.assertEqual(controls(1,(18000,0,0,0,0,0),"nes"),struct.pack("<I4h2H",1|(1<<19),18000,0,0,0,0,0))

if __name__ == "__main__":
    unittest.main()
