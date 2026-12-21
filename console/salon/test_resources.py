from pathlib import Path
import tempfile
import unittest
from resources import DOLPHIN,ensure

class ResourceTest(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name)
        self.data=self.path/'data'
        self.roms=self.path/'roms'
        self.bundle=self.path/'bundle'
        self.src=self.bundle/'dolphin-emu/Sys'
        (self.bundle/'pcsx2/resources').mkdir(parents=True)
        for name in DOLPHIN:
            p=self.src/name
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(b'installed')

    def check(self,platform):
        return ensure(platform,self.data,self.roms,self.bundle)

    def test_existing(self):
        p=self.data/'system/dolphin-emu/Sys/GC/dsp_coef.bin'
        p.parent.mkdir(parents=True)
        p.write_bytes(b'custom')
        self.assertIsNone(self.check('gamecube'))
        self.assertIsNone(self.check('wii'))
        self.assertEqual(p.read_bytes(),b'custom')
        (self.src/'codehandler.bin').unlink()
        self.assertEqual(self.check('wii'),'dolphin')

    def test_ps2(self):
        src=self.roms/'bios/ps2'
        src.mkdir(parents=True)
        (src/'README').write_bytes(b'not a BIOS')
        self.assertEqual(self.check('ps2'),'ps2bios')
        p=src/'test.BIN'
        with p.open('wb') as f:
            f.truncate(4*1024**2)
        (src/'external.BIN').symlink_to(p)
        self.assertIsNone(self.check('ps2'))
        dest=self.data/'system/pcsx2/bios'
        self.assertEqual(list(dest.iterdir()),[dest/p.name])
        self.assertTrue((dest/p.name).samefile(p))
        self.assertIsNone(self.check('ps2'))

    def test_select_core(self):
        from resources import select_core
        from library import Game
        game=Game('ps2/demo.iso',self.path/'demo.iso','ps2','Demo')
        alt,reason=select_core(game,self.data,self.roms,'auto')
        self.assertIsNone(reason)
        self.assertEqual(alt.core.name,'play_libretro.so')
        self.assertEqual(select_core(game,self.data,self.roms,'pcsx2')[1],'ps2bios')
        with (self.data/'system/pcsx2/bios/console.BIN').open('wb') as f:
            f.truncate(4*1024**2)
        self.assertEqual(select_core(game,self.data,self.roms,'auto'),(game,None))
        self.assertEqual(select_core(game,self.data,self.roms,'play'),(alt,None))

    def test_saturn_without_bios(self):
        import os
        from unittest import mock
        from resources import select_core
        from library import Game
        self.data.mkdir()
        (self.roms/'bios/saturn').mkdir(parents=True)
        game=Game('saturn/demo.cue',self.path/'demo.cue','saturn','Demo')
        # No Yabause in this image: Beetle Saturn and the BIOS message, as before.
        missing=self.path/'none.so'
        with mock.patch.object(Game,'core',new_callable=mock.PropertyMock,return_value=missing):
            self.assertEqual(select_core(game,self.data,self.roms),(game,'saturnbios'))
        core=self.path/'yabause_libretro.so'
        core.write_bytes(b'core')
        with mock.patch.object(Game,'core',new_callable=mock.PropertyMock,return_value=core):
            alt,reason=select_core(game,self.data,self.roms)
            self.assertEqual((alt.engine,reason),('yabause',None))
            with mock.patch.dict(os.environ,{'PG_SATURN':'beetle'}):
                self.assertEqual(select_core(game,self.data,self.roms),(game,'saturnbios'))
            bios=self.roms/'bios/saturn/mpr-17933.bin'
            bios.write_bytes(bytes(512*1024))   # the right size, not the reference content
            self.assertEqual(select_core(game,self.data,self.roms)[0].engine,'yabause')
            with mock.patch('resources.ensure',return_value=None):
                self.assertEqual(select_core(game,self.data,self.roms),(game,None))
                with mock.patch.dict(os.environ,{'PG_SATURN':'yabause'}):
                    self.assertEqual(select_core(game,self.data,self.roms)[0].engine,'yabause')

    def test_small_shm(self):
        from unittest.mock import Mock,patch
        from salon import Session
        from language import t
        s=Mock()
        s.pending.platform='wii'
        with patch('shutil.disk_usage',return_value=Mock(free=64*1024**2)):
            Session.launch(s)
        self.assertIsNone(s.pending)
        self.assertEqual(s.notice,t('shm'))
        s.retro.start.assert_not_called()
