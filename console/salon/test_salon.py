"""Small fixtures, no network or private game files."""
import io
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import Mock, patch
from PIL import Image, ImageDraw
from covers import Covers, Index, Lists, download, links, sfo_title
from salon import Session, profile
from retro import config, FINE, WIDE, TELEVISION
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
            fetch.assert_called_once_with(game,self.covers.lists)
            self.covers.request(game)
            self.assertEqual(self.covers.local(game,1).size,(60,88))
        Image.new('RGB',(33,77),'blue').save(rom.with_suffix('.png'))
        self.assertEqual(self.covers.local(game,2).size,(33,77))

    def test_cover_names(self):
        index=Index(['Sonic The Hedgehog 2 (World)','Sonic The Hedgehog 2 (World) (Rev A)','Sonic _ Knuckles (Europe)',
            'Sonic _ Knuckles + Sonic The Hedgehog 2 (World) (Rev A) (Lock-On)','Lion King, The (World)',
            'Legend of Zelda, The (USA)','Legend of Zelda, The - Redux (USA)','Zelda II - The Adventure of Link (Europe)',
            'Grand Theft Auto V (USA)','Tomb Raider Underworld (Europe)','God of War II (Europe) (En,Fr)',
            'God of War II (Japan)','Final Fantasy XIII (USA)','Dune (Japan) (Beta)','Dune (USA)','Dune (Europe)'])
        for asked,name in (('Sonic The Hedgehog 2','Sonic The Hedgehog 2 (World)'),('Sonic & Knuckles','Sonic _ Knuckles (Europe)'),
                ('The Lion King (E) [!]','Lion King, The (World)'),('lion_king','Lion King, The (World)'),
                ('Zelda 2','Zelda II - The Adventure of Link (Europe)'),('GTA V','Grand Theft Auto V (USA)'),
                ('BLES01807-[Grand Theft Auto V]','Grand Theft Auto V (USA)'),('Final Fantasy 13','Final Fantasy XIII (USA)'),
                ('SCES_542.06.God of War II','God of War II (Europe) (En,Fr)'),('God of War II (Japan)','God of War II (Japan)'),
                ('Dune (U)','Dune (USA)'),('Dune','Dune (Europe)'),
                ('Tomb Raider',None),('God of War III',None),('God of War',None),('Final Fantasy XII',None),('[!]',None)):
            self.assertEqual((index.find(asked) or [None])[0],name,asked)

    def test_cover_list(self):
        rom=self.root/'Lion King.md'
        rom.write_bytes(b'x')
        game=next(g for g in Shelf(self.root,self.data).all if g.path==rom)
        lists=Lists(self.covers.folder)
        with patch.object(lists,'fetch',side_effect=OSError) as fetch,patch('builtins.print'):
            self.assertIn('Lion%20King.png',next(links(game,lists)))    # no list: the old guesses
            next(links(game,lists))
            fetch.assert_called_once()                                  # and not asked again at once
        lists=Lists(self.covers.folder)
        with patch.object(lists,'fetch',return_value=['Lion King, The (World)']) as fetch:
            self.assertEqual(len(list(links(game,lists))),1)
            self.assertIn('Lion%20King%2C%20The%20%28World%29.png',next(links(game,lists)))
            self.assertIn('World',next(links(game,Lists(self.covers.folder))))
            fetch.assert_called_once()
        picture=io.BytesIO()
        Image.new('RGB',(60,88),'green').save(picture,'PNG')
        with patch('covers.fetch',side_effect=[b'Other name (USA).png',picture.getvalue()]) as fetch:
            self.assertEqual(download(game,lists).size,(60,88))
            self.assertTrue(fetch.call_args[0][1].endswith('/Named_Boxarts/Other%20name%20%28USA%29.png'))

    def test_ps3_icon(self):
        title=b'Un jeu\0'
        sfo=b'\0PSF\1\1\0\0'+b''.join(n.to_bytes(4,'little') for n in (36,42,1))
        sfo+=bytes((0,0,4,2))+b''.join(n.to_bytes(4,'little') for n in (len(title),len(title),0))+b'TITLE\0'+title
        self.assertEqual(sfo_title(sfo),'Un jeu')
        self.assertEqual(sfo_title(b'illisible'),'')
        folder=self.root/'ps3/Copie/PS3_GAME'
        (folder/'USRDIR').mkdir(parents=True)
        (folder/'USRDIR/EBOOT.BIN').write_bytes(b'x')
        (folder/'PARAM.SFO').write_bytes(sfo)
        Image.new('RGB',(320,176),'red').save(folder/'ICON0.PNG')
        game=next(g for g in Shelf(self.root,self.data).all if g.platform=='ps3')
        self.assertEqual(self.covers.local(game,0).size,(320,176))
        from covers import embedded, titles
        self.assertIn('Un jeu',list(titles(game)))
        (folder/'ICON0.PNG').write_bytes(b'illisible')
        embedded.cache_clear()
        self.assertIsNone(self.covers.local(game,1))
        disc=self.root/'ps3/Disque.iso'
        disc.write_bytes(disc_fixture().replace(b'PSP_GAME',b'PS3_GAME'))
        game=next(g for g in Shelf(self.root,self.data).all if g.path==disc)
        self.assertEqual(self.covers.local(game,0).size,(22,20))

    def test_covers_around(self):
        for i in range(6):
            (self.root/f'Cartouche {i}.nes').write_bytes(b'x')
        games=[g for g in Shelf(self.root,self.data).all if g.path.suffix=='.nes' and g.uid!='@demo']
        self.covers.enabled=True
        with patch('covers.download',return_value=None) as fetch,patch('builtins.print'):
            for _ in games:
                self.covers.request_near(games[2],games)
                self.covers.requests.join()
            self.assertEqual([c[0][0] for c in fetch.call_args_list],[games[i] for i in (2,3,1,4,0,5)])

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
        self.assertEqual(profile(check.cfg),'sharp')
        self.assertFalse(s.notice)
        s.action('option:2')
        check=Shelf(self.root,self.data)
        self.assertTrue(check.cfg['small'])
        self.assertTrue(s.notice)
        self.assertFalse(check.cfg.get('audio'))
        self.assertFalse(check.cfg.get('online'))
        self.assertEqual(check.favorites,{'jeu.iso'})

    def test_profiles(self):
        """Smooth, Native, Sharp, both ways. Sharp draws PSP games finer, on the panel's own size only."""
        (self.root/'psp').mkdir()
        (self.root/'psp/Essai.iso').write_bytes(b'x')
        lib=Shelf(self.root,self.data)
        panel=(1024,600)
        for size,expect in ((panel,True),((816,480),False)):
            lib.cfg.update(small=False,sharp=False)
            s=Session(size,lib,Mock(),panel,self.covers)
            s.action('settings')
            s.option=2
            seen=[]
            for event in ('right','right','right','left','left','left'):
                s.action(event)
                seen.append(profile(lib.cfg))
            self.assertEqual(seen,['sharp','fast','native','fast','sharp','native'])
            s.action('left')
            s.action('left')
            self.assertEqual(profile(lib.cfg),'sharp')
            s.view.panel(ImageDraw.Draw(Image.new('RGB',s.view.canvas)),lib,s)
            s.pending=lib.all[0]
            with patch('salon.select_core',lambda g,*a:(g,None)), patch('app.Session.launch'):
                s.launch()
            self.assertIs(s.retro.sharp,expect)

    def test_fine_picture(self):
        options=FINE['ppsspp']
        game=Mock(platform='psp',engine='')
        plain,fine=config(self.data,game),config(self.data,game,options,self.data)
        self.assertIn('video_smooth = "false"',plain)
        self.assertNotIn('core_options_path',plain)
        self.assertIn('video_smooth = "true"',fine)
        self.assertIn('core_options_path',fine)
        self.assertEqual((self.data/'core-options.cfg').read_text(),'ppsspp_internal_resolution = "1920x1088"\n')

    def test_wide_picture(self):
        game=Mock(platform='ps2',engine='')
        self.assertIn('video_force_aspect = "true"',config(self.data,game))
        wide=config(self.data,game,WIDE['pcsx2'],self.data,True)
        self.assertIn('aspect_ratio_index = "24"',wide)
        self.assertEqual((self.data/'core-options.cfg').read_text(),'pcsx2_widescreen_hint = "enabled (16:9)"\n')
        self.assertFalse(TELEVISION & {'gb','gbc','gba','nds','3ds','psp','gamegear','lynx','mame','ps3','wiiu'})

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
        p.plain=True                    # the rule of before, one step at a time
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
        self.assertEqual(p.q,18)
        p.fit(200*1024,0)
        self.assertEqual(p.q,18)

    def test_each_picture_gives_the_next_one_its_quality(self):
        from transport import GROWTH,WEIGHS
        limit=60*1024
        def play(p,dense,count=40,rate=60):
            """A scene so many times as heavy as the one the table was made with. Returns the weights."""
            out=[]
            for _ in range(count):
                out.append(dense*1024*WEIGHS[p.q-GROWTH[0][0]])
                p.fit(out[-1],limit,rate)
            return out
        self.assertEqual([round(WEIGHS[q-GROWTH[0][0]]) for q,_ in GROWTH],[w for _,w in GROWTH])
        self.assertEqual(sorted(WEIGHS),WEIGHS)
        p=Pace()
        p.top=78
        # A light scene has the best quality; when a heavy one comes, only its first picture is too heavy.
        self.assertLess(max(play(p,.5)),limit)
        self.assertEqual((p.q,p.tight),(78,False))
        cut=play(p,1.4)
        self.assertGreater(cut[0],limit*1.5)
        self.assertLess(max(cut[1:]),limit*1.04)
        self.assertGreater(min(cut[1:]),limit*.9)
        self.assertTrue(p.tight)
        # The way back takes a few pictures, and ends near the limit, not above.
        back=play(p,1.0)
        self.assertLess(max(back),limit*1.04)
        self.assertGreater(min(back[12:]),limit*.9)
        # Nothing is lighter than the floor's.
        play(p,9)
        self.assertEqual(p.q,18)
        # Would this scene go through at such a quality, so many pictures a second?
        play(p,1.0)
        self.assertTrue(p.holds(60,60))
        self.assertFalse(p.holds(76,60))
        self.assertTrue(Pace().holds(76,60))        # nobody knows yet

    def test_weight_follows_the_wifi(self):
        from transport import budget,EARLIER,SHARE
        limit=budget((1024,600))
        def play(p,speed,count=400,silence=0,rate=60,sound=True,plain=False,dense=1,part=SHARE):
            """Pictures of 1 Kio a point of quality, over a Wi-Fi of so many bytes a second."""
            p.plain,p.part=plain,part
            for n in range(count):
                length=p.q*1024*dense
                p.fit(length,limit,rate)
                p.received(length,1e6*length/speed+(100000 if silence and n%silence==0 else 0),sound)
            return p
        # Room for all: nothing changes, and a silence of the radio now and then is not a slow Wi-Fi.
        for p in play(Pace(),8e6,dense=.7),play(Pace(),8e6,silence=12,dense=.7):
            self.assertEqual((p.q,p.share,p.tight),(68,1.0,False))
        # 20 Mbit/s: sixty a second still go through, with room for the sound; then the quality comes back.
        p=play(Pace(),2.5e6)
        self.assertLess(p.q*1024*60,2.5e6*.9)
        self.assertGreaterEqual(p.q,25)
        self.assertTrue(p.tight)
        # It takes a second to get there when a game starts, and nothing after a pause.
        self.assertLess(play(Pace(),2.5e6,count=30).q*1024*60,2.5e6*.9)
        self.assertEqual((Pace(p).q,Pace(p).share),(p.q,p.share))
        self.assertGreater(play(p,8e6,count=900).q*1024,limit*.84)
        self.assertGreater(p.share,.99)
        # However slow, a picture keeps a share worth looking at; an app that gives no times keeps the budget.
        self.assertEqual(play(Pace(),2e5).limit,int(limit*.3))
        p=Pace()
        p.fit(60*1024,limit)
        self.assertEqual(p.limit,limit)
        # A game of 30 pictures a second leaves room for heavier ones, up to twice the budget, and no more than the Wi-Fi carries.
        p=play(Pace(),4e6,rate=30,dense=1.5)
        self.assertGreater(p.limit,limit*1.4)
        self.assertLess(p.limit*30,4e6*.81)
        self.assertGreater(p.q*1.5*1024,limit*1.3)
        self.assertEqual(play(Pace(),4e7,rate=30).limit,limit*2)
        # Without sound its share is theirs.
        self.assertGreater(play(Pace(),4e6,rate=30,sound=False).limit,p.limit+4096)
        # The earlier reserve, for a comparison: a quarter more for each picture now.
        part,rate=EARLIER['reserve']
        self.assertAlmostEqual(p.limit/play(Pace(),4e6,rate=rate,dense=1.5,part=part).limit,1.25,delta=.03)
        # The game goes to 60: the next picture's limit already says so. A slow Wi-Fi keeps its share worth looking at.
        p.fit(1024,limit)
        self.assertLess(p.limit*60,4e6*.81)
        self.assertEqual(play(play(Pace(),2e5,rate=30),2e5,count=1).limit,int(limit*.3))
        # The pictures of before, and an app that gives no times, never weigh more than the budget.
        self.assertEqual(play(Pace(),4e7,rate=40,plain=True).limit,limit)
        p=Pace()
        p.fit(60*1024,limit,30)
        self.assertEqual(p.limit,limit)
        # Longer on their way because they are heavier: no reason to lower the best quality.
        p=play(Pace(),4e6,rate=30)
        for _ in range(24*6):
            p.adapt(.040)
        self.assertEqual(p.top,78)


if __name__=='__main__':
    unittest.main()
