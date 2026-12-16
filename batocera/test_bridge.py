# Generate key.raw with Python: open("key.raw","wb").write(bytes.fromhex("b80300cd10b8500ecd1031c0cd16b40ecd10ebf6").ljust(510,bytes(1))+bytes.fromhex("55aa"))
"""Start QEMU with -name Portall-Batocera -vnc 127.0.0.1:97 and key.raw."""
from bridge import *
import threading

def worker():
    with socket.create_connection(('127.0.0.1',int(os.getenv('QEMU_PORT','5997')))) as v, socket.create_connection(addr) as p:
        try: session(v,p)
        except EOFError: pass

display=None
def read():
    global display
    typ,_,x,y,w,h,k=struct.unpack('<2xBBHHHHI',exact(s,16))
    assert typ==3 and x+w<=WIDTH and y+h<=HEIGHT
    frame=Image.open(io.BytesIO(exact(s,k>>10)))
    frame.load()
    s.sendall(b'R')
    assert frame.size==(w,h)
    if (w,h)==(WIDTH,HEIGHT):
        display=frame
    else:
        assert DELTA and display is not None
        print("partial",x,y,w,h)
        display.paste(frame,(x,y))
    return display.copy()

with socket.create_server(('127.0.0.1',0)) as srv:
    addr=srv.getsockname()
    srv.settimeout(4)
    t=threading.Thread(target=worker,daemon=True)
    t.start()
    with srv.accept()[0] as s:
        s.settimeout(8)
        s.sendall(b'S\1C\20A0\0')
        img=read()
        for i in range(5):
            if img.crop((0,0,640,315)).getextrema()[0][1]>150: break
            img=read()
        if NATIVE:
            s.sendall(b'T\1\0'+struct.pack('<HH',1000,30)+b'T\0')
            for _ in range(6):
                img=read()
                if img.getpixel((970,580))[2]>100: break
            else: raise AssertionError('No bar')
        before=img.crop((0,0,640,60))
        assert before.getextrema()[0][1]>150
        s.sendall(b'T\1\0'+struct.pack('<HH',WIDTH-30,HEIGHT-22)+b'T\0')
        for _ in range(6):
            if read().getpixel((WIDTH-35,HEIGHT-10))[1]>105: break
        else: raise AssertionError('No mode switch')
        for _ in range(3):
            s.sendall(b'G\1\0\0\0')
            time.sleep(.09)
            s.sendall(b'G\0\0\0\0')
            time.sleep(.09)
        for _ in range(5):
            after=read().crop((0,0,640,60))
            if sum(v>80 for v in after.getchannel(0).tobytes())>sum(v>80 for v in before.getchannel(0).tobytes())+10: break
        else: raise AssertionError('No keyboard echo')
        print('QEMU video + touch mode + keyboard echo OK')
    t.join(2)
