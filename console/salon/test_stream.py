"""Exercise the actual RetroArch child, the menu and the PG2 transport with a local P4 stand-in."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
from queue import Queue
import socket
import struct
import tempfile
import time
from unittest.mock import patch
from PIL import Image,ImageChops
import app
import transport
from covers import Covers
from shelf import Shelf
from transport import render_size


def exercise(panel,small,timed,audio,window=False):
    from salon import serve
    size=render_size(panel,small)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
        data=Path(tmp)
        app.DATA=data
        games=Shelf(data/'empty',data)
        games.cfg.update(small=small,audio=audio)
        server,screen=socket.socketpair()
        def run():
            with server:
                try:
                    serve(server,games,Covers(data))
                except EOFError:
                    pass
        future=pool.submit(run)
        pcm=0
        measured=0
        def frame():
            nonlocal pcm,measured
            while True:
                _,kind,cmd,x,y,w,h,packed=struct.unpack('<HBBHHHHI',app.read(screen,16))
                if kind==255:
                    if cmd==0xe4:
                        assert (x,y) in ((0x4750,0x134),(0x4750,0x235),(0x4750,0x336))
                        if (x,y)==(0x4750,0x235) and window:
                            screen.sendall(b'W')
                    continue
                payload=app.read(screen,packed>>10)
                if kind==16:
                    assert audio and (w,h)==(2,48000) and len(payload)==3840
                    pcm+=1
                    continue
                assert (kind,x,y,w,h)==(3,0,0,*size)
                im=Image.open(io.BytesIO(payload)).convert('RGB')
                assert im.size==size
                if cmd==209 and timed:
                    screen.sendall(struct.pack('<cH5I',b'M',packed&1023,500,40,1200,0,80))
                    measured+=1
                else:
                    screen.sendall(b'R')
                return im

        def key(mask):
            for value in (mask,0):
                state=struct.pack('<I4h2H',value,*app.ZERO)
                if timed:
                    screen.sendall(b'K'+bytes([15])+b''.join(
                        struct.pack('<HH',123,i+1)+(state if i==0 else bytes(16))
                        for i in range(4)))
                else:
                    screen.sendall(b'J'+state)
        def until(test):
            stop=time.monotonic()+9
            while time.monotonic()<stop:
                im=frame()
                if test(im):
                    return
            raise TimeoutError('Écran attendu absent')
        def paused(im):
            r,g,b=im.getpixel((size[0]*332//1024,size[1]*275//600))
            return g>198 and b>180 and r<140
        with screen:
            screen.settimeout(10)
            screen.sendall(struct.pack('<3sHH',b'PG2',*panel))
            try:
                menu=frame()
                key(1)
                frame()
                t=time.monotonic()
                while time.monotonic()-t<7.7:
                    game=frame()
                assert games.recent==['@demo']
                assert game.getpixel((size[0]//2,size[1]//2))!=(0,0,0)
                assert ImageChops.difference(menu,game).getbbox()
                assert (pcm>0)==audio and (measured>0)==timed
                key(app.BOTH)
                until(paused)
                def tap(x,y):
                    screen.sendall(struct.pack('<cBBHH',b'T',1,1,x*size[0]//1024,y*size[1]//600)+b'T\x00')
                tap(502,266)
                until(lambda im:not paused(im))
                tap(969,31)
                until(paused)
                tap(502,350)
                until(lambda im:not ImageChops.difference(menu,im).getbbox())
            except EOFError:
                future.result()
                raise
        future.result(timeout=8)
        print('OK • Comète, pause, reprise, retour',panel,size,'M',measured,'PCM',pcm,
              '• deux images' if window else '',flush=True)


def original():
    """A game sent at its console's own size: real RetroArch, three connections. Comète stands for a PSP game."""
    from salon import serve
    panel=(1024,600)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool, \
            patch.dict('os.environ',PORTALL_ORIGINAL='1'), patch.dict(transport.ORIGINAL,nes=(480,272)):
        data=Path(tmp)
        app.DATA=data
        games=Shelf(data/'empty',data)
        links=Queue()
        def run():
            before=None
            for _ in range(3):
                server,screen=socket.socketpair()
                links.put(screen)
                with server:
                    try:
                        before=serve(server,games,Covers(data),before)
                    except (EOFError,ConnectionError):
                        return
        future=pool.submit(run)
        sizes=[]
        seen=0
        for turn in range(3):
            screen=links.get(timeout=12)
            screen.settimeout(10)
            with screen:
                screen.sendall(struct.pack('<3sHH',b'PG2',*panel))
                start=time.monotonic()
                asked=False
                pictures=0
                def key(mask):
                    for value in (mask,0):
                        screen.sendall(b'J'+struct.pack('<I4h2H',value,*app.ZERO))
                try:
                    while turn<2 or not pictures:
                        _,kind,_,_,_,w,h,packed=struct.unpack('<HBBHHHHI',app.read(screen,16))
                        if kind==255:
                            continue
                        im=Image.open(io.BytesIO(app.read(screen,packed>>10))).convert('RGB')
                        assert im.size==(w,h)
                        if not pictures:
                            sizes.append((w,h))
                        pictures+=1
                        screen.sendall(b'R')
                        if turn==0 and not asked:
                            asked=True
                            key(1)
                        if turn==1 and time.monotonic()-start>4 and not asked:
                            asked=True
                            # Two lines for the panel's shape, black; the game between them.
                            assert max(im.getpixel((240,1)))<24
                            assert len(im.crop((112,20,368,260)).getcolors(1<<17))>1
                            seen=pictures
                            for mask in (app.BOTH,1<<17,1):
                                key(mask)
                except (EOFError,ConnectionError):
                    assert turn<2 and asked
        future.result(timeout=8)
        assert sizes==[panel,(480,280),panel] and seen>10,(sizes,seen)
        print('OK • Comète à la taille de sa console, puis retour au menu',sizes,'images',seen,flush=True)


def check():
    exercise((1024,600),False,False,False)
    exercise((1280,720),True,True,True,True)
    original()
    print('Autotest catalogue 4 OK',flush=True)
