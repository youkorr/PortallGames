"""PYTHONPATH=../server python test_pad.py (local QEMU VNC :97)."""
import contextlib, io, os, socket, struct, threading, time
from unittest.mock import patch
os.environ.update(PANEL_MODE='waveshare',PG_PAD='1',PG_DELTA='1')
import bridge as b
import pad
state=struct.pack('<4h2H',-32000,31000,234,-555,65535,32768)
bits=(1<<3)|(1<<10)|(1<<11)|(1<<19)
ev=list(pad.events(bits,state))
assert all(e in ev for e in [(1,308,1),(1,317,1),(1,318,1),(3,16,1),(3,2,255),(3,5,127),(3,3,234)])
assert all(e[2]==0 for e in pad.events(0,bytes(12)))
with patch.object(pad,'ioctl') as ctl, patch.object(pad.os,'write') as write:
    pad.setup(5)
    assert len(write.call_args.args[1])==1116 and ctl.call_args.args==(5,0x5501)
    pad.emit(5,bits,state)
    assert len(write.call_args.args[1])==24*len(ev)
log=io.StringIO()
with socket.create_server(('127.0.0.1',0)) as srv, socket.create_connection(srv.getsockname()) as client, srv.accept()[0] as p, socket.create_connection(('127.0.0.1',5997)) as v:
    def worker():
        try: b.session(v,p)
        except (EOFError,ConnectionError): pass
    with contextlib.redirect_stdout(log):
        t=threading.Thread(target=worker,daemon=True)
        t.start()
        client.settimeout(4)
        client.sendall(b'S\1C\20A0\0')
        def read():
            size=struct.unpack('<I',b.exact(client,16)[12:])[0]>>10
            b.Image.open(io.BytesIO(b.exact(client,size))).load()
            client.sendall(b'R')
        read()
        touch=lambda x,y:b'T\1\0'+struct.pack('<HH',x,y)
        client.sendall(touch(995,23)+b'T\0J'+struct.pack('<I',bits)+state+touch(866,580))
        read()
        time.sleep(.2)
        client.shutdown(socket.SHUT_RDWR)
        t.join(2)
assert not t.is_alive() and f'PAD {bits} {state.hex()}' in log.getvalue()
assert f'PAD {bits|1<<30} ' in log.getvalue()
assert log.getvalue().strip().endswith('PAD 0 '+'00'*12)
print('QEMU, JPEG, axes, buttons, EXIT, disconnect OK (uinput mocked)')
