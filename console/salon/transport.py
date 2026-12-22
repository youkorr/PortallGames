"""PG2 frames in flight (one, or three when the app accepts the window), bounded JPEG feedback, optional client telemetry."""
from collections import deque
import math
import os
import select
import statistics
import struct
import time
from PIL import Image
import app
from players import OFFER

CLOCK=time.monotonic
DETAIL=struct.Struct('<H5I')
SCALED={(1024,600):(816,480),(1280,720):(1024,576),(800,480):(640,384)}
# Offer of several pictures in flight. Apps that know it answer 'W' and then
# answer every picture once, in order; older apps ignore this heartbeat.
WINDOW=b'\0\0\xff\xe4PG5\x02'+bytes(8)
# Pictures in flight once the app answered 'W': it holds four packets. Measured on the
# Waveshare 7B at 1024x600, three show more pictures than two. PORTALL_IMAGES=2 goes back to two.
IN_FLIGHT=2 if os.environ.get('PORTALL_IMAGES','').strip()=='2' else 3
# Offer of panel pictures. An app whose launcher lets it decode straight into the
# panel's framebuffers (no PPA copy) answers 'O' and the panel's quarter turns
# (counter-clockwise, 0 or 2): pictures of the panel's own size are then sent turned that way and in
# JPEG 4:2:2, whose 8-row blocks end exactly at 600 rows. Older apps ignore it.
PANEL=b'\0\0\xff\xe4PG6\x03'+bytes(8)
# The same for a panel turned by a quarter (Tab5: 720x1280 used as 1280x720). The answer
# is 'O' and 1 or 3; the pictures then go out upright, height x width.
TURNED=b'\0\0\xff\xe4PG7\x04'+bytes(8)
TURNS={1:Image.Transpose.ROTATE_90,2:Image.Transpose.ROTATE_180,3:Image.Transpose.ROTATE_270}
# The most a picture may weigh before the quality drops for the next ones. Measured on the
# Waveshare 7B (816x480, Q78): heavy scenes' pictures of 62-71 Kio ran at 38-40/s, the P4's
# PPA copy slowed from 15 to 23 ms by the PSRAM traffic, while pictures of 45 Kio or less ran
# at 45-56/s. PORTALL_BUDGET_KIO sets it for every size; 0 turns it off.
BUDGET_KIO={(816,480):45,(1024,600):65}
BUDGET_PER_PIXEL=.115
Q_FLOOR=40


def budget(size):
    """Bytes a picture of this size may take, 0 for no limit."""
    forced=os.environ.get('PORTALL_BUDGET_KIO','').strip()
    if forced.isdigit():
        return int(forced)*1024
    w,h=size
    kio=BUDGET_KIO.get((w,h)) or BUDGET_KIO.get((h,w))
    return kio*1024 if kio else int(w*h*BUDGET_PER_PIXEL)


def panel_picture(im,size,turn):
    """The picture as the panel takes it: turned, and marked for 4:2:2."""
    if turn is None or im.size!=size:
        return im
    im=im.transpose(TURNS[turn]) if turn else im.copy()
    im.info['pg_subsampling']=1
    return im

def logical_size(hello):
    # Some Launchers report the portrait orientation of the same panel.
    if len(hello)==7 and hello[:3]==b'PG2':
        w,h=struct.unpack_from('<HH',hello,3)
        if w<h:
            app.resolution(struct.pack('<3sHH',b'PG2',h,w))
            return w,h
    return app.resolution(hello)


def render_size(panel,small):
    if not small:
        return panel
    if panel[0]<panel[1]:
        return render_size(panel[::-1],small)[::-1]
    if panel in SCALED:
        return SCALED[panel]
    # Keep smaller displays native. Only use exact 1.25x PPA scaling otherwise.
    w,h=panel
    if min(w,h)>=480 and w%20==0 and h%20==0:
        return w*4//5,h*4//5
    return panel


class Pace:
    """JPEG quality: top follows the round trip (median of 24), q stays under top and under the budget."""
    def __init__(self):
        self.top=self.q=68
        self.limit=0
        self.light=0
        self.samples=[]
        self.rows=[]
        self.start=None

    def adapt(self,seconds):
        self.samples.append(seconds)
        if len(self.samples)==24:
            typical=statistics.median(self.samples)
            if typical>.034:
                self.top=max(52,self.top-4)
                self.q=min(self.q,self.top)
            elif typical<.028:
                self.top=min(78,self.top+2)
                self.q=min(self.top,self.q+2)
            self.samples.clear()

    def fit(self,length,limit):
        """After each picture: too heavy drops the next ones' quality at once, light ones raise it slowly."""
        self.limit=limit
        if not limit:
            return
        if length>limit*1.08:
            self.q=max(Q_FLOOR,self.q-(4 if length>limit*1.3 else 2))
            self.light=0
        elif length<limit*.85 and self.q<self.top:
            self.light+=1
            if self.light>=4:
                self.q+=1
                self.light=0
        else:
            self.light=0

    def record(self,stamp,begin,captured,encoded,length,details):
        self.adapt(stamp-begin)
        if self.start is None:
            self.start=stamp
            return
        self.rows.append((stamp-begin,captured-begin,encoded-captured,stamp-encoded,length,details))
        span=stamp-self.start
        if span<5:
            return
        cycle,capture,jpeg,trip,n,extra=zip(*self.rows)
        # Answered without times: the app skipped that picture for a newer one.
        shown=[times for times in extra if times]
        def ms(vals):
            return statistics.mean(vals)*1000
        p95=sorted(cycle)[math.ceil(.95*len(cycle))-1]*1000
        cap=f' (plafond {self.limit//1024} Kio)' if self.limit else ''
        print(f'En jeu • {len(cycle)/span:.1f} ACK/s • Q{self.q} • {statistics.mean(n)/1024:.1f} Kio{cap} '
              f'capture_ms={ms(capture):.1f} jpeg_ms={ms(jpeg):.1f} trajet_ms={ms(trip):.1f} '
              f'cycle_P95_ms={p95:.1f}'+(f' sautees={len(extra)-len(shown)}' if shown else ''),flush=True)
        if shown:
            v=tuple(statistics.mean(col)/1000 for col in zip(*shown))
            print('P4 • réception %.2f • file %.2f • JPEG %.2f • attente %.2f • présentation %.2f ms'%v,flush=True)
        self.start=stamp
        self.rows.clear()


def pump(sock,session):
    sock.sendall(OFFER)
    sock.sendall(WINDOW)
    sock.sendall(PANEL)
    sock.sendall(TURNED)
    window=1
    turn=None
    flight=deque()
    number=0
    due=last=0
    last_pad=last_ack=CLOCK()
    pace=None
    fps=app.rate()
    while True:
        session.tick()
        now=CLOCK()
        if now-last_pad>10 or (flight and now-flight[0][1]>6):
            raise TimeoutError('P4 sans réponse')
        live=session.game and not session.retro.paused
        if not live:
            pace=None
            due=0
        elif pace is None:
            pace=Pace()
            fps=app.rate()
        if len(flight)<window and (session.dirty or (live and now>=due)):
            im=panel_picture(session.render(),getattr(session,'panel',None),turn)
            captured=CLOCK()
            packet=app.picture(im,number,pace.q if live else 91)
            if live:
                packet=packet[:3]+b'\xd1'+packet[4:]
            encoded=CLOCK()
            if live:
                pace.fit(len(packet)-16,budget(im.size))
            sock.sendall(packet)
            # Start the game once only, after the first picture that shows it starting.
            launch=session.pending is not None and not any(f[6] for f in flight)
            flight.append((number%1024,now,captured,encoded,len(packet)-16,
                           pace if live and session.tracked else None,launch))
            due=app.next_frame(now,fps) if live else 0
            last=CLOCK()
            number+=1
        elif not flight and not live and now-last>=3:
            sock.sendall(struct.pack('<HBBHHHHI',0,255,0,0,0,0,0,0))
            last=CLOCK()
        delay=max(0,due-CLOCK()) if live and len(flight)<window else .1
        # The main thread serializes JPEG and PCM writes, never mixing headers.
        if live and session.retro.sound_enabled:
            packet=session.retro.audio.pop()
            if packet:
                sock.sendall(packet)
            delay=min(delay,.009)
        if not select.select([sock],[],[],delay)[0]:
            continue
        key=app.read(sock,1)
        if key==b'J':
            session.pad(app.read(sock,16))
            last_pad=CLOCK()
        elif key==b'K':
            session.multiplayer(app.read(sock,81))
            last_pad=CLOCK()
        elif key==b'T':
            n=app.read(sock,1)[0]
            if n>5:
                raise ValueError('Trop de contacts')
            session.fingers(app.read(sock,5*n))
        elif key in (b'R',b'M') and flight:
            serial,begin,captured,encoded,length,measure,launch=flight.popleft()
            details=None
            if key==b'M':
                ref,*details=DETAIL.unpack(app.read(sock,DETAIL.size))
                if ref!=serial:
                    raise ValueError('Confirmation P4 décalée')
            if launch and session.pending:
                session.launch()
            stamp=CLOCK()
            if measure is not None and measure is pace:
                # With two in flight, a picture also waits for the one before it:
                # measure from the later of its sending and the previous answer.
                start=max(begin,last_ack) if window>1 else begin
                shift=start-begin
                pace.record(stamp,start,captured+shift,encoded+shift,length,details)
            last_ack=stamp
        elif key==b'W':
            window=IN_FLIGHT
            print('PG2 •',{2:'deux',3:'trois'}[window],'images en vol',flush=True)
        elif key==b'O':
            turn=app.read(sock,1)[0]
            if turn not in range(4):
                raise ValueError('Rotation du panneau non prise en charge')
            session.dirty=True
            print(f'PG2 • images directes sur le panneau, rotation {turn*90}°',flush=True)
        else:
            raise ValueError('Réponse PG2 inattendue')
