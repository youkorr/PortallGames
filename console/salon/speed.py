"""The screen's own speed test (PortallOS): it leads and counts, we only send, listen and answer.

We go to the screen as for a game, so no port is open here and no other machine can ask. It says PGT where an app says
PG2, then asks, eight bytes each time: a letter and a number.
  E  the same eight bytes back, at once: how long an answer takes
  D  blocks for that many milliseconds, each after its length; an empty one ends them
  U  it sends blocks like those; U comes back with how fast they came, in bit/s, without the first second
  R  that many bytes follow: what it found, for our log
"""
import os
import socket
import struct
import time
import app

HELLO=b'PGT'
VERSION=1
ASK=struct.Struct('<c3xI')
SIZE=struct.Struct('<I')
# Without and with the Bluetooth sound: kbit/s to the screen, kbit/s from it, tenths of a millisecond for an answer,
# usual and worst; all 0 when it was not measured. Then the Wi-Fi's strength and channel.
RESULT=struct.Struct('<IIHHIIHHbB2x')
FRAME=SIZE.pack(1<<16)+os.urandom(1<<16)
LONGEST=20         # seconds for one measure
NOTSENT=25         # TCP_NOTSENT_LOWAT, which Python does not name
CLOCK=time.monotonic


def sent(sock):
    """TCP's packets with data in them, and how many of all were sent again."""
    info=sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_INFO,256) if sock.family==socket.AF_INET else b''
    return [struct.unpack_from('=I',info,at)[0] if len(info)>=at+4 else 0 for at in (156,100)]


def send(sock,ms):
    """As much as the Wi-Fi takes. The percentage TCP had to send again."""
    before=sent(sock)
    end=CLOCK()+min(ms/1000,LONGEST)
    while CLOCK()<end:
        sock.sendall(FRAME)
    sock.sendall(SIZE.pack(0))
    packets,again=(b-a for a,b in zip(before,sent(sock)))
    return 100*again/packets if packets>0 else 0


def listen(sock):
    """How fast it comes, in bit/s. TCP takes the first second to find its pace: it does not count."""
    room=memoryview(bytearray(1<<18))
    start=since=last=None
    count=0
    while left:=SIZE.unpack(app.read(sock,SIZE.size))[0]:
        if left>1<<20:
            raise ValueError('Bloc trop grand')
        while left:
            n=sock.recv_into(room[:min(left,len(room))])
            if not n:
                raise EOFError('Écran déconnecté')
            left-=n
            last=CLOCK()
            start=start or last
            if since:
                count+=n
            elif last-start>=1:
                since=last
        if last-start>LONGEST:
            raise TimeoutError('Envoi trop long')
    return int(count*8/(last-since)) if since and last>since else 0


def report(data,again):
    """One line for our log: what the screen shows, and what only we know."""
    *both,dbm,channel=RESULT.unpack(data)
    texts=[]
    for name,(down,up,usual,worst) in zip(('sans le son','avec le son Bluetooth'),(both[:4],both[4:])):
        if down:
            texts.append(f"{name} : vers l'écran {down/1000:.1f} Mbit/s, depuis l'écran {up/1000:.1f}, délai {usual/10:.1f} ms (au pire {worst/10:.0f})")
    return ' • '.join(['Test de débit',*texts,f'Wi-Fi {dbm} dBm, canal {channel}',
                       'paquets renvoyés '+', '.join(f'{x:.1f} %' for x in again)])


def serve(sock):
    try:
        sock.settimeout(4)
        if sock.family==socket.AF_INET:
            # Little waits in our memory: the end of a measure comes right behind its last block.
            sock.setsockopt(socket.IPPROTO_TCP,NOTSENT,1<<17)
        sock.sendall(ASK.pack(b'G',VERSION))
        again=[]
        end=CLOCK()+180
        while CLOCK()<end:
            sock.settimeout(20)                 # the speaker may take a while to start between two measures
            ask,value=ASK.unpack(app.read(sock,ASK.size))
            sock.settimeout(4)
            if ask==b'E':
                sock.sendall(ASK.pack(ask,value))
            elif ask==b'D':
                again.append(send(sock,value))
            elif ask==b'U':
                sock.sendall(ASK.pack(ask,min(listen(sock),0xffffffff)))
            elif ask==b'R' and value==RESULT.size:
                print(report(app.read(sock,value),again),flush=True)
            else:
                raise ValueError('Demande inconnue')
    except EOFError:
        pass                                    # the screen has what it wanted, or its page was closed
    except (OSError,ValueError) as err:
        print('Test de débit interrompu',repr(err),flush=True)
