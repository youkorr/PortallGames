"""PG2 frames in flight (one, or three when the app accepts the window), JPEG weight that follows the Wi-Fi, optional client telemetry."""
from collections import deque
import math
import os
import secrets
import select
import socket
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
# The lowest quality a heavy picture may fall to. PORTALL_QUALITE_MIN sets another one: higher keeps finer pictures and
# shows fewer of them when the Wi-Fi is short.
Q_FLOOR=os.environ.get('PORTALL_QUALITE_MIN','').strip()
Q_FLOOR=min(68,max(15,int(Q_FLOOR))) if Q_FLOOR.isdigit() else 25
# The rate comes first: a picture may weigh what the Wi-Fi carries in SHARE of the time between two pictures, the rest
# being for the sound and the answers. A Bluetooth dongle beside the board's antenna takes a third to a half of the
# Wi-Fi away: with a fixed weight the game fell to 30 pictures/s, where Portall keeps its rate by lowering the quality.
SHARE=.78
SOUND=3856*50      # bytes a second of sound beside the pictures
ROOM=.3            # of the budget, at least, however slow the Wi-Fi


# Offer of answers by UDP, followed by our port and a token for this session. An app that knows it
# repeats its last answers and its pads in every datagram, so one lost on the Wi-Fi costs nothing:
# by TCP each lost answer waits for the one before it to be sent again, and the game stood still for
# up to seconds. HEARD tells the app that they get through: it then stops answering by TCP.
# PORTALL_UDP=0 goes back to TCP. Older apps ignore both.
FAST=b'\0\0\xff\xe4PG8\x05'
HEARD=b'\0\0\xff\xe4PG9\x06'+bytes(8)
REPORT=struct.Struct('<4sHxxII')
SLOT=1+DETAIL.size
KEPT=4
# Shown to the player as a pause; written in the log with what the link did meanwhile.
PAUSE=.4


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
    """JPEG quality: q stays under top and under the weight a picture may have. That weight is the budget, or less when
    the board's own reception times say that the Wi-Fi would not hold the rate with it. top follows the round trip
    (median of 24), which is all there is to go by with an app that gives no times."""
    def __init__(self):
        self.top=self.q=68
        self.budget=0         # what a picture of this size may weigh at most, 0 for no limit
        self.limit=0          # what the last one was allowed
        self.light=0
        self.samples=[]
        self.rows=[]
        self.start=None
        self.receptions=deque(maxlen=30)
        self.unread=0
        self.speed=0          # of the Wi-Fi, bytes a second; 0: not known yet
        self.share=1.0        # of the budget, what the Wi-Fi leaves a picture
        self.quiet=0          # blocks of sound lost on Tower at the last report

    def received(self,length,micros,fps):
        """The board took this long to receive a picture: what may the next ones weigh?"""
        if not self.budget or length<12288 or micros<=0:
            return
        self.receptions.append((micros/length,length))
        self.unread+=1
        if len(self.receptions)<20 or self.unread<10:
            return
        self.unread=0
        # Without the slowest: a silence of the radio lasts as long whatever the pictures weigh.
        usual=sorted(self.receptions)[:len(self.receptions)*9//10]
        self.speed=1e6*sum(n for _,n in usual)/sum(slow*n for slow,n in usual)
        wanted=min(1.0,max(ROOM,(self.speed*SHARE-SOUND)/(fps or 60)/self.budget))
        self.share+=(wanted-self.share)*(.5 if wanted<self.share else .15)

    @property
    def tight(self):
        """The weight holds the quality down: worth making the picture's own JPEG tables."""
        return self.q<self.top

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

    def fit(self,length,budget):
        """After each picture: too heavy drops the next ones' quality at once, light ones raise it slowly."""
        self.budget=budget
        self.limit=limit=int(budget*self.share)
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

    def record(self,stamp,begin,captured,encoded,length,details,lost=0):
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
        if self.speed:
            cap+=f' • Wi-Fi {self.speed*8/1e6:.0f} Mbit/s'
        print(f'En jeu • {len(cycle)/span:.1f} ACK/s • Q{self.q} • {statistics.mean(n)/1024:.1f} Kio{cap} '
              f'capture_ms={ms(capture):.1f} jpeg_ms={ms(jpeg):.1f} trajet_ms={ms(trip):.1f} '
              f'cycle_P95_ms={p95:.1f}'+(f' sautees={len(extra)-len(shown)}' if shown else '')
              +(f' son_perdu_ms={(lost-self.quiet)*20}' if lost>self.quiet else ''),flush=True)
        self.quiet=lost
        if shown:
            v=tuple(statistics.mean(col)/1000 for col in zip(*shown))
            print('P4 • réception %.2f • file %.2f • JPEG %.2f • attente %.2f • présentation %.2f ms'%v,flush=True)
        self.start=stamp
        self.rows.clear()


class Fast:
    """The app's answers by UDP. A datagram: PGU1, token, number, how many pictures were answered since
    the session began, the last four answers, the pads."""
    def __init__(self,sock):
        self.peer=sock.getpeername()[0]
        self.token=secrets.randbits(16)
        self.udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.udp.bind((sock.getsockname()[0],0))
        self.udp.setblocking(False)
        self.number=0
        self.heard=False

    def offer(self):
        return FAST+struct.pack('<HH',self.udp.getsockname()[1],self.token)+bytes(4)

    def read(self):
        """What has arrived, oldest first, without the late and the foreign: (count, answers, pads)."""
        news=[]
        while True:
            try:
                data,(host,_)=self.udp.recvfrom(512)
            except BlockingIOError:
                return news
            if len(data)!=REPORT.size+KEPT*SLOT+82 or host!=self.peer:
                continue
            magic,token,number,count=REPORT.unpack_from(data)
            if magic!=b'PGU1' or token!=self.token or number<=self.number:
                continue
            self.number=number
            slots=[data[REPORT.size+i*SLOT:][:SLOT] for i in range(KEPT)]
            news.append((count,slots,data[-82:]))

    def close(self):
        self.udp.close()


def fast_answers(sock):
    if os.environ.get('PORTALL_UDP','').strip()=='0' or sock.family!=socket.AF_INET:
        return None
    try:
        return Fast(sock)
    except OSError as err:
        print('PG2 • réponses par UDP impossibles',repr(err),flush=True)
        return None


class Pauses:
    """One line in the log for each pause of a running game, with what tells its cause."""
    def __init__(self,sock):
        self.sock=sock if sock.family==socket.AF_INET else None
        self.resent=self.link()[1]
        self.picture=None
        self.same=0
        self.begin()

    def link(self):
        """Packets the board has not confirmed yet, packets sent again since the session began."""
        if not self.sock:
            return 0,0
        info=struct.unpack('8B24I',self.sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_INFO,104))
        return info[8+4],info[8+23]

    def begin(self):
        self.delivered=None
        self.messages=0
        self.silence=0
        self.last=None

    def message(self,now):
        """Pads or an answer from the board."""
        self.messages+=1
        if self.last is not None:
            self.silence=max(self.silence,now-self.last)
        self.last=now

    def watch(self,now,start):
        """A picture has been out since start: note when the board's network confirmed it."""
        if self.delivered is None and now-start>.03 and self.link()[0]==0:
            self.delivered=now-start

    def answered(self,now,start,udp):
        wait=now-start
        waiting,resent=self.link()
        if wait>PAUSE:
            silence=max(self.silence,now-(self.last or start))
            got='non confirmée' if self.delivered is None else 'confirmée après %d ms'%(self.delivered*1000)
            late=self.delivered is None or self.delivered>wait/2
            cause=('Wi-Fi, image en retard' if late else
                   'le P4 répond sans afficher' if silence<=wait/2 else
                   'application du P4 muette' if udp else 'réponses du P4 perdues ou application muette')
            print(f'Pause • {wait*1000:.0f} ms • {cause} • image {got} • {self.messages} messages du P4, '
                  f'silence {silence*1000:.0f} ms • renvois Tower {resent-self.resent}',flush=True)
        self.resent=resent
        self.begin()
        self.last=now

    def drawn(self,now,captured,encoded,packet):
        """A picture left: was Tower slow, or the game itself standing still?"""
        if encoded-now>PAUSE:
            print(f'Pause • {(encoded-now)*1000:.0f} ms • Tower : capture {(captured-now)*1000:.0f} ms, '
                  f'JPEG {(encoded-captured)*1000:.0f} ms',flush=True)
        if packet[16:]!=self.picture:
            if self.picture and .5<now-self.same<6:
                print(f'Jeu immobile • {(now-self.same)*1000:.0f} ms, images identiques',flush=True)
            self.same=now
            self.picture=packet[16:]


def pump(sock,session):
    fast=fast_answers(sock)
    try:
        exchange(sock,session,fast)
    finally:
        if fast:
            fast.close()


def exchange(sock,session,fast):
    sock.sendall(OFFER)
    sock.sendall(WINDOW)
    sock.sendall(PANEL)
    sock.sendall(TURNED)
    if fast:
        sock.sendall(fast.offer())
    waits=[sock,fast.udp] if fast else [sock]
    # Answers counted since the session began: all of them, and those that came by TCP. Until HEARD
    # reaches the app they come both ways, and the second to arrive is dropped.
    done=by_tcp=0
    pauses=Pauses(sock)
    window=1
    turn=None
    flight=deque()
    number=0
    due=last=0
    last_pad=last_ack=CLOCK()
    pace=None
    fps=app.rate()

    def answered(details):
        nonlocal last_ack
        serial,begin,captured,encoded,length,measure,launch=flight.popleft()
        times=None
        if details[:1]==b'M':
            ref,*times=DETAIL.unpack(details[1:])
            if ref!=serial:
                raise ValueError('Confirmation P4 décalée')
        if launch and session.pending:
            session.launch()
        stamp=CLOCK()
        # With two in flight, a picture also waits for the one before it:
        # measure from the later of its sending and the previous answer.
        start=max(begin,last_ack) if window>1 else begin
        if measure is not None and measure is pace:
            shift=start-begin
            if times:
                pace.received(length,times[0],fps)
            pace.record(stamp,start,captured+shift,encoded+shift,length,times,
                        session.retro.audio.lost if session.retro.sound_enabled else 0)
        if measure is not None:
            pauses.answered(stamp,max(start,encoded),fast and fast.heard)
        else:
            pauses.begin()
        last_ack=stamp

    while True:
        session.tick()
        now=CLOCK()
        if flight:
            pauses.watch(now,max(flight[0][3],last_ack))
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
            packet=app.picture(im,number,pace.q if live else 91,bool(live and pace.tight))
            if live:
                packet=packet[:3]+b'\xd1'+packet[4:]
            encoded=CLOCK()
            if live:
                pace.fit(len(packet)-16,budget(im.size))
                pauses.drawn(now,captured,encoded,packet)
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
        ready=select.select(waits,[],[],delay)[0]
        if fast and fast.udp in ready:
            for count,slots,pads in fast.read():
                if not fast.heard:
                    fast.heard=True
                    sock.sendall(HEARD)
                    print('PG2 • réponses du P4 par UDP',flush=True)
                last_pad=CLOCK()
                pauses.message(last_pad)
                if pads[:1]==b'K':
                    session.multiplayer(pads[1:])
                else:
                    session.pad(pads[1:17])
                while done<count:
                    if not flight:
                        raise ValueError('Réponse PG2 inattendue')
                    answered(slots[done%KEPT] if count-done<=KEPT else b'')
                    done+=1
        if sock not in ready:
            continue
        key=app.read(sock,1)
        if key in (b'J',b'K'):
            pads=app.read(sock,16 if key==b'J' else 81)
            if fast and fast.heard:
                continue
            (session.pad if key==b'J' else session.multiplayer)(pads)
            last_pad=CLOCK()
            pauses.message(last_pad)
        elif key==b'T':
            n=app.read(sock,1)[0]
            if n>5:
                raise ValueError('Trop de contacts')
            session.fingers(app.read(sock,5*n))
        elif key in (b'R',b'M') and (flight or by_tcp<done):
            details=key+(app.read(sock,DETAIL.size) if key==b'M' else b'')
            by_tcp+=1
            if by_tcp>done:
                answered(details)
                done=by_tcp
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
