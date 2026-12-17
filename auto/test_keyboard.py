import os,struct,unittest,socket
from unittest.mock import patch,MagicMock
import bridge as b

class Keyboard(unittest.TestCase):
    def test_wire(self):
        def frame(mask,x=0):
            return struct.pack('<cI4h2H',b'J',mask,x,0,0,0,0,0)
        data=b'PG2'+struct.pack('<HH',1024,600)
        data+=frame(1<<17)*2+frame(0)+frame(0,-21000)+frame(0)+frame(1)+frame(2)
        for channel in (None,MagicMock()):
            if channel: channel.sendall.side_effect=BrokenPipeError()
            v=MagicMock()
            with patch.dict(os.environ,PG_INPUT='auto'), patch.multiple(b,DEBIAN=True,PAD=True,init=MagicMock(),request=MagicMock()):
                a,c=socket.socketpair()
                with a,c:
                    c.sendall(data)
                    c.shutdown(socket.SHUT_WR)
                    p=MagicMock()
                    p.recv=a.recv
                    with patch.object(b.select,'select',return_value=([p],[],[])):
                        with self.assertRaises(EOFError): b.session(v,p,channel)
            events=[struct.unpack('>BB2xI',x.args[0]) for x in v.sendall.call_args_list]
            self.assertEqual(events,[(4,d,k) for k in (0xff54,0xff51,0xff0d,0xff08) for d in (1,0)])
