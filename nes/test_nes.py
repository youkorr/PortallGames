import os,subprocess,sys,socket,struct,io
from server import exact
from PIL import Image
with socket.create_server(('127.0.0.1',5010)) as srv:
    srv.settimeout(8)
    proc=subprocess.Popen([sys.executable,'nes.py'],env=dict(os.environ,PANEL='127.0.0.1'))
    try:
        with srv.accept()[0] as s:
            s.settimeout(4)
            s.sendall(b'S\1C\20A0\0')
            def read(n):
                for i in range(n):
                    hdr=struct.unpack('<HBBHHHHI',exact(s,16))
                    assert hdr[1]==3
                    im=Image.open(io.BytesIO(exact(s,hdr[-1]>>10))).convert('RGB')
                    assert im.size==(320,240)
                    if i<n-1: s.sendall(b'R')
                xs=[x for y in range(186,198) for x in range(320) if im.getpixel((x,y))[1]>140]
                return sum(xs)/len(xs)
            x=read(30)
            s.sendall(b'T\1\0'+struct.pack('<HH',12,120)+b'R')
            left=read(15)
            s.sendall(b'T\0G'+struct.pack('<I',1<<19)+b'R')
            right=read(15)
            print('Position X',x,left,right)
            assert left<x-20 and right>left+20
    finally:
        proc.terminate()
        proc.wait()
