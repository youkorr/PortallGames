"""Optional per-selection cover lookup. No arbitrary URLs, filesystem writes or requests on the input thread."""
import hashlib
from functools import lru_cache
import io
from pathlib import Path
import queue
import re
import threading
import tempfile
import time
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, Request

from PIL import Image, ImageOps
from shelf import iso_dir, iso_bytes

REPOS = dict(psp='Sony_-_PlayStation_Portable', psx='Sony_-_PlayStation',
    psvita='Sony_-_PlayStation_Vita',
    ps2='Sony_-_PlayStation_2', ps3='Sony_-_PlayStation_3',
    nes='Nintendo_-_Nintendo_Entertainment_System', snes='Nintendo_-_Super_Nintendo_Entertainment_System',
    gb='Nintendo_-_Game_Boy', gbc='Nintendo_-_Game_Boy_Color', gba='Nintendo_-_Game_Boy_Advance',
    nds='Nintendo_-_Nintendo_DS', n64='Nintendo_-_Nintendo_64', wii='Nintendo_-_Wii',
    wiiu='Nintendo_-_Wii_U', gamecube='Nintendo_-_GameCube', megadrive='Sega_-_Mega_Drive_-_Genesis',
    mastersystem='Sega_-_Master_System_-_Mark_III', megacd='Sega_-_Mega-CD_-_Sega_CD',
    saturn='Sega_-_Saturn', dreamcast='Sega_-_Dreamcast', gamegear='Sega_-_Game_Gear',
    sg1000='Sega_-_SG-1000', xbox='Microsoft_-_Xbox', xbox360='Microsoft_-_Xbox_360',
    mame='MAME', fbneo='FBNeo_-_Arcade_Games', neogeo='SNK_-_Neo_Geo')
REPOS['3ds']='Nintendo_-_Nintendo_3DS'
MAX=5*1024*1024


def decode(raw):
    if not raw or len(raw)>MAX:
        return None
    with Image.open(io.BytesIO(raw),formats=('PNG','JPEG')) as src:
        if src.width*src.height > 8_000_000 or max(src.size)>16*min(src.size):
            return None
        src.thumbnail((700,700))
        return ImageOps.exif_transpose(src).convert('RGB')


def read_image(path):
    if not path.is_symlink() and path.is_file() and path.stat().st_size<=MAX:
        with path.open('rb') as f:
            return decode(f.read(MAX+1))


@lru_cache(maxsize=24)
def embedded(game,mtime):
    with game.path.open('rb') as f:
        if game.platform=='psp' and game.path.suffix.lower()=='.iso':
            entry=iso_dir(f).get(b'PSP_GAME')
            if entry:
                assets=iso_dir(f,entry)
                for key in (b'PIC1.PNG', b'ICON0.PNG'):
                    image=decode(iso_bytes(f,assets.get(key),MAX))
                    if image is not None:
                        return image
        if game.platform=='nds':
            f.seek(0x68)
            off=int.from_bytes(f.read(4),'little')
            if off < 0x200:
                return
            f.seek(off+32)
            tiles=f.read(512)
            pal=f.read(32)
            if len(pal)!=32 or not any(tiles):
                return
            colors=[tuple((v>>s & 31)*255//31 for s in (0,5,10))
                    for v in (int.from_bytes(pal[i:i+2],'little') for i in range(0,32,2))]
            colors[0]=(21,32,49)
            im=Image.new('RGB',(32,32))
            for i,b in enumerate(tiles):
                x=(i//32%4)*8+i%4*2
                y=i//128*8+(i//4)%8
                im.putpixel((x,y),colors[b&15])
                im.putpixel((x+1,y),colors[b>>4])
            return im.resize((320,320),Image.Resampling.NEAREST)


def links(game):
    repo=REPOS.get(game.platform)
    if not repo or game.uid=='@demo':
        return
    stem=game.path.stem.replace('_',' ')
    for name in dict.fromkeys((game.path.stem,stem,game.title,game.title+' (Europe)',game.title+' (USA)')):
        if len(name)>200 or not name.strip():
            continue
        name=re.sub(r'[&*/:`<>?\\|"]','_',name)
        yield 'https://raw.githubusercontent.com/libretro-thumbnails/'+repo+'/master/Named_Boxarts/'+quote(name,safe='')+'.png'


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        return None


def download(game):
    from urllib.error import HTTPError
    client=build_opener(NoRedirect())
    for url in dict.fromkeys(links(game)):
        try:
            with client.open(Request(url,headers={'User-Agent':'PortallGames/1.0'}),timeout=4) as resp:
                im=decode(resp.read(MAX+1))
                if im is not None:
                    return im
        except HTTPError as exc:
            if exc.code!=404:
                raise


class Covers:
    def __init__(self,data):
        self.folder=data/'covers'
        self.folder.mkdir(exist_ok=True)
        self.requests=queue.Queue(1)
        self.busy=set()
        self.misses={}
        self.generation=0
        self.enabled=False
        self.thread=None

    def path(self,game):
        key=hashlib.sha256((game.platform+'/'+game.uid).encode()).hexdigest()
        return self.folder/(key+'.jpg')

    def request(self,game):
        if not self.enabled or not game or game.uid=='@demo' or game in self.busy:
            return
        if self.path(game).is_file() or self.misses.get(game,0)>time.monotonic():
            return
        if any(game.path.with_suffix(ext).is_file() for ext in ('.png','.jpg','.jpeg','.JPG','.PNG')):
            return
        if not self.thread:
            self.thread=threading.Thread(target=self.worker,daemon=True)
            self.thread.start()
        self.busy.add(game)
        try:
            self.requests.put_nowait(game)
        except queue.Full:
            self.busy.discard(game)

    def worker(self):
        while True:
            game=self.requests.get()
            try:
                if not self.enabled:
                    continue
                pic=download(game)
                if pic and self.enabled:
                    target=self.path(game)
                    with tempfile.NamedTemporaryFile(dir=self.folder,delete=False) as f:
                        tmp=Path(f.name)
                        try:
                            pic.save(f,'JPEG',quality=90)
                            f.flush()
                            tmp.replace(target)
                        finally:
                            tmp.unlink(missing_ok=True)
                    self.generation+=1
                else:
                    self.misses[game]=time.monotonic()+3600
            except Exception as exc:
                self.misses[game]=time.monotonic()+300
                print('Jaquette indisponible',type(exc).__name__,flush=True)
            finally:
                self.busy.discard(game)
                self.requests.task_done()

    @lru_cache(maxsize=24)
    def local(self,game,generation):
        if game.uid=='@demo':
            return
        for path in [game.path.with_suffix(ext) for ext in ('.jpg','.jpeg','.png','.JPG','.PNG')] + [self.path(game)]:
            try:
                image=read_image(path)
                if image is not None:
                    return image
            except (OSError,ValueError,SyntaxError,Image.DecompressionBombError):
                continue
        try:
            return embedded(game,game.path.stat().st_mtime_ns)
        except (OSError,ValueError,SyntaxError,Image.DecompressionBombError):
            return None
