"""Test the PG2 transport through a real RetroArch process, no physical panel required."""
from concurrent.futures import ThreadPoolExecutor
import io
from pathlib import Path
import socket
import struct
import tempfile
import time

from PIL import Image, ImageChops
import app
from library import Library


def smoke(size, roms):
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(1) as pool:
        app.DATA = Path(tmp)
        lib = Library(roms,app.DATA)
        def run():
            with server:
                try:
                    app.serve(server,lib)
                except EOFError:
                    pass
        server,panel = socket.socketpair()
        with panel:
            future = pool.submit(run)
            panel.settimeout(8)
            def receive():
                while True:
                    _,kind,_,x,y,w,h,packed = struct.unpack("<HBBHHHHI",app.read(panel,16))
                    if kind==255:
                        continue
                    assert (kind,x,y,w,h)==(3,0,0,*size)
                    im = Image.open(io.BytesIO(app.read(panel,packed>>10))).convert("RGB")
                    assert im.size==size
                    panel.sendall(b"R")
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
            panel.sendall(struct.pack("<3sHH",b"PG2",*size))
            menu=receive()
            pad(1)
            receive()
            t0=time.monotonic()
            while time.monotonic()-t0<2.6:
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
            returned = receive()
            assert not ImageChops.difference(menu,returned).getbbox(), "Retour bibliothèque"
        future.result(timeout=8)
        print("OK • Menu →", lib.current.title, "→ pause → reprise → sortie → menu",size)


if __name__ == "__main__":
    import sys
    smoke((1024,600),Path(sys.argv[1]) if len(sys.argv)>1 else Path("/empty"))
