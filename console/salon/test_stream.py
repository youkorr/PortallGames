"""Exercise the actual RetroArch child, the menu and the PG2 transport with a local P4 stand-in."""
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import io
import socket
import struct
import tempfile
import time
from unittest.mock import patch
from PIL import Image,ImageChops
import app
import retro
from covers import Covers
from shelf import Shelf
from transport import render_size


def exercise(panel,small,timed,audio,window=False,turn=None):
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
        upright=0
        def frame():
            nonlocal pcm,measured,upright
            while True:
                _,kind,cmd,x,y,w,h,packed=struct.unpack('<HBBHHHHI',app.read(screen,16))
                if kind==255:
                    if cmd==0xe4:
                        assert (x,y) in ((0x4750,0x134),(0x4750,0x235),(0x4750,0x336),(0x4750,0x437)),(hex(x),hex(y))
                        if (x,y)==(0x4750,0x235) and window:
                            screen.sendall(b'W')
                        if (x,y)==(0x4750,0x437) and turn:
                            screen.sendall(b'O'+bytes([turn]))
                    continue
                payload=app.read(screen,packed>>10)
                if kind==16:
                    assert audio and (w,h)==(2,48000) and len(payload)==3840
                    pcm+=1
                    continue
                im=Image.open(io.BytesIO(payload)).convert('RGB')
                if turn and (w,h)==size[::-1]:
                    # Turned back, as the player sees it.
                    assert im.size==(w,h)
                    im=im.transpose({1:Image.Transpose.ROTATE_270,3:Image.Transpose.ROTATE_90}[turn])
                    w,h=im.size
                    upright+=1
                assert (kind,x,y,w,h)==(3,0,0,*size)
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
                while turn and not upright:      # the one sent before our answer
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
        assert not turn or upright>20,upright
        print('OK • Comète, pause, reprise, retour',panel,size,'M',measured,'PCM',pcm,
              '• deux images' if window else '',f'• {upright} images droites' if turn else '',flush=True)


def sharp():
    """The Sharp profile with the real RetroArch. Comète stands for a PSP game: its core is asked for square pixels,
    so the picture is narrower than usual when the option has reached the core, and centred either way."""
    from library import APP, Game
    from sound import SoundRetro
    game=Game('@demo',APP/'Comete.nes','nes','Comète')
    widths=[]
    with tempfile.TemporaryDirectory() as tmp, patch.dict(retro.FINE,nestopia={'nestopia_aspect':'uncorrected'}):
        child=SoundRetro(Path(tmp),(1024,600))
        try:
            for fine,full in ((True,False),(False,False),(False,True)):
                child.sharp,child.wide=fine,full
                child.start(game)
                stop=time.monotonic()+9
                last=None
                while True:
                    time.sleep(.4)
                    box=child.frame().convert('L').point(lambda n:255*(n>12)).getbbox()
                    # Twice the same: the core's first pictures are over.
                    if box and box==last and box[3]-box[1]>590 and abs(box[0]+box[2]-1024)<=8:
                        break
                    last=box
                    assert time.monotonic()<stop,(fine,box)
                widths.append(box[2]-box[0])
                child.stop()
        finally:
            child.close()
    assert widths[0]<widths[1]-40 and widths[1]<900 and widths[2]>1000,widths
    print('OK • Netteté reçue par le cœur, image centrée, plein écran',widths,flush=True)


def check():
    exercise((1024,600),False,False,False)
    exercise((1280,720),True,True,True,True)
    exercise((1280,720),False,True,True,True,turn=1)
    sharp()
    print('Autotest catalogue 4 OK',flush=True)
