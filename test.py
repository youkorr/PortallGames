from server import *
import subprocess,sys
for size in ['320x240','480x272','640x360','640x480','800x480']:
    with socket.create_server(('127.0.0.1',5010)) as srv:
        srv.settimeout(8)
        p=subprocess.Popen([sys.executable,'server.py'],env=dict(os.environ,PANEL='127.0.0.1',SIZE=size))
        try:
            for bad in [True,False]:
                with srv.accept()[0] as s:
                    s.settimeout(5)
                    s.sendall(b'S\1C\20A0\0')
                    def read():
                        _,kind,_,_,_,w,h,k=struct.unpack('<HBBHHHHI',exact(s,16))
                        return kind,w,h,exact(s,k>>10)
                    assert read()[0]==3
                    if bad:
                        s.sendall(b'T\6')
                        assert not s.recv(1)
                        continue
                    for right in [False,True]:
                        x=int(size.split("x")[0]) - 10 if right else 10
                        s.sendall(b'T\1\0'+struct.pack('<HH',x,1)+b'G\1\0\0\0R')
                        kind,c,r,b=read()
                        assert (kind,c,r)==(16,2,48000)
                        left,rt=zip(*struct.iter_unpack('<hh',b))
                        assert any(left)!=any(rt)
                        assert any(rt)==bool(right)
                        assert read()[0]==3
                        s.sendall(b'G\0\0\0\0R')
                        assert read()[0]==3
                    for i in range(20):
                        s.sendall(b'R')
                        k,w,h,b=read()
                        im=Image.open(io.BytesIO(b)); im.load()
                        assert k==3 and im.size==(w,h) and f'{w}x{h}'==size
                    print('OK',size)
        finally:
            p.terminate();p.wait()
