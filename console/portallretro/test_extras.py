"""PortallRetro: optional BIOS links and free fallbacks of the Atari and Amiga systems."""
from pathlib import Path
import tempfile
import unittest

import extras


class Extras(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.TemporaryDirectory()
        root = Path(self.work.name)
        self.data, self.roms, self.bundle = root/'data', root/'roms', root/'bundle'
        self.data.mkdir()
        (self.bundle/'emutos').mkdir(parents=True)
        (self.bundle/extras.EMUTOS).write_bytes(b'E'*196608)

    def tearDown(self):
        self.work.cleanup()

    def own(self, platform, name, size=16):
        folder = self.roms/'bios'/platform
        folder.mkdir(parents=True, exist_ok=True)
        (folder/name).write_bytes(b'B'*size)
        return folder/name

    def test_atari_st_uses_emutos_without_own_tos(self):
        self.assertIsNone(extras.prepare('atarist', self.data, self.roms, self.bundle))
        tos = self.data/'system/tos.img'
        self.assertEqual(tos.resolve(), (self.bundle/extras.EMUTOS).resolve())

    def test_own_tos_replaces_emutos(self):
        extras.prepare('atarist', self.data, self.roms, self.bundle)
        own = self.own('atarist', 'tos.img', 262144)
        extras.prepare('atarist', self.data, self.roms, self.bundle)
        self.assertEqual((self.data/'system/tos.img').resolve(), own.resolve())

    def test_own_bios_is_linked_and_never_overwrites(self):
        own = self.own('lynx', 'lynxboot.img', 512)
        kept = self.data/'system/7800 BIOS (U).rom'
        kept.parent.mkdir(parents=True)
        kept.write_bytes(b'mine')
        self.own('atari7800', '7800 BIOS (U).rom')
        extras.prepare('lynx', self.data, self.roms, self.bundle)
        extras.prepare('atari7800', self.data, self.roms, self.bundle)
        self.assertEqual((self.data/'system/lynxboot.img').resolve(), own.resolve())
        self.assertEqual(kept.read_bytes(), b'mine')

    def test_amiga_without_kickstart_is_not_blocked(self):
        self.assertIsNone(extras.prepare('amiga', self.data, self.roms, self.bundle))
        self.assertEqual(list((self.data/'system').iterdir()), [])

    def test_large_hidden_or_linked_files_are_ignored(self):
        self.own('amiga', 'big.rom', extras.MAX_SIZE + 1)
        self.own('amiga', '.hidden', 16)
        target = self.own('amiga', 'real.rom', 16)
        (self.roms/'bios/amiga/link.rom').symlink_to(target)
        extras.prepare('amiga', self.data, self.roms, self.bundle)
        self.assertEqual(sorted(p.name for p in (self.data/'system').iterdir()), ['real.rom'])


if __name__ == '__main__':
    unittest.main()
