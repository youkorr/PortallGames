from pathlib import Path
import os
import tempfile
from unittest import TestCase
from unittest.mock import Mock, patch
from PIL import Image
import language as lang
from shelf import Shelf
from covers import Covers
from salon import Session
from players import Players,PAD,EMPTY

class Community(TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)
        self.shelf=Shelf(self.data/'roms',self.data)
        self.size=(1024,600)
        self.covers=Covers(self.data)
        self.addCleanup(self.covers.local.cache_clear)
        self.addCleanup(lang.select,'en')
        self.s=Session(self.size,self.shelf,Mock(paused=False),self.size,self.covers)

    def test_all_languages(self):
        self.assertEqual(len(lang.CODES),10)
        self.s.open('settings')
        for i,code in enumerate(lang.CODES):
            self.s.action('option:0')
            self.assertEqual(self.s.page,'language')
            self.s.render()
            self.s.action(f'locale:{i}')
            self.assertEqual(lang.t('code'),code)
            self.assertEqual(Shelf(self.shelf.root,self.data).cfg['language'],code)
            for page in ('settings','import','pads',''):
                self.s.open(page)
                self.assertEqual(self.s.render().size,self.size)
            self.s.view.pause(Image.new('RGB',self.size),0)
            self.s.open('settings')

    def test_control_pages(self):
        with patch.dict(os.environ,PG_LANG='fr'):
            session=Session(self.size,self.shelf,Mock(),self.size,self.covers)
            self.assertEqual(lang.t('games'),'Mes jeux')
        session.open('settings')
        session.action('down')
        session.action('play')
        self.assertEqual(session.page,'pads')
        session.pad(PAD.pack(0x102,0,0,0,0,0,0))
        self.assertEqual(session.page,'settings')
        session.action('back')
        self.assertFalse(session.page)

    def test_modes(self):
        pad=Players()
        normal=PAD.pack(4,0,0,0,0,0,0)
        pad.legacy(normal)
        self.assertEqual(pad.keys(1,'psp'),bytes([5])+bytes(63))
        pkt=b'\x03'+bytes(20)+b'\x05\0\x04\0'+normal+bytes(40)
        pad.update(pkt,False)
        self.assertEqual(pad.ports,[1,0,None,None])
        self.assertEqual(pad.states[0],normal)
        pad.update(b'\x01'+bytes(80),True)
        self.assertEqual(pad.ports,[None,0,None,None])
        self.assertEqual(pad.states,[EMPTY]*4)
        self.assertRaises(ValueError,pad.legacy,normal)
        self.assertRaises(ValueError,pad.update,bytes(82),False)
        self.assertRaises(ValueError,pad.update,b'\x10'+bytes(80),False)
