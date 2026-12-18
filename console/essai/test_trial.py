"""Integration tests in the Preview 2 image with a real RetroArch process."""
from concurrent.futures import ThreadPoolExecutor
import io
import os
from pathlib import Path
import socket
import struct
import tempfile
import time

from PIL import Image, ImageChops
import app
from library import Library
import trial


def checks():
    packet = Path(__file__).with_name('ack.bin').read_bytes()
    assert packet[:1] == b'M'
    assert trial.detail(packet[1:],2047) == [.04, .026, 1, 3.15, .1]
    try:
        trial.detail(packet[1:],1022)
        raise AssertionError('wrong serial accepted')
    except ValueError:
        pass
    assert trial.render_size((1280,720),'fluide') == (1024,576)
    assert trial.render_size((928,608),'fluide') == (928,608)
    assert trial.render_size((1024,600),'natif') == (1024,600)
    assert trial.render_size((1024,600),'fluide') == (816,480)


def smoke(size, timed):
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
        app.DATA = Path(tmp)
        lib = Library(Path('/empty'),app.DATA)
        def run():
            with server:
                try:
                    trial.serve(server,lib)
                except EOFError:
                    pass
        server,panel = socket.socketpair()
        with panel:
            future = pool.submit(run)
            panel.settimeout(8)
            def receive():
                while True:
                    _,kind,cmd,x,y,w,h,packed = struct.unpack("<HBBHHHHI",app.read(panel,16))
                    if kind==255:
                        continue
                    assert (kind,x,y,w,h)==(3,0,0,*size)
                    im = Image.open(io.BytesIO(app.read(panel,packed>>10))).convert("RGB")
                    assert im.size==size
                    assert cmd in (0,209)
                    if cmd==209 and timed:
                        panel.sendall(struct.pack('<cH5I',b'M',packed&1023,80,12,30,1,10))
                    else:
                        panel.sendall(b'R')
                    return im
            def pad(mask):
                for val in (mask,0):
                    panel.sendall(struct.pack("<cI4h2H",b"J",val,*app.ZERO))
            def touch(x,y):
                panel.sendall(struct.pack("<cBBHH",b"T",1,1,x*size[0]//1024,y*size[1]//600)+b"T\x00")
            def until(test):
                end=time.monotonic()+9
                while time.monotonic()<end:
                    im=receive()
                    if test(im):
                        return im
                raise RuntimeError("Écran attendu absent")
            panel.sendall(struct.pack("<3sHH",b"PG2",1024,600))
            menu=receive()
            pad(1)
            receive()
            t0=time.monotonic()
            while time.monotonic()-t0<4:
                playing = receive()
            assert lib.recent and lib.recent[0]==lib.current.uid
            assert playing.getpixel((size[0]//2,size[1]//2)) != (0,0,0)
            assert ImageChops.difference(menu,playing).getbbox()
            pad(app.BOTH)
            def cyan(im, y):
                r,g,b=im.getpixel((size[0]*332//1024,size[1]*y//600))
                return g>198 and b>180 and r<140
            until(lambda im:cyan(im,275))
            touch(502,266)
            until(lambda im:not cyan(im,275))
            touch(962,31)
            until(lambda im:cyan(im,275))
            pad(1<<17)
            until(lambda im:cyan(im,350))
            pad(1)
            returned = until(lambda im: not ImageChops.difference(menu,im).getbbox())
            assert not ImageChops.difference(menu,returned).getbbox(), "Retour bibliothèque"
        future.result(timeout=8)
        print("OK • Menu →", lib.current.title, "→ pause → reprise → sortie → menu",size)


if __name__ == '__main__':
    checks()
    Path('/tmp/.X11-unix').mkdir(exist_ok=True)
    Path(os.environ['HOME']).mkdir(exist_ok=True)
    Path(os.environ['XDG_RUNTIME_DIR']).mkdir(mode=0o700,exist_ok=True)
    os.environ['PG_PROFILE']='natif'
    smoke((1024,600),False)
    os.environ['PG_PROFILE']='fluide'
    smoke((816,480),True)
