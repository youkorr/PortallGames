"""PG2 frames in flight (one, or three when the app accepts the window), JPEG weight that follows the Wi-Fi, optional client telemetry."""
from bisect import bisect_left,bisect_right
from collections import deque
from functools import lru_cache
import io
import math
import os
from pathlib import Path
import secrets
import select
import socket
import statistics
import struct
import time
from PIL import Image,ImageChops,ImageDraw
import app
from between import Flow
from frames import SETTLE
from players import OFFER
from ui import font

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
# That is at 60 pictures a second. A game that shows 30 leaves twice the time for each, and its pictures may weigh as much
# more: held to 65 Kio they used 16 of the 33 Mbit/s of a good Wi-Fi, where the same board had shown 30 of 110 Kio.
BUDGET_KIO={(816,480):45,(1024,600):65}
BUDGET_PER_PIXEL=.115
# The lowest quality a heavy picture may fall to. PORTALL_QUALITE_MIN sets another one: higher keeps finer pictures and
# shows fewer of them when the Wi-Fi is short. With the tables below, 18 still looks better than 25 did with the usual ones.
Q_FLOOR=os.environ.get('PORTALL_QUALITE_MIN','').strip()
Q_FLOOR=PLAIN_FLOOR=min(68,max(15,int(Q_FLOOR))) if Q_FLOOR.isdigit() else 0
Q_FLOOR,PLAIN_FLOOR=Q_FLOOR or 18,PLAIN_FLOOR or 25
# The rate comes first: a picture may weigh what the Wi-Fi carries in SHARE of the time between two pictures, the rest
# being for the sound and the answers. A Bluetooth dongle beside the board's antenna takes a third to a half of the
# Wi-Fi away: with a fixed weight the game fell to 30 pictures/s, where Portall keeps its rate by lowering the quality.
# The rest also catches up after a silence of the radio. .78 and LEAST=34 kept more of it: a race on the PSP had 22 of the
# 38 Mbit/s of a good Wi-Fi. With this, simulated Wi-Fis with short and long silences lose no more pictures, have no more
# jerks, and show finer pictures 5 ms later (13 at 25 Mbit/s).
SHARE=.85
SOUND=3856*50      # bytes a second of sound beside the pictures
ROOM=.3            # of the budget, at least, however slow the Wi-Fi
LEAST=30           # pictures a second it is shared between, at least: those of a slower game would take too long to arrive


# A game's picture has quantization tables of its own. The usual ones were made for photographs seen at quality 50 and more:
# at the 15 to 45 Kio a picture may weigh here they spend it on the finest grain and leave large flat squares. These were
# searched on pictures of games (an old console's, enlarged with and without the filter of edges.py, and finer ones) for the
# best SSIMULACRA 2 score at a given weight. A quality number looks the same as with the usual tables, and weighs 15 to 30 %
# less. One step for each ring of frequencies, from the mean of a block of 8 x 8 to its finest detail: brightness, then colour.
RINGS=(0,1,1.5,2.1,2.9,3.7,4.6,6)
STEPS=(9,9,12,24,30,41,69,124,220),(12,20,31,33,54,54,105,220,220)
# From the first quality to the second they give way to the usual ones: there is room for everything in a light picture.
FINE=60,78


# The game's picture is taken when it has just been drawn. One that waited longer than this for the Wi-Fi gives way to the
# next, which the game draws a moment later: every picture then takes about the same time to reach the panel. An app that
# keeps the game's rhythm (RHYTHMIC) shows each at its time, however long it waited here: with it a picture leaves as long
# as there is no newer one.
YOUNG=.007,.016
# One that is the same as the last one sent does not leave: many games draw 30 pictures a second, each shown twice. Still
# ones leave at this pace: the launcher opens its menu when the app shows its next picture.
STILL=.1
# Others move their world 30 or 20 times a second and a small thing at every picture: a stopwatch, a light. Sent for that
# thing, a picture weighs as much as one that shows the world moving. So when the Wi-Fi is short they stay behind, and the
# others get their share: when all of them would not reach the first quality, until they would reach the second.
SHORT=70,76
SMALL,LARGE=.03,.1              # the share of the picture that differs, when only such a thing moved and when the world did
GRID=128,75                     # points compared
# A picture that stays this much longer or shorter on the panel than in the game is a jerk the player may see. The board's
# answers are not exact to the millisecond.
JERK=.010
# The quality the Wi-Fi must allow 60 times a second to compute pictures between the game's (between.py): to go on, to begin.
ENOUGH=30,36
# While this file says 1, everything goes as before version 1.5: to compare during a game. Two numbers in it set the app's
# rule: how many pictures for one that comes too late, and the milliseconds a picture may wait more than the usual one.
# The word image: pictures as before version 1.5, with the usual JPEG tables and without the filter of edges.py.
# The word reserve: they leave as much of the Wi-Fi unused as they did before SHARE and LEAST had their present values.
# The word envoi: they leave as they did when LINK was 2 and YOUNG the same for every app.
# The word sans: without the pictures of between.py. The word tour: without and with them take turns, two lines of the log each.
# A letter at the end is drawn in the corner of the picture, to tell the player what is being compared.
RHYTHM=Path('/tmp/pg-rythme')
RULE=(12,20)
EARLIER={'reserve':(.78,34),'image':(.78,40)}       # SHARE and LEAST with these words

# Offer of the game's rhythm (app 1.1.6), followed by its rule. The app answers 'C': each picture then says in the first two
# bytes of its header when the game drew it, and the app shows it a constant time after that, whatever the Wi-Fi did
# meanwhile. Its datagrams say how many pictures have arrived: those that wait their time on the board no longer keep the
# next from leaving, and never more than LINK are on the Wi-Fi, where they would only wait behind each other. Two of them
# are too few when a Wi-Fi falls silent for some 15 ms many times a second: each time a game's picture is lost. With a
# third, 57 of 60 arrived instead of 52 over such a radio (simulated), 10 ms later.
RHYTHMIC=b'\0\0\xff\xe4PGA\x07'
START=45                        # pictures shown at once before that, when a game starts
LINK=3,2                        # the second with the word envoi
DEPTH=6                         # on their way or on the board: it holds four, and the one it has decoded
SILENCE=.025                    # one that took this much longer to arrive than its weight explains, for the log


# Offer of answers by UDP, followed by our port and a token for this session. An app that knows it
# repeats its last answers and its pads in every datagram, so one lost on the Wi-Fi costs nothing:
# by TCP each lost answer waits for the one before it to be sent again, and the game stood still for
# up to seconds. HEARD tells the app that they get through: it then stops answering by TCP.
# PORTALL_UDP=0 goes back to TCP. Older apps ignore both.
FAST=b'\0\0\xff\xe4PG8\x05'
HEARD=b'\0\0\xff\xe4PG9\x06'+bytes(8)
REPORT=struct.Struct('<4sHHII')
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


@lru_cache(maxsize=None)
def usual_tables():
    """Those every JPEG program has at quality 50, line by line: brightness, then colour."""
    buf=io.BytesIO()
    Image.new('RGB',(8,8)).save(buf,'JPEG',quality=50)
    found=Image.open(buf).quantization
    return found[0],found[1]


@lru_cache(maxsize=None)
def tables(quality):
    """A game picture's quantization tables, line by line."""
    scale=50/quality if quality<50 else (100-quality)/50
    usual=min(1,max(0,(quality-FINE[0])/(FINE[1]-FINE[0])))
    out=[]
    for colour,steps in enumerate(STEPS):
        out.append([])
        for n in range(64):
            v,u=divmod(n,8)
            # Colour has half as many columns: its waves are twice as long there.
            ring=bisect_left(RINGS,math.hypot(u/2 if colour else u,v))
            step=steps[ring]**(1-usual)*usual_tables()[colour][n]**usual*scale
            out[-1].append(min(255,max(1,round(step))))
    return out


# How the weight of a game's picture grows with its quality, with these tables: (quality, Kio). Only the proportions count.
# Each picture tells how heavy its scene is, and this which quality gives the next one the weight it may have.
GROWTH=((15,22),(18,26),(25,30),(32,34),(40,39),(46,41),(52,45),(58,48),(66,57),(72,69),(76,78),(78,85))
WEIGHS=[x*(y/x)**((q-a)/(b-a)) for (a,x),(b,y) in zip(GROWTH,GROWTH[1:]) for q in range(a,b)]+[GROWTH[-1][1]]
FULL=.96                        # of the weight it may have, what is aimed at


def mark(im,letter):
    size=im.height//8
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,size,size),"#101a2d")
    d.text((size//2,size//2),letter,"white",font(size*3//4,True),"mm")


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
    def __init__(self,known=None):
        """known: the pace of the game before the pause, on the same Wi-Fi."""
        self.top=self.q=68
        self.floor=Q_FLOOR
        self.plain=False      # the pictures of before, and their rules
        self.part=SHARE       # of the Wi-Fi's time, for the pictures
        self.dense=0          # how heavy the scene is, compared with GROWTH; 0: not known yet
        self.budget=0         # what a picture of this size may weigh at 60 pictures a second, 0 for no limit
        self.longer=1         # the time there is for a picture, compared with 60 a second
        self.limit=0          # what the last one was allowed
        self.heavy=False      # it weighed nearly as much
        self.light=0
        self.samples=[]
        self.rows=[]
        self.start=None
        self.receptions=deque(maxlen=30)
        self.unread=0
        self.speed=0          # of the Wi-Fi, bytes a second; 0: not known yet
        self.share=1.0        # of the budget, what the Wi-Fi carries at 60 pictures a second
        self.quiet=0          # blocks of sound lost on Tower at the last report
        self.before=None      # when the game drew the last picture, and when the board answered for it
        self.jerks=0          # pictures that stayed much longer or shorter than in the game
        self.ages=[]          # from the game's drawing to the board's answer
        self.used=deque(maxlen=400)     # the quality of each picture since the last line of the log
        self.came=0           # when the board had the last one whole
        self.silences=[]      # how much longer than their weight explains some took to arrive
        self.trips=[]         # how long each took to arrive, since it left
        if known:
            self.q,self.speed,self.share,self.dense=known.q,known.speed,known.share,known.dense

    def received(self,length,micros,sound=True):
        """The board took this long to receive a picture: what may the next ones weigh? sound: some is sent beside them."""
        if not self.budget or length<12288 or micros<=0:
            return
        self.receptions.append((micros/length,length))
        self.unread+=1
        if len(self.receptions)<12 or self.unread<10:
            return
        self.unread=0
        first=not self.speed
        # Without the slowest: a silence of the radio lasts as long whatever the pictures weigh.
        usual=sorted(self.receptions)[:len(self.receptions)*9//10]
        self.speed=1e6*sum(n for _,n in usual)/sum(slow*n for slow,n in usual)
        wanted=min(1.0,max(0,self.speed*self.part-SOUND*sound)/60/self.budget)
        self.share+=(wanted-self.share)*(1 if first else .5 if wanted<self.share else .15)

    def arrived(self,now,left,length):
        """The board has the whole of a picture that left at that time, behind the one before it."""
        self.trips.append(now-left)
        start,self.came=max(left,self.came),now
        late=now-start-length/self.speed if self.speed else 0
        if late>SILENCE:
            self.silences.append(late)

    @property
    def tight(self):
        """The weight holds the quality down, or is about to: worth making the picture's own JPEG tables."""
        return self.q<self.top or not self.plain and self.heavy

    def adapt(self,seconds):
        self.samples.append(seconds)
        if len(self.samples)==24:
            typical=statistics.median(self.samples)/self.longer
            if typical>.034:
                self.top=max(52,self.top-4)
                self.q=min(self.q,self.top)
            elif typical<.028:
                self.top=min(78,self.top+2)
                self.q=min(self.top,self.q+2)
            self.samples.clear()

    def allowed(self,rate):
        """What a picture may weigh when so many are shown a second."""
        # An app that gives no times does not tell whether the Wi-Fi holds more than the budget.
        slower=60/rate if self.speed else 1
        return int(self.budget*max(ROOM,min(1 if self.plain else slower,self.share*slower)))

    def holds(self,quality,rate):
        """Would pictures like the last one go through at this quality, so many a second?"""
        return not self.limit or self.dense*WEIGHS[min(quality,self.top)-GROWTH[0][0]]<=self.allowed(rate)

    def fit(self,length,budget,rate=60):
        """After each picture: the quality of the next one, which is likely to look the same. rate: pictures a second."""
        self.longer=60/rate if self.speed and not self.plain else 1
        self.budget=budget
        self.used.append(self.q)
        self.limit=limit=self.allowed(rate)
        self.heavy=length>limit*.8
        if not limit:
            return
        if not self.plain:
            self.dense=length/WEIGHS[self.q-GROWTH[0][0]]
            best=min(self.top,GROWTH[0][0]-1+bisect_right(WEIGHS,limit*FULL/self.dense))
            if length>limit*1.04:
                self.q=max(self.floor,min(self.q,best))
            elif best>self.q:
                self.q=min(best,self.q+2)       # what the scene has just lost may come back
            return
        # Too heavy drops the next ones' quality at once, light ones raise it slowly.
        if length>limit*1.08:
            self.q=max(self.floor,self.q-(4 if length>limit*1.3 else 2))
            self.light=0
        elif length<limit*.85 and self.q<self.top:
            self.light+=1
            if self.light>=4:
                self.q+=1
                self.light=0
        else:
            self.light=0

    def record(self,stamp,begin,captured,encoded,length,details,lost=0,drawn=0,shown=None,note=str):
        """drawn: when the game drew it. shown: when the board showed it, in quarters of a millisecond on 16 bits."""
        self.adapt(stamp-begin)
        if self.start is None:
            self.start=stamp
            return
        self.rows.append((stamp-begin,captured-begin,encoded-captured,stamp-encoded,length,details))
        if drawn:
            if self.before and (shown is None)==(self.before[2] is None):
                step=drawn-self.before[0]
                stay=stamp-self.before[1] if shown is None else (shown-self.before[2]&0xffff)/4000
                self.jerks+=0<step<STILL and abs(stay-step)>JERK
            self.before=drawn,stamp,shown
            self.ages.append(stamp-drawn)
        span=stamp-self.start
        if span<5:
            return
        cycle,capture,jpeg,trip,n,extra=zip(*self.rows)
        # Answered without times: the app skipped that picture for a newer one.
        shown=[times for times in extra if times]
        def ms(vals):
            return statistics.mean(vals)*1000
        p95=sorted(cycle)[math.ceil(.95*len(cycle))-1]*1000
        cap=f' (plafond {self.limit//1024} Kio) • envoie {sum(n)*8/span/1e6:.0f} Mbit/s' if self.limit else ''
        if self.speed:
            cap+=f' • Wi-Fi {self.speed*8/1e6:.0f} Mbit/s'
        print(f'En jeu • {len(cycle)/span:.1f} ACK/s • Q{statistics.mean(self.used or [self.q]):.0f} • {statistics.mean(n)/1024:.1f} Kio{cap} '
              f'capture_ms={ms(capture):.1f} jpeg_ms={ms(jpeg):.1f} trajet_ms={ms(trip):.1f} '
              f'cycle_P95_ms={p95:.1f}'+(f' sautees={len(extra)-len(shown)}' if shown else '')
              +(f' son_perdu_ms={(lost-self.quiet)*20}' if lost>self.quiet else '')
              +(f' retard_ms={ms(self.ages):.0f} a-coups={self.jerks/span:.1f}/s' if self.ages else '')
              +(f' silences={len(self.silences)/span:.1f}/s de {ms(self.silences):.0f} ms' if self.silences else '')
              +(' voyage=%.0f/%.0f/%.0f ms'%tuple(1000*sorted(self.trips)[int(part*len(self.trips))] for part in (.5,.9,.99))
                if self.trips else '')
              +note(),flush=True)
        self.quiet=lost
        if shown:
            v=tuple(statistics.mean(col)/1000 for col in zip(*shown))
            print('P4 • réception %.2f • file %.2f • JPEG %.2f • attente %.2f • présentation %.2f ms'%v,flush=True)
        self.start=stamp
        self.rows.clear()
        self.ages.clear()
        self.silences.clear()
        self.trips.clear()
        self.used.clear()
        self.jerks=0


class Beat:
    """Learns how a game moves its world, if it does so at every second, third or fourth picture only."""
    def __init__(self):
        self.seen=deque(maxlen=16)      # (number, share that differs from the picture before)
        self.most=0                     # how many pictures the world stays the same for after a move. 0: no such habit

    def add(self,number,change):
        self.seen.append((number,change))
        self.most=most=run=0
        last=still=None
        for n,part in self.seen:
            if n-1!=last:
                still=None              # nobody knows what came between
            small=part<SMALL
            if not small and still is False:
                return                  # it moved twice in a row
            if not (small and still):
                most=max(most,run)      # that rest is over
                run=0
            run+=small
            last,still=n,small
        parts=[part for _,part in self.seen]
        if max(most,run)<4 and sum(p<SMALL for p in parts)>3 and sum(p>LARGE for p in parts)>3:
            self.most=most


class Shutter:
    """Decides when a picture of the game is taken: just after the game has drawn it, so that each one is as old as the
    others when it leaves. Without the drawing's events (frames.py), or while RHYTHM says 1: on our own clock, as before."""
    def __init__(self,frames,fps,now):
        self.frames=frames
        self.fps=fps
        self.pause=1/(fps+.5) if fps else 0
        self.due=self.last=0
        self.taken=self.sent=None       # the number of the game's picture looked at last, and the pixels sent last
        self.drawn=0                    # when the game drew the picture taken last
        self.pairs=deque(maxlen=60)     # two pictures drawn one after the other: 0 different, 1 but for a small thing, 2 not at all
        self.games=(0,0)                # different ones a second, those of a small thing included or not. 0: not known
        self.beat=Beat()
        self.short=False                # the Wi-Fi does not carry all the pictures with a good quality
        self.points=None                # some of the pixels sent last
        self.number=0                   # that picture's number
        self.small=[0,0]                # pictures where only a small thing moved, sent and left behind, since looked
        self.little=(0,0)               # the same, a second
        self.pace=0                     # pictures drawn a second, the same ones included
        self.counted=frames.count if frames else 0
        self.blind=0
        self.passed=0                   # pictures sent since the game began
        self.early=False
        self.looked=now
        self.held=False
        self.timed=False                # the app shows each picture at its time
        self.way=''                     # the word about how they leave
        self.former=False               # they leave as before
        self.lines=0                    # of the log, since that word
        self.noted=now                  # when the last one was written
        self.flow=Flow()                # pictures between the game's
        self.bare=False                 # without them
        self.roomy=False                # the Wi-Fi is good enough for them
        self.rule=RULE
        self.settings()

    def settings(self):
        try:
            said=RHYTHM.read_text().split()
        except OSError:
            said=[]
        self.letter=said.pop() if said and len(said[-1])==1 and said[-1].isupper() else ''
        word=next((w for w in said if w in EARLIER),'')
        if word:
            said.remove(word)
        self.plain=word=='image'
        self.wide=word=='reserve'
        self.part,self.least=EARLIER.get(word,(SHARE,LEAST))
        way=next((w for w in said if w in ('envoi','sans','tour')),'')
        if way:
            said.remove(way)
        if way!=self.way:
            self.way,self.lines=way,0
            self.former,self.bare=way=='envoi',way in ('sans','tour')
        self.held=said==['1']
        self.rule=(tuple(min(99,int(n)) for n in said) if len(said)==2 and all(n.isdigit() for n in said) else RULE)

    @property
    def badge(self):
        """What to write in the corner: the letter of the file, or 60 while the word tour shows computed pictures."""
        return self.letter or '60' if self.way=='tour' and self.flow.late else self.letter

    def choose(self):
        """Are pictures computed between the game's?"""
        able=self.flow.engine.ready and self.roomy and not (self.ours or self.bare or 0<self.fps<50)
        if self.flow.settle(self.pace,able):
            self.sent=None          # the player has not seen the one looked at last

    @property
    def ours(self):
        return not self.frames or self.held

    def open(self,now,waited):
        """Is there a picture to take? waited: the Wi-Fi was full since the last one."""
        frames=self.frames
        if frames:
            frames.update(now)
        if now-self.looked>1:
            if frames:
                self.pace=(frames.count-self.counted)/(now-self.looked)
                self.counted=frames.count
                self.little=tuple(n/(now-self.looked) for n in self.small)
                self.small=[0,0]
            self.looked=now
            self.settings()
            self.count()
            self.choose()
        if self.ours:
            return now>=self.due
        if now-self.last>STILL:
            return True
        if frames.count==self.taken or now-frames.last<SETTLE:
            return False
        if now<self.due-.008:
            self.early=True                 # the rate asked for is lower than the game's
            return False
        # The next picture of a slower game is further away.
        young=YOUNG[self.timed]*(min(2,60/self.game) if self.game else 1)
        return now-frames.first<young or not (waited or self.early)

    def wait(self,now):
        """How long nothing can happen but an event."""
        if self.ours:
            return max(0,self.due-now)
        settled=self.frames.last+SETTLE-now
        if settled>0:
            return settled
        rest=self.last+STILL-now
        return max(.001,min(rest,self.flow.wait(now)) if self.flow.late else rest)

    def compare(self,im):
        """What has changed since the picture kept last: its pixels, some of them, and 0 when the world moved, 1 when only a
        small thing did, 2 when nothing did."""
        number=self.frames.count
        pixels=im.tobytes()
        same=pixels==self.sent
        points=im.resize(GRID,Image.Resampling.NEAREST)
        change=1-ImageChops.difference(points,self.points).convert('L').histogram()[0]/math.prod(GRID) if self.points else 1
        if self.taken is not None and number-self.taken==1:
            self.beat.add(number,change)
        self.flow.learn(number,change)
        small=not same and change<SMALL and 0<number-self.number<=self.beat.most
        return pixels,points,2 if same else 1 if small else 0

    def follow(self,session,now):
        """While pictures are computed, every one the emulator draws is looked at, even when none can leave: the next ones
        come from them. Is there one to show?"""
        frames,flow=self.frames,self.flow
        # With none at hand, the present one will do: an emulator that waits must not leave the screen without news.
        if now-frames.last>=SETTLE if frames.count!=self.taken else flow.new is None:
            im=session.render()
            pixels,points,kind=self.compare(im)
            if self.taken is not None and frames.count-self.taken==1:
                self.pairs.append(kind)
                self.count()
            self.taken=frames.count
            if kind<2:
                self.sent,self.points,self.number=pixels,points,frames.count
            flow.look(im,pixels,frames.count,frames.first,kind)
        return flow.tick(now) or flow.new is not None and now-self.last>STILL

    def next(self,now):
        """The one follow() found, or the last one again."""
        flow=self.flow
        self.drawn=flow.stamp if flow.tick(now) else 0
        self.passed+=1
        self.last=now
        self.early=False
        return flow.picture() if self.drawn else flow.new[1]

    def new(self,im,now,asked):
        """A picture was taken at this time: is it worth sending? The player has it already when it is the same."""
        frames=self.frames
        self.early=False
        if frames:
            # One sent again is no step of the movement. With its old time the app would take the game for a late one,
            # and keep the next pictures back as long.
            self.drawn=frames.first if frames.count!=self.taken else 0
        if self.ours:
            self.last,self.due=now,app.next_frame(now,self.fps)
            self.taken=self.sent=None
            return True
        self.flow.engine.prepare(im.size)
        pixels,points,kind=self.compare(im)
        same,small=kind==2,kind==1
        little=small and self.short
        if self.taken==frames.count:
            # It changed and nobody said so, more than an overlay of ours can: this game draws in a way we do not see.
            self.blind+=not same and not asked
            if self.blind>10:
                print("Images du jeu • dessin invisible, horloge de Tower",flush=True)
                self.frames=None
                self.drawn=0
        else:
            self.blind=0
            if self.taken is not None and frames.count-self.taken==1:
                self.pairs.append(kind)
                self.count()
        self.taken=frames.count
        away=(same or little) and now-self.last<STILL and not asked
        self.small[away]+=small
        if away:
            return False
        self.sent,self.points,self.number=pixels,points,frames.count
        self.passed+=1
        self.last,self.due=now,max(self.due,now-self.pause)+self.pause
        return True

    @property
    def stamp(self):
        """For the app: when the game drew this picture, in quarters of a millisecond on 16 bits. 0: show it at once.
        A game's first pictures come late, while it loads: the app would take their delay for the usual one and need half
        a minute to come back from it."""
        return 0 if self.held or not self.drawn or self.passed<START else int(self.drawn*4000)&0xffff or 1

    @property
    def origin(self):
        """When the game drew what the picture taken last shows."""
        return self.drawn and self.drawn-self.flow.delay

    def count(self):
        n=len(self.pairs)
        self.games=tuple(self.pace*sum(kind<most for kind in self.pairs)/n for most in (2,1)) if n>19 and not self.held else (0,0)

    @property
    def game(self):
        """Different pictures the game draws in a second, but for those left behind. 0: not known."""
        return self.games[self.short or self.flow.late>0]

    def crowded(self,pace):
        """Does the Wi-Fi carry all the pictures with a good quality?"""
        self.short=not self.plain and not pace.holds(max(SHORT[self.short],pace.floor),self.rate(self.games[0]))
        self.roomy=pace.holds(ENOUGH[not self.flow.late],self.fps or 60)

    def rate(self,game=None):
        """Pictures a second to share the Wi-Fi between: a game that draws 30 leaves room for finer ones."""
        most=self.fps or 60
        game=self.game if game is None else game
        return min(most,max(self.least,game)) if game and not self.flow.late else most

    def note(self):
        """For the log: the game's own rate, the pictures where only a small thing moved, and what differs from the usual.
        With the word tour, the next lines may be about the other way to leave."""
        former,bare=self.former,self.bare
        self.lines+=1
        if self.way=='tour':
            self.bare=self.lines//2%2==0
            self.choose()
        took,span=self.flow.engine.took,CLOCK()-self.noted
        made=f' calculees={len(took)/span:.0f}/s de {1000*statistics.mean(took):.1f} ms' if took else ''
        took.clear()
        self.noted+=span
        return ((f' tourne={self.pace:.0f}/s' if self.pace else '')+(f' jeu={self.game:.0f}/s' if self.game else '')+made
                +''.join(f' {name}={n:.0f}/s' for name,n in zip(('detail','ecartees'),self.little) if n>=.5)
                +(' image=avant' if self.plain else ' reserve=avant' if self.wide else '')+(' envoi=avant' if former else '')
                +(' calcul=sans' if bare else '')
                +(' rythme=avant' if self.held else '' if self.rule==RULE else ' rythme=%d/%d'%self.rule))


class Fast:
    """The app's answers by UDP. A datagram: PGU1, token, number, how many pictures were answered since
    the session began, the last four answers, the pads."""
    def __init__(self,sock):
        self.peer=sock.getpeername()[0]
        self.token=secrets.randbits(16)
        self.udp=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.udp.bind((sock.getsockname()[0],0))
        self.udp.setblocking(False)
        self.number=self.arrived=0
        self.heard=False

    def offer(self):
        return FAST+struct.pack('<HH',self.udp.getsockname()[1],self.token)+bytes(4)

    def read(self):
        """What has arrived, oldest first, without the late and the foreign: (count, answers, pads). arrived: the pictures
        that are no longer on the Wi-Fi, for an app that says it."""
        news=[]
        while True:
            try:
                data,(host,_)=self.udp.recvfrom(512)
            except BlockingIOError:
                return news
            if len(data)!=REPORT.size+KEPT*SLOT+82 or host!=self.peer:
                continue
            magic,token,arrived,number,count=REPORT.unpack_from(data)
            if magic!=b'PGU1' or token!=self.token or number<=self.number:
                continue
            self.number=number
            self.arrived=arrived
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
        self.told=self.kept()
        self.picture=None
        self.same=0
        self.begin()

    def link(self):
        """Packets the board has not confirmed yet, packets sent again since the session began."""
        if not self.sock:
            return 0,0
        info=struct.unpack('8B24I',self.sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_INFO,104))
        return info[8+4],info[8+23]

    def kept(self):
        """Microseconds spent sending, those when the board's buffers were full, packets sent again: since the session began."""
        info=self.sock.getsockopt(socket.IPPROTO_TCP,socket.TCP_INFO,184) if self.sock else b''
        return struct.unpack_from('=2Q',info,168)+struct.unpack_from('=I',info,100) if len(info)==184 else (0,0,0)

    def held(self):
        """The same for the log, since its last line, when there is something to say: is it the board or the Wi-Fi that waits?"""
        before,self.told=self.told,self.kept()
        busy,full,again=(b-a for a,b in zip(before,self.told))
        return (f' carte={100*full/busy:.0f}%' if full*200>busy else '')+(f' renvois={again}' if again else '')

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
        sock.sendall(RHYTHMIC+bytes(RULE)+bytes(6))
    waits=[sock,fast.udp] if fast else [sock]
    # Answers counted since the session began: all of them, and those that came by TCP. Until HEARD
    # reaches the app they come both ways, and the second to arrive is dropped.
    done=by_tcp=0
    pauses=Pauses(sock)
    window=1
    rhythmic=False      # the app keeps the game's rhythm
    rule=RULE
    turn=None
    flight=deque()
    way=deque()         # a game's pictures that have left, until the board says that it has them
    number=0
    last=0
    last_pad=last_ack=CLOCK()
    waited=False
    pace=shutter=known=None
    fps=app.rate()

    def answered(details):
        nonlocal last_ack
        serial,begin,captured,encoded,length,measure,launch,drawn=flight.popleft()
        times=shown=None
        if details[:1]==b'M':
            ref,*times=DETAIL.unpack(details[1:])
            if ref!=serial:
                raise ValueError('Confirmation P4 décalée')
            if rhythmic:
                shown,times[4]=times[4]>>16,times[4]&0xffff
        if launch and session.pending:
            session.launch()
        stamp=CLOCK()
        # With two in flight, a picture also waits for the one before it:
        # measure from the later of its sending and the previous answer.
        start=max(begin,last_ack) if window>1 else begin
        if measure is not None and measure is pace:
            shift=start-begin
            if times:
                pace.received(length,times[0],shutter.plain or session.retro.sound_enabled)
            pace.record(stamp,start,captured+shift,encoded+shift,length,times,
                        session.retro.audio.lost if session.retro.sound_enabled else 0,drawn,shown,
                        lambda: pauses.held()+shutter.note()+('' if session.retro.sound_enabled else ' son=non'))
        if measure is not None:
            pauses.answered(stamp,max(start,encoded),fast and fast.heard)
        else:
            pauses.begin()
        last_ack=stamp

    def room():
        """May another picture leave?"""
        if live and rhythmic and fast.heard and not shutter.held:
            return len(flight)<DEPTH and (number-fast.arrived)&0xffff<LINK[shutter.former]
        return len(flight)<window

    while True:
        session.tick()
        now=CLOCK()
        if flight:
            pauses.watch(now,max(flight[0][3],last_ack))
        if now-last_pad>10 or (flight and now-flight[0][1]>6):
            raise TimeoutError('P4 sans réponse')
        live=session.game and not session.retro.paused
        if not live:
            known=pace or known
            pace=shutter=None
        elif pace is None:
            pace=Pace(known)
            fps=app.rate()
            shutter=Shutter(getattr(session.retro,'frames',None),fps,now)
        if live:
            shutter.timed=bool(rhythmic and fast.heard and not shutter.former)
        free=room()
        waited|=not free
        ready=live and shutter.open(now,waited)
        flowing=live and shutter.flow.late>0 and not shutter.ours and not session.dirty
        if flowing:
            ready=shutter.follow(session,now)
        if live and rhythmic and shutter.rule!=rule:
            rule=shutter.rule
            sock.sendall(RHYTHMIC+bytes(rule)+bytes(6))
        if live:
            pace.plain,pace.part=shutter.plain,shutter.part
            pace.floor=PLAIN_FLOOR if shutter.plain else Q_FLOOR
            pace.q=max(pace.q,pace.floor)
            if shutter.passed>=START:           # a key pressed while the game loads would be lost
                session.retro.show_filter(not shutter.plain,now)
        if free and (session.dirty or ready):
            asked=session.dirty
            waited=False
            if flowing:
                im=shutter.next(now)
            else:
                im=session.render()
                if live and not shutter.new(im,now,asked):
                    continue
                if live and asked:
                    shutter.flow.clear()
            if live and shutter.badge:
                mark(im,shutter.badge)
            im=panel_picture(im,getattr(session,'panel',None),turn)
            captured=CLOCK()
            packet=app.picture(im,number,pace.q if live else 91,bool(live and pace.tight),
                               tables(pace.q) if live and not shutter.plain else None)
            if live:
                stamp=shutter.stamp if rhythmic and fast.heard else 0
                packet=struct.pack('<HBB',stamp,packet[2],0xd1)+packet[4:]
            encoded=CLOCK()
            if live:
                pace.fit(len(packet)-16,budget(im.size),shutter.rate())
                shutter.crowded(pace)
                pauses.drawn(now,captured,encoded,packet)
            sock.sendall(packet)
            if live and rhythmic and fast.heard:
                way.append((number,encoded,len(packet)-16,pace))
            # Start the game once only, after the first picture that shows it starting.
            launch=session.pending is not None and not any(f[6] for f in flight)
            flight.append((number%1024,now,captured,encoded,len(packet)-16,
                           pace if live and session.tracked else None,launch,shutter.origin if live else 0))
            last=CLOCK()
            number+=1
        elif not flight and not live and now-last>=3:
            sock.sendall(struct.pack('<HBBHHHHI',0,255,0,0,0,0,0,0))
            last=CLOCK()
        delay=shutter.wait(CLOCK()) if live and (shutter.flow.late or room()) else .1
        # The main thread serializes JPEG and PCM writes, never mixing headers.
        if live and session.retro.sound_enabled:
            packet=session.retro.audio.pop()
            if packet:
                sock.sendall(packet)
            delay=min(delay,.009)
        events=[shutter.frames] if live and shutter.frames else []
        ready=select.select(waits+events,[],[],delay)[0]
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
            while way and 0<(fast.arrived-way[0][0])&0xffff<1<<15:
                _,left,length,measure=way.popleft()
                measure.arrived(last_pad,left,length)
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
        elif key==b'C' and fast:
            rhythmic=True
            print("PG2 • l'appli garde le rythme du jeu",flush=True)
        elif key==b'O':
            turn=app.read(sock,1)[0]
            if turn not in range(4):
                raise ValueError('Rotation du panneau non prise en charge')
            session.dirty=True
            print(f'PG2 • images directes sur le panneau, rotation {turn*90}°',flush=True)
        else:
            raise ValueError('Réponse PG2 inattendue')
