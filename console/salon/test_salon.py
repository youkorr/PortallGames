"""Small fixtures, no network or private game files."""
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch
from PIL import Image
from covers import Covers, links
from salon import Session
from shelf import Shelf
from transport import logical_size, render_size, Pace


def disc_fixture():
    # ISO9660 partial fixture containing only a tiny cover asset.
    def record(name,block,size,flags):
        item=bytearray(33+len(name))
        item[0]=len(item)
        struct.pack_into('<I',item,2,block)
        struct.pack_into('<I',item,10,size)
        item[25]=flags
        item[32]=len(name)
        item[33:]=name
        return item
    b=io.BytesIO()
    Image.new('RGB',(22,20),'red').save(b,'PNG')
    img=b.getvalue()
    data=bytearray(20*2048)
    for i,rec in [(16*2048,b'\x01CD001\x01'),(16*2048+128,b'\x00\x08'),
                  (16*2048+156,record(b'\0',17,2048,2)),
                  (17*2048,record(b'PSP_GAME',18,2048,2)),
                  (18*2048,record(b'PIC1.PNG;1',19,len(img),0)),(19*2048,img)]:
        data[i:i+len(rec)]=rec
    return data


class Salon(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name)
        self.root=self.data/'roms'
        self.root.mkdir()
        self.covers=Covers(self.data)
        self.addCleanup(self.covers.local.cache_clear)

    def test_import(self):
        (self.root/'psp').mkdir()
        (self.root/'psp/Essai.iso').write_bytes(b'old')
        (self.root/'Essai2.iso').write_bytes(disc_fixture())
        (self.root/'lien.iso').symlink_to('Essai2.iso')
        (self.root/'fichier.chd').write_bytes(b'untouched')
        (self.root/'incomplet.part').touch()
        lib=Shelf(self.root,self.data)
        self.assertEqual([g.platform for g in lib.all],['psp','psp','nes'])
        self.assertEqual(len(lib.unresolved),1)
        self.assertRaises(ValueError,lib.assign,0,'gba')
        lib.assign(0,'psx')
        self.assertEqual(lib.current.platform,'psx')
        self.assertEqual(Shelf(self.root,self.data).unresolved,[])
        self.assertEqual((self.root/'fichier.chd').read_bytes(),b'untouched')

    def test_covers(self):
        rom=self.root/'Long titre (Europe).iso'
        rom.write_bytes(disc_fixture())
        game=Shelf(self.root,self.data).current
        self.assertEqual(game.title,'Long titre')
        self.assertNotIn(str(self.root),next(links(game)))
        self.assertIn('Long%20titre%20%28Europe%29.png',next(links(game)))
        self.covers.request(game)
        self.assertIsNone(self.covers.thread)
        self.assertEqual(self.covers.local(game,0).size,(22,20))
        self.covers.enabled=True
        with patch('covers.download',return_value=Image.new('RGB',(60,88),'green')) as fetch:
            self.covers.request(game)
            self.covers.requests.join()
            fetch.assert_called_once_with(game)
            self.covers.request(game)
            self.assertEqual(self.covers.local(game,1).size,(60,88))
        Image.new('RGB',(33,77),'blue').save(rom.with_suffix('.png'))
        self.assertEqual(self.covers.local(game,2).size,(33,77))

    def test_menus(self):
        for i in range(10):
            (self.root/f'Cartouche {i}.nes').write_bytes(b'x')
        (self.root/'Autre.iso').write_bytes(b'test')
        for size in [(1024,600),(1280,720),(800,480),(720,1280),(720,720),(480,320),(320,240)]:
            lib=Shelf(self.root,self.data)
            s=Session(size,lib,Mock(),size,self.covers)
            for page in ('','import','settings'):
                s.open(page)
                self.assertEqual(s.render().size,size)
                w,h=s.view.units
                for event,(l,t,r,b) in s.view.targets.items():
                    point=((l+r)*size[0]//(2*w),(t+b)*size[1]//(2*h))
                    self.assertEqual(list(s.view.hits([point])),[event],(size,page,point))
            s.action('back')
            s.action('page_next')
            self.assertEqual(lib.pos,s.view.slots)
            s.action('page_back')
            self.assertEqual(lib.pos,0)

    def test_controls(self):
        (self.root/'jeu.iso').write_bytes(b'test')
        lib=Shelf(self.root,self.data)
        size=(1024,600)
        s=Session(size,lib,Mock(),size,self.covers)
        s.action('import')
        s.action('option:2')
        s.action('associate')
        self.assertEqual(lib.current.platform,'gamecube')
        s.action('fav')
        s.action('next')
        self.assertEqual(len(lib.games),1)
        s.action('settings')
        s.action('option:2')
        check=Shelf(self.root,self.data)
        self.assertTrue(check.cfg['small'])
        self.assertFalse(check.cfg.get('audio'))
        self.assertFalse(check.cfg.get('online'))
        self.assertEqual(check.favorites,{'jeu.iso'})

    def test_pacing(self):
        for panel,expect in [((1280,720),(1024,576)),((720,1280),(576,1024)),
                             ((1024,600),(816,480)),((320,240),(320,240))]:
            self.assertEqual(logical_size(struct.pack('<3sHH',b'PG2',*panel)),panel)
            self.assertEqual(render_size(panel,True),expect)
            self.assertEqual(render_size(panel,False),panel)
        self.assertRaises(ValueError,logical_size,b'PG2\xff\xff\xff\xff')
        p=Pace()
        for _ in range(500):
            p.adapt(.050)
        self.assertEqual(p.q,52)
        for _ in range(500):
            p.adapt(.019)
        self.assertEqual(p.q,78)

    def test_sticks_stay_sticks(self):
        # Analog consoles get the stick alone; D-pad-only consoles also get directions from it.
        from retro import controls, driver_for
        for platform in ('ps2','ps3','wiiu','gamecube'):
            self.assertEqual(controls(0,(18000,0,0,0,0,0),platform)[:4],bytes(4))
        self.assertNotEqual(controls(0,(18000,0,0,0,0,0),'snes')[:4],bytes(4))
        self.assertEqual(driver_for('ps3'),'vulkan')

    def test_budget_caps_heavy_pictures(self):
        from transport import budget
        p=Pace()
        for _ in range(24*6):
            p.adapt(.019)
        self.assertEqual(p.q,78)
        limit=budget((816,480))
        self.assertEqual(limit,45*1024)
        self.assertEqual(budget((1024,600)),65*1024)
        p.fit(70*1024,limit)
        self.assertEqual(p.q,74)
        p.fit(50*1024,limit)
        self.assertEqual(p.q,72)
        p.fit(44*1024,limit)
        self.assertEqual(p.q,72)
        for _ in range(8):
            p.fit(20*1024,limit)
        self.assertEqual(p.q,74)
        for _ in range(100):
            p.fit(200*1024,limit)
        self.assertEqual(p.q,40)
        p.fit(200*1024,0)
        self.assertEqual(p.q,40)


if __name__=='__main__':
    unittest.main()
