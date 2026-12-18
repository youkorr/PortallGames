"""One PG2 connection, four numbered controller slots. No vendor-specific priority."""
import struct
from retro import controls

OFFER=b'\0\0\xff\xe4PG4\x01'+bytes(8)
EMPTY=bytes(16)
PAD=struct.Struct('<I4h2H')
NAMES=('A','B','X','Y','L1','R1','L2','R2','SEL','START','L3','R3','HOME','MISC','','','↑','↓','←','→')


class Players:
    def __init__(self):
        self.multi=False
        self.ports=[None]*4
        self.ids=[None]*4
        self.states=[EMPTY]*4

    def legacy(self,packet):
        if self.multi:
            raise ValueError('Mixed input protocol')
        self.states[0]=packet

    def update(self,packet,locked):
        if len(packet)!=81 or packet[0]>15:
            raise ValueError('Invalid controller report')
        self.multi=True
        devices={}
        for i in range(4):
            if packet[0]&(1<<i):
                vid,pid,state=struct.unpack_from('<HH16s',packet,1+i*20)
                devices[i]=((vid,pid),state)
        if not locked:
            # Keep identified external devices ahead of anonymous board keys.
            order=sorted(devices,key=lambda i:(not any(devices[i][0]),i))
            self.ports=order+[None]*(4-len(order))
        else:
            # A disconnect must not turn P2 into P1 mid-game.
            self.ports=[i if i in devices else None for i in self.ports]
            for i in devices:
                if i not in self.ports:
                    self.ports[self.ports.index(None)]=i
        self.ids,self.states=map(list,zip(*(devices.get(i,(None,EMPTY)) for i in self.ports)))

    def keys(self,touch,platform):
        def one(i,data):
            mask,*axes=PAD.unpack(data)
            return controls(mask | (touch if i==0 else 0),axes,platform)
        return b''.join(one(i,data) for i,data in enumerate(self.states))

    def readings(self):
        for i,state in enumerate(self.states):
            b,lx,ly,rx,ry,lt,rt=PAD.unpack(state)
            pressed=' '.join(k for n,k in enumerate(NAMES) if k and (b>>n)&1)
            yield i,self.ids[i],pressed or '—',(lx,ly,rx,ry,lt,rt)
