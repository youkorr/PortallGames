"""Optional cover lookup for the selected game and its neighbours. No arbitrary URLs, filesystem writes or requests on
the input thread. Libretro names its covers after the whole official title, with regions and revisions: each console's
list of names is fetched once a month and searched here, so a file only has to carry the game's title.

python3 covers.py    which of the games in /roms have a cover, console by console"""
from difflib import SequenceMatcher, get_close_matches
import hashlib
from functools import lru_cache
import io
import json
from pathlib import Path
import queue
import re
import threading
import tempfile
import time
import unicodedata
from urllib.error import HTTPError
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
AGENT={'User-Agent':'PortallGames/1.0'}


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
        if game.platform=='ps3':
            return decode(ps3_file(game,'ICON0.PNG',MAX)) or decode(ps3_file(game,'PIC1.PNG',MAX))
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


# A game's title as words that compare: without tags, serial numbers, accents or articles, figures in Arabic numerals.
SERIAL=re.compile(r'(?<![A-Za-z0-9])(?:S[CLI][A-Z]{2}|[BN][CLP][A-Z]{2}|PBPX)[-_. ]?\d{3}[-_. ]?\d{2}(?!\d)',re.I)
NOISE=re.compile(r'\b(?:disc|disk|cd|dvd|track)[ _.-]*\d+\b|\b(?:pal|ntsc|multi[ _-]?\d*|proper|repack)\b',re.I)
TAGS=re.compile(r'\([^()]*\)|\[[^\[\]]*\]')
ROMAN=dict(ii='2',iii='3',iv='4',v='5',vi='6',vii='7',viii='8',ix='9',x='10',xi='11',xii='12',xiii='13',xiv='14',xv='15')
SMALL={'the','and','a','an'}
LONG=dict(gta='grand theft auto',mgs='metal gear solid',dbz='dragon ball z',nfs='need for speed',pes='pro evolution soccer',
          dmc='devil may cry',cod='call of duty',tmnt='teenage mutant ninja turtles',megaman='mega man')
REGIONS=dict(e='europe',f='france',u='usa',j='japan',w='world',g='germany',s='spain',i='italy',
             eur='europe',fra='france',fr='france',us='usa',jpn='japan',jp='japan')
# Not the box of the game itself, or not its first one.
OTHERS=re.compile(r'beta|proto|demo|sample|kiosk|taikenban|pirate|hack|unl\b|aftermarket|virtual console|switch|'
                  r'collection|program|promo|alt\b|disc [2-9]|disk [2-9]|\bmini\b|edition|channel|drive|\[(?:h|tr|t|p|b|u)\d?\b')


def words(title):
    text=unicodedata.normalize('NFKD',title).replace("'",'').replace('\u2019','').casefold()
    text=''.join(c for c in text if not unicodedata.combining(c))
    found=' '.join(LONG.get(w,ROMAN.get(w,w)) for w in re.findall(r'[^\W_]+',text)).split()
    return [w for w in found if w not in SMALL] or found


def figures(some):
    return sorted(re.findall(r'\d+',' '.join(some)))


def regions(tags):
    found=set()
    for tag in tags:
        for part in re.split(r'[,()\[\]]',tag.casefold()):
            part=part.strip()
            found.add(REGIONS.get(part,part))
    return found & {'europe','france','usa','japan','world','germany','spain','italy'}


class Index:
    """The cover names of one console, by title."""
    def __init__(self,names):
        self.names=set(names)
        self.titles={}                  # joined words: (words, [names])
        self.short={}                   # the part before ' - ': the titles that begin so
        for name in names:
            bare=TAGS.sub(' ',name)
            some=words(bare)
            key=''.join(some)
            if not key:
                continue
            self.titles.setdefault(key,(some,[]))[1].append(name)
            if ' - ' in bare:
                self.short.setdefault(''.join(words(bare.split(' - ')[0])),set()).add(key)

    def usual(self,key):
        """Sold in Europe or America, and not a hack, a demo or several games in one."""
        return any(not OTHERS.search(name.casefold()) and '+' not in name and '~' not in name and
                   regions(TAGS.findall(name))-{'japan'} for name in self.titles[key][1])

    def base(self,keys):
        """Of several longer titles, the one that all the others extend."""
        keys=[k for k in keys if self.usual(k)] or list(keys)
        first=min(keys,key=lambda k:(len(self.titles[k][0]),k),default=None)
        if first and all(set(self.titles[first][0])<=set(self.titles[k][0]) for k in keys):
            return first

    def key(self,title):
        """The one title of the list that this is, or None: no picture rather than another game's."""
        some=words(title)
        for tried in (some,some[:-1] if len(some)>1 and some[-1]=='1' else some):
            key=''.join(tried)
            if key in self.titles:
                return key
        some,count=tried,figures(tried)
        after=self.short.get(key,())
        found=self.base(after)
        if not found and after and count:
            # 'Metal Gear Solid 3' for its two editions: the number makes them one game.
            found=min(after,key=lambda k:(not self.usual(k),min(self.rank(n,set()) for n in self.titles[k][1])))
        if (not found or not self.usual(found)) and len(key)>4 and len(self.titles)>200:
            # Words left out: 'Castle of Illusion' for 'Castle of Illusion Starring Mickey Mouse'.
            wanted=set(some)
            longer=self.base([k for k,(others,_) in self.titles.items() if wanted<=set(others) and figures(others)==count])
            found=longer or found
        if not found and len(key)>4:
            # A letter or two apart, never a figure.
            near=[k for k in get_close_matches(key,[k for k in self.titles if abs(len(k)-len(key))<4 and k[0]==key[0]],3,.9)
                  if figures(self.titles[k][0])==count]
            if near and (len(near)==1 or SequenceMatcher(None,key,near[0]).ratio()>SequenceMatcher(None,key,near[1]).ratio()):
                found=near[0]
        return found

    def find(self,*titles):
        """Up to three names for a game, the best first. titles: the file's name, then what else it may be called."""
        for title in titles:
            if title in self.names:
                return [title]
        own=regions(TAGS.findall(titles[0]))
        for title in titles:
            bare=TAGS.sub(' ',title)
            plain=NOISE.sub(' ',SERIAL.sub(' ',bare))
            if not words(plain):            # 'BLES01807-[Grand Theft Auto V]'
                plain=SERIAL.sub(' ',title)
            for text in dict.fromkeys((bare,plain)):
                key=self.key(text) if text.strip(' ._-') else None
                if key:
                    return sorted(self.titles[key][1],key=lambda name:self.rank(name,own))[:3]
        return []

    def rank(self,name,own):
        tags=TAGS.findall(name)
        place=regions(tags)
        return (len(OTHERS.findall(' '.join(tags).casefold())),place=={'japan'} and 'japan' not in own,0 if own & place else 1 if own else 0,
                min([dict(europe=0,france=0,world=0,usa=1,japan=3).get(p,2) for p in place],default=2),len(tags),name)


class Lists:
    """The names of each console's covers, kept in the data folder for a month."""
    AGE=30*86400

    def __init__(self,folder):
        self.folder=folder
        self.ready={}
        self.later={}

    def fetch(self,repo):
        url='https://api.github.com/repos/libretro-thumbnails/'+repo+'/git/trees/master:Named_Boxarts'
        with build_opener(NoRedirect()).open(Request(url,headers=AGENT),timeout=20) as resp:
            tree=json.loads(resp.read(24*1024*1024))['tree']
        return [e['path'][:-4] for e in tree if e['path'].endswith('.png') and '\n' not in e['path']]

    def get(self,repo):
        """The list, or None when it cannot be had now: the caller then guesses a few names."""
        now=time.monotonic()
        if repo in self.ready and now<self.ready[repo][0]:
            return self.ready[repo][1]
        path=self.folder/(repo+'.names')
        names=None
        try:
            fresh=time.time()-path.stat().st_mtime<self.AGE
            names=path.read_text(encoding='utf-8').splitlines()
        except (OSError,ValueError):
            fresh=False
        if not (fresh and names) and now>=self.later.get(repo,0):
            try:
                names=self.fetch(repo)
                with tempfile.NamedTemporaryFile('w',encoding='utf-8',dir=self.folder,delete=False) as f:
                    f.write('\n'.join(names))
                Path(f.name).replace(path)
            except Exception as exc:
                self.later[repo]=now+3600
                print('Liste de jaquettes indisponible',repo,type(exc).__name__,getattr(exc,'code',''),flush=True)
        if not names:
            return None
        while len(self.ready)>2:
            self.ready.pop(next(iter(self.ready)))
        self.ready[repo]=now+3600,Index(names)
        return self.ready[repo][1]


def sfo_title(raw):
    """TITLE of a PARAM.SFO."""
    if raw[:4]!=b'\0PSF':
        return ''
    keys,data,count=(int.from_bytes(raw[i:i+4],'little') for i in (8,12,16))
    for i in range(20,20+16*min(count,64),16):
        name=keys+int.from_bytes(raw[i:i+2],'little')
        if raw[name:name+6]==b'TITLE\0':
            size,at=int.from_bytes(raw[i+4:i+8],'little'),data+int.from_bytes(raw[i+12:i+16],'little')
            return ' '.join(raw[at:at+min(size,256)].split(b'\0')[0].decode('utf-8','replace').split())
    return ''


def ps3_file(game,name,limit):
    """A file of the PS3_GAME folder of a disc image or of a copied disc."""
    if game.path.suffix.lower()=='.iso':
        with game.path.open('rb') as f:
            entry=iso_dir(f).get(b'PS3_GAME')
            return iso_bytes(f,iso_dir(f,entry).get(name.encode()),limit) if entry else b''
    if game.path.name.upper()!='EBOOT.BIN' or len(game.path.parents)<2:
        return b''
    path=game.path.parents[1]/name
    if path.is_symlink() or not path.is_file() or path.stat().st_size>limit:
        return b''
    return path.read_bytes()


def titles(game):
    if game.path.stem.upper()!='EBOOT':
        yield game.path.stem
    if game.title.upper()!='EBOOT':
        yield game.title
    if game.platform=='ps3':
        try:
            yield sfo_title(ps3_file(game,'PARAM.SFO',65536))
        except (OSError,ValueError):
            pass


def address(repo,name):
    return 'https://raw.githubusercontent.com/libretro-thumbnails/'+repo+'/master/Named_Boxarts/'+quote(name,safe='')+'.png'


def links(game,lists=None):
    repo=REPOS.get(game.platform)
    if not repo or game.uid=='@demo':
        return
    index=lists.get(repo) if lists else None
    if index:
        for name in index.find(*filter(None,titles(game))):
            yield address(repo,name)
        return
    stem=game.path.stem.replace('_',' ')
    for name in dict.fromkeys((game.path.stem,stem,game.title,game.title+' (Europe)',game.title+' (USA)')):
        if len(name)>200 or not name.strip():
            continue
        name=re.sub(r'[&*/:`<>?\\|"]','_',name)
        yield address(repo,name)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        return None


def fetch(client,url):
    with client.open(Request(url,headers=AGENT),timeout=8) as resp:
        return resp.read(MAX+1)


def download(game,lists=None):
    client=build_opener(NoRedirect())
    for url in dict.fromkeys(links(game,lists)):
        try:
            raw=fetch(client,url)
            if len(raw)<300 and raw.endswith(b'.png') and b'/' not in raw:
                # Two names for one picture: GitHub sends the other name.
                raw=fetch(client,url.rsplit('/',1)[0]+'/'+quote(raw.decode('utf-8'),safe=''))
            im=decode(raw)
            if im is not None:
                return im
        except HTTPError as exc:
            if exc.code!=404:
                raise
        except (Image.UnidentifiedImageError,UnicodeDecodeError):
            continue


class Covers:
    def __init__(self,data):
        self.folder=data/'covers'
        self.folder.mkdir(exist_ok=True)
        self.requests=queue.Queue(1)
        self.busy=set()
        self.misses={}
        self.lists=Lists(self.folder)
        self.rest=0
        self.generation=0
        self.enabled=False
        self.thread=None

    def path(self,game):
        key=hashlib.sha256((game.platform+'/'+game.uid).encode()).hexdigest()
        return self.folder/(key+'.jpg')

    def request_near(self,game,games):
        """The selected game's cover, then those of the games around it."""
        if not self.enabled or not game or self.busy or time.monotonic()<self.rest:
            return
        if self.request(game) or game not in games:
            return
        at=games.index(game)
        for step in range(1,9):
            for i in (at+step,at-step):
                if 0<=i<len(games) and self.request(games[i]):
                    return

    def request(self,game):
        """True when a search has started."""
        if not self.enabled or not game or game.uid=='@demo' or game in self.busy:
            return False
        if self.path(game).is_file() or self.misses.get(game,0)>time.monotonic():
            return False
        if any(game.path.with_suffix(ext).is_file() for ext in ('.png','.jpg','.jpeg','.JPG','.PNG')):
            return False
        if not self.thread:
            self.thread=threading.Thread(target=self.worker,daemon=True)
            self.thread.start()
        self.busy.add(game)
        try:
            self.requests.put_nowait(game)
            return True
        except queue.Full:
            self.busy.discard(game)
            return False

    def worker(self):
        while True:
            game=self.requests.get()
            try:
                if not self.enabled:
                    continue
                pic=download(game,self.lists)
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
                    if game not in self.misses:
                        print('Jaquette non trouvée •',game.platform,'•',game.title,flush=True)
                    self.misses[game]=time.monotonic()+3600
            except Exception as exc:
                if getattr(exc,'code',0) in (403,429):  # asked to slow down
                    self.rest=time.monotonic()+600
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


def report(roms,data):
    """Which games have a cover, without fetching a single one."""
    from library import scan
    covers=Covers(data)
    games={}
    for game in scan(roms):
        if game.uid!='@demo':
            games.setdefault(game.platform,[]).append(game)
    for platform,some in games.items():
        index=covers.lists.get(REPOS[platform]) if platform in REPOS else None
        rows=[]
        for game in some:
            found=index.find(*filter(None,titles(game))) if index else []
            if covers.local(game,0) is not None:
                rows.append(('déjà là',game,''))
            else:
                rows.append(('trouvée' if found else 'MANQUE',game,found[0] if found else ''))
        count={kind:sum(r[0]==kind for r in rows) for kind in ('déjà là','trouvée','MANQUE')}
        print(f"{platform} • {len(some)} jeux • {count['déjà là']} déjà là • {count['trouvée']} trouvées • "
              f"{count['MANQUE']} sans jaquette"+('' if index else ' • liste indisponible'))
        for kind,game,name in rows:
            if kind!='déjà là':
                print(f'   {kind} • {game.path.name if game.path.stem.upper()!="EBOOT" else game.title}'+(f' → {name}' if name else ''))


if __name__=='__main__':
    report(Path('/roms'),Path('/data'))
