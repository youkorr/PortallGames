"""Batocera console bridge. RFB 3.8, local QEMU only, raw + desktop resize."""
import io, ipaddress, os, select, socket, struct, time
from PIL import Image, ImageDraw
from server import exact, packet

NATIVE=os.getenv('PANEL_MODE')=='waveshare'
WIDTH,HEIGHT=(1024,600) if NATIVE else (640,360)
ARROWS={16:0xff52,17:0xff54,18:0xff51,19:0xff53}
MENU={**ARROWS,0:0xff0d,1:0xff1b,2:ord('x'),8:0xffbf,9:0xffbe}
GAME={**ARROWS,0:ord('x'),1:ord('z'),2:ord('s'),4:ord('q'),5:ord('w'),
      8:0xffe2,9:0xff0d,10:0xff1b}
BAR=[(18,'<'),(19,'>'),(16,'UP'),(17,'DOWN'),(8,'SEL'),(9,'START'),
     (1,'B'),(0,'A'),(10,'ESC'),(3,'MODE')]

def number(s,fmt):
    return struct.unpack('>'+fmt,exact(s,struct.calcsize('>'+fmt)))

def canvas(w,h):
    if not (1<=w<=4096 and 1<=h<=2160): raise ValueError('Taille VNC')
    return Image.new('RGB',(w,h))

def init(s):
    if exact(s,12)!=b'RFB 003.008\n': raise ValueError('RFB 3.8 requis')
    s.sendall(b'RFB 003.008\n')
    if 1 not in exact(s,exact(s,1)[0]): raise ValueError('Console locale sans mot de passe attendue')
    s.sendall(b'\x01')
    if number(s,'I')[0]: raise ValueError('Accès VNC refusé')
    s.sendall(b'\x01')
    w,h,n=number(s,'HH16xI')
    if n>4096: raise ValueError('Nom VNC')
    name=exact(s,n)
    if b'portall-batocera' not in name.lower(): raise ValueError('Mauvaise VM '+repr(name))
    print(name,w,h,flush=True)
    s.sendall(struct.pack('>B3xBBBBHHHBBB3x',0,32,24,0,1,255,255,255,16,8,0))
    s.sendall(struct.pack('>BxHii',2,2,0,-223))
    return canvas(w,h)

def request(s,im,incremental):
    s.sendall(struct.pack('>BBHHHH',3,incremental,0,0,*im.size))

def update(s,im):
    kind=exact(s,1)[0]
    if kind==2: return im,None
    if kind==3:
        n=number(s,'3xI')[0]
        if n>1048576: raise ValueError('Clipboard')
        exact(s,n)
        return im,None
    if kind: raise ValueError('RFB type '+str(kind))
    resized=False
    for _ in range(number(s,'xH')[0]):
        x,y,w,h,enc=number(s,'HHHHi')
        if enc==-223:
            im=canvas(w,h)
            resized=True
        elif enc==0 and x+w<=im.width and y+h<=im.height:
            if w*h: im.paste(Image.frombytes('RGB',(w,h),exact(s,w*h*4),'raw','BGRX'),(x,y))
        else: raise ValueError('Rectangle RFB')
    return im,resized

def touches(data,bar=True):
    bits=0
    for _,x,y in struct.iter_unpack('<BHH',data):
        if x>=WIDTH or y>=HEIGHT: continue
        if NATIVE and x>=WIDTH-80 and y<64:
            bits|=1<<31
            continue
        if NATIVE:
            x=x*640//WIDTH
            if bar and y>=536:
                bits|=1<<BAR[x//64][0]
                continue
            y=y*318//(536 if bar else HEIGHT)
        if y>=318: key=BAR[x//64][0]
        elif x<220:
            dx,dy=x-110,y-159
            key=(18 if dx<0 else 19) if abs(dx)>abs(dy) else (16 if dy<0 else 17)
        else: key=1 if x<425 else 0
        bits|=1<<key
    return bits

def jpeg(im,game,bar=True):
    out=Image.new('RGB',(WIDTH,HEIGHT),'#081426')
    area=(536 if bar else HEIGHT) if NATIVE else 318
    factor=min(WIDTH/im.width,area/im.height)
    w,h=max(1,int(im.width*factor)),max(1,int(im.height*factor))
    out.paste(im.resize((w,h),Image.Resampling.LANCZOS if NATIVE else Image.Resampling.BILINEAR),
              ((WIDTH-w)//2,(area-h)//2))
    if bar:
        draw=ImageDraw.Draw(out)
        for i,(_,label) in enumerate(BAR):
            x=i*WIDTH//10
            right=(i+1)*WIDTH//10
            draw.rounded_rectangle((x+1,area+2,right-2,HEIGHT-2),5,fill=('#007969' if game else '#1959a3') if i==9 else '#183452')
            draw.text(((x+right)//2,(area+HEIGHT)//2),('JEU' if game else 'MENU') if i==9 else label,anchor='mm',fill='white',font_size=18 if NATIVE else 10)
    buf=io.BytesIO()
    out.save(buf,'JPEG',quality=92 if NATIVE else 84,subsampling=2)
    return buf.getvalue()

def session(v,p):
    for sock in (v,p):
        sock.settimeout(5)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    screen=init(v)
    if exact(p,7)!=b'S\x01C\x10A0\x00': raise ValueError('PAPP')
    print('P4 connecté',WIDTH,HEIGHT,flush=True)
    bar=not NATIVE
    toggle=False
    request(v,screen,False)
    pending=True
    game=dirty=False
    last=due=sent=0
    held=set()
    keys=fingers=prev=n=0
    try:
        while True:
            now=time.monotonic()
            if sent and now-sent>6: raise TimeoutError('ACK P4')
            if not sent and now>=due:
                if dirty or now-last>=2:
                    p.sendall(packet(3,WIDTH,HEIGHT,jpeg(screen,game,bar),n))
                    n+=1
                    sent=last=now
                    dirty=False
                if not pending:
                    request(v,screen,True)
                    pending=True
            ready=select.select([p,v],[],[],max(0,due-now) if not sent and due>now else .1)[0]
            if v in ready:
                screen,resize=update(v,screen)
                if resize is not None:
                    pending=False
                    dirty=True
                    if resize:
                        request(v,screen,False)
                        pending=True
            if p not in ready: continue
            k=exact(p,1)
            if k==b'R':
                due=last+1/30
                sent=0
                continue
            if k==b'G': keys=int.from_bytes(exact(p,4),'little')
            elif k==b'T':
                count=exact(p,1)[0]
                if count>5: raise ValueError('Touch count')
                fingers=touches(exact(p,count*5),bar)
                if not count: toggle=False
                if fingers & (1<<31) and not toggle:
                    toggle=True
                    bar=not bar
                    dirty=True
                if toggle: fingers=0
            else: raise ValueError('P4 input')
            mask=keys|fingers
            if mask&8 and not prev&8:
                game=not game
                dirty=True
            prev=mask
            wanted={sym for bit,sym in (GAME if game else MENU).items() if mask&(1<<bit)}
            if mask&(1<<10): wanted.add(0xff1b)
            for sym in held^wanted:
                v.sendall(struct.pack('>BB2xI',4,sym in wanted,sym))
            held=wanted
    finally:
        for sym in held:
            v.sendall(struct.pack('>BB2xI',4,0,sym))

if __name__=='__main__':
    ip=ipaddress.IPv4Address(os.environ['PANEL'])
    if not ip.is_private or ip.is_loopback or ip.is_unspecified: raise SystemExit('Adresse LAN requise')
    while True:
        try:
            with socket.create_connection(('127.0.0.1',5998),3) as v, socket.create_connection((str(ip),5010),3) as p:
                session(v,p)
        except (EOFError,OSError,ValueError) as err:
            print('Reconnexion',repr(err),flush=True)
            time.sleep(3)
