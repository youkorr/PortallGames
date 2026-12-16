"""QEMU with -name guest=Portall-Lite -vnc 127.0.0.1:96. Run after menu appears."""
import os, threading, time, io, struct, socket, sys
from pathlib import Path
os.environ['PANEL_MODE']='waveshare'
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'server'))
from bridge import session, exact, Image
def worker(addr):
    with socket.create_connection(('127.0.0.1',5996)) as v, socket.create_connection(addr) as p:
        session(v,p)
def frame():
    t,_,_,_,w,h,k=struct.unpack('<2xBBHHHHI',exact(client,16))
    assert t==3 and (w,h)==(1024,600)
    im=Image.open(io.BytesIO(exact(client,k>>10)))
    im.load()
    client.sendall(b'R')
    return im
def key(bit,duration=.22):
    client.sendall(b'G'+struct.pack('<I',1<<bit))
    time.sleep(duration)
    client.sendall(b'G'+bytes(4))
def wait(name,predicate):
    end=time.monotonic()+22
    while time.monotonic()<end:
        im=frame()
        if predicate(im):
            im.save(name+'.png')
            print(name,flush=True)
            return im
    im.save('timeout.png')
    raise TimeoutError(name)
def ship(im):
    x=[i for i in range(1024) if im.getpixel((i,535))[1]>140]
    return sum(x)/len(x) if x else -1
with socket.create_server(('127.0.0.1',0)) as server:
    threading.Thread(target=worker,args=(server.getsockname(),),daemon=True).start()
    client,_=server.accept()
    client.settimeout(8)
    client.sendall(b'S\1C\20A0\0')
    frame()
    key(17)
    key(0)
    time.sleep(.5)
    key(0)
    wait('playing',lambda im:ship(im)>300)
    key(18,.7)
    wait('left',lambda im:0<ship(im)<300)
    key(19,1.3)
    wait('right',lambda im:ship(im)>600)
    key(1)
    wait('back',lambda im:im.getpixel((200,85))[1]>70 and im.getpixel((500,300))[2]<90)
