"""Regression checks with synthetic files only, no commercial game or firmware."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO
import os

from library import Game, SYSTEMS
from resources import ensure, firmware
from retro import config, driver_for, launcher, video_env
from shelf import Shelf


class Platforms(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / 'data'
        self.roms = self.root / 'roms'
        self.data.mkdir()
        self.roms.mkdir()

    def deposit(self, name, size=1):
        path = self.roms / name
        path.parent.mkdir(exist_ok=True, parents=True)
        with path.open('wb') as out:
            out.truncate(size)
        return path

    def test_library(self):
        good = ['psvita/A.VPK', 'psvita/B.pkg', 'psvita/C.zip', 'psvita/D/eboot.bin',
                'xbox/E.xiso', 'xbox/F.iso', 'xbox/G.CHD', 'xbox360/H.iso',
                'xbox360/I/default.xex', 'xbox360/J.zar', 'xbox360/K.xcp', 'xbox360/L.xex']
        for name in good + ['psvita/data.bin','psvita/D/file.bin','xbox360/I/extra.xex',
                            'bios/xbox/mcpx_1.0.bin','psvita/firmware.pup','psvita/.tmp.vpk']:
            self.deposit(name)
        self.deposit('psvita/empty.pkg',0)
        books = Shelf(self.roms,self.data)
        self.assertEqual([g.uid for g in books.all[:-1]],good)
        self.assertEqual([g.title for g in books.all[:-1]],list('ABCDEFGHIJKL'))
        self.assertEqual(books.all[0].core.name,'vita3k_libretro.so')
        self.assertEqual(len(SYSTEMS),28)

    def test_import(self):
        self.deposit('example.vpk')
        self.deposit('multiple.iso')
        books = Shelf(self.roms,self.data)
        self.assertEqual(books.all[0].platform,'psvita')
        self.assertIn('xbox360',books.unresolved[0][1])
        books.assign(0,'xbox360')
        self.assertIn('xbox360',[g.platform for g in Shelf(self.roms,self.data).all])

    def test_xbox(self):
        def check():
            return ensure('xbox',self.data,self.roms)
        self.assertEqual(check(),'mcpx')
        src = self.deposit('bios/xbox/MCPX_1.0.BIN',8)
        self.assertEqual(check(),'mcpx')
        src.write_bytes(bytes(512))
        self.assertEqual(check(),'xboxbios')
        root = self.data/'system/xemu'
        self.deposit('bios/xbox/Complex_4627v1.03.bin',262144)
        for filename in ['xbox_eeprom.bin','xbox_hdd.qcow2']:
            (root/filename).write_bytes(b'existing')
            self.deposit('bios/xbox/'+filename)
            self.assertIsNone(check())
            self.assertEqual((root/filename).read_bytes(),b'existing')
        self.assertTrue((root/'mcpx_1.0.bin').samefile(src))
        self.assertIsNone(ensure('xbox360',self.data,self.roms))
        self.assertFalse((self.data/'system/xenia_edge').exists())

    def test_vita(self):
        self.assertEqual(ensure('psvita',self.data,self.roms),'vitafw')
        source = self.deposit('bios/psvita/PSP2UPDAT.PUP')
        self.assertEqual(ensure('psvita',self.data,self.roms),'vitapre')
        self.deposit('bios/vita3k/PREINST.PUP')
        self.assertIsNone(ensure('psvita',self.data,self.roms))
        root = self.data/'system/vita3k'
        self.assertTrue((root/'firmware.pup').samefile(source))
        self.deposit('bios/psvita/font.pup')
        self.assertIsNone(ensure('psvita',self.data,self.roms))
        self.assertTrue((root/'font.pup').is_file())
        self.assertEqual(source.read_bytes(),bytes(1))

    def test_installed_vita(self):
        for sub in ['pd0','vs0/sys/external','sa0/data/font/pvf']:
            d = self.data/'system/vita3k'/sub
            d.mkdir(parents=True)
            (d/'present').touch()
        self.assertIsNone(ensure('psvita',self.data,self.roms))
        with redirect_stdout(StringIO()) as log:
            self.assertIsNone(firmware('psvita',self.root/'temp',self.roms,self.data,inventory=True))
        self.assertEqual(log.getvalue(),'')

    def test_unsafe(self):
        (self.roms/'bios').symlink_to(self.root)
        (self.root/'xbox').mkdir()
        (self.root/'xbox/mcpx_1.0.bin').write_bytes(bytes(512))
        self.assertEqual(ensure('xbox',self.data,self.roms),'mcpx')
        other = self.root/'other'
        other.mkdir()
        (other/'system').symlink_to(self.root)
        with self.assertRaises(OSError):
            ensure('psvita',other,self.roms)
        self.assertFalse((self.root/'vita3k').exists())

    def test_video_profiles(self):
        with patch.dict(os.environ,PG_VITA_VIDEO='vulkan'):
            for name,driver in [('xbox','glcore'),('xbox360','vulkan'),('psvita','vulkan'),
                                ('ps2','gl'),('wii','gl'),('psp','gl')]:
                self.assertEqual(driver_for(name),driver)
                cfg = config(self.data,Game('x',self.root/'x',name,'test'))
                self.assertIn('video_driver = "'+driver+'"',cfg)
                self.assertEqual('video_context_driver = "vk_x"' in cfg,driver=='vulkan')
        with patch.dict(os.environ,PG_VITA_VIDEO='glcore'):
            self.assertEqual(driver_for('psvita'),'glcore')
            self.assertEqual(driver_for('xbox360'),'vulkan')
        self.assertEqual(launcher('intel','vulkan'),['retroarch'])
        self.assertIn('vglrun',launcher('intel','glcore')[0])
        self.assertTrue(video_env('vulkan','intel')['VK_DRIVER_FILES'].endswith('/intel_icd.json'))
        self.assertNotIn('VK_DRIVER_FILES',video_env('vulkan','cpu'))
        self.assertEqual(video_env('gl','intel'),{})
