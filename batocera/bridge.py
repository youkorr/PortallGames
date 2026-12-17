"""Batocera console bridge. RFB 3.8, local QEMU only, raw + desktop resize."""
import io, ipaddress, os, select, socket, struct, time
from PIL import Image, ImageDraw, ImageChops
from server import exact, packet

NATIVE=os.getenv('PANEL_MODE') in ('waveshare','legacy-native')
WIDTH,HEIGHT=(1024,600) if NATIVE else (640,360)
DELTA=NATIVE and os.getenv("PG_DELTA")=="1"
QUALITY=int(os.getenv("PG_QUALITY","92" if NATIVE else "84"))
if not 60<=QUALITY<=95:
    raise ValueError("PG_QUALITY: 60..95")
DEBIAN=os.getenv("PG_DEBIAN")=="1"
LAKKA=os.getenv("PG_LAKKA")=="1"
PAD=os.getenv("PG_PAD")=="1"
ARROWS={16:0xff52,17:0xff54,18:0xff51,19:0xff53}
MENU={**ARROWS,0:0xff0d,1:0xff1b,2:ord('x'),8:0xffbf,9:0xffbe}
GAME={**ARROWS,0:ord('x'),1:ord('z'),2:ord('s'),4:ord('q'),5:ord('w'),
      8:0xffe2,9:0xff0d,10:0xff1b}
BAR=[(18,'<'),(19,'>'),(16,'UP'),(17,'DOWN'),(8,'SEL'),(9,'START'),
     (1,'B'),(0,'A'),(10,'ESC'),(3,'MODE')]

if PAD:
    BAR[8]=(30,"EXIT")
    BAR[9]=(3,"Y")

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
    if (b'portall-debian' if DEBIAN else b'portall-retroarch' if LAKKA else b'portall-batocera') not in name.lower(): raise ValueError('Mauvaise VM '+repr(name))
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

# A bridge process serves one panel at a time. Reset on every TCP connection.
LEGACY = (NATIVE, WIDTH, HEIGHT, DELTA)
def negotiate(hello):
    global NATIVE, WIDTH, HEIGHT, DELTA
    if hello == bytes([83,1,67,16,65,48,0]):
        NATIVE, WIDTH, HEIGHT, DELTA = LEGACY
        return 'legacy'
    if len(hello)!=7 or hello[:3]!=b'PG2':
        raise ValueError('Signature PortallAuto inconnue')
    w,h=struct.unpack_from('<HH',hello,3)
    if not (320<=w<=1920 and 240<=h<=1080 and w*h<=2073600):
        raise ValueError(f'Résolution launcher hors limites {w}x{h}')
    NATIVE, WIDTH, HEIGHT, DELTA = True,w,h,os.getenv('PG_DELTA')=='1'
    return 'launcher'

def video_height(bar):
    if not NATIVE:
        return 318
    return HEIGHT-min(64,HEIGHT//6) if bar else HEIGHT

def touches(data,bar=True):
    bits=0
    for _,x,y in struct.iter_unpack('<BHH',data):
        if x>=WIDTH or y>=HEIGHT: continue
        if NATIVE and x>=WIDTH-80 and y<64:
            bits|=1<<31
            continue
        if NATIVE:
            x=x*640//WIDTH
            if bar and y>=video_height(bar):
                bits|=1<<BAR[x//64][0]
                continue
            y=y*318//video_height(bar)
        if y>=318: key=BAR[x//64][0]
        elif x<220:
            dx,dy=x-110,y-159
            key=(18 if dx<0 else 19) if abs(dx)>abs(dy) else (16 if dy<0 else 17)
        else: key=1 if x<425 else 0
        bits|=1<<key
    return bits

def compose(im,game,bar):
    out=Image.new('RGB',(WIDTH,HEIGHT),'#081426')
    area=video_height(bar)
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
            draw.text(((x+right)//2,(area+HEIGHT)//2),('JEU' if game else 'MENU') if i==9 and not PAD else label,anchor='mm',fill='white',font_size=min(18,max(9,WIDTH//50)) if NATIVE else 10)
    return out

def encode(out):
    buf=io.BytesIO()
    out.save(buf,'JPEG',quality=QUALITY,subsampling=2)
    if buf.tell() > 1<<20:
        buf=io.BytesIO()
        out.save(buf,'JPEG',quality=45,subsampling=2)
        if buf.tell() > 1<<20:
            raise ValueError('JPEG > 1 MiB')
    return buf.getvalue()

def jpeg(im,game,bar=True):
    return encode(compose(im,game,bar))

def region(old,new):
    # Compare final RGB pixels so scaling, menu controls and letterbox are covered.
    if old is None:
        return (0,0,WIDTH,HEIGHT)
    box=ImageChops.difference(old,new).getbbox()
    if box is None:
        return None
    x,y,r,b=box
    # Stay on the JPEG 4:2:0 MCU grid. Include a halo for chroma filtering.
    x=max(0,min(WIDTH-64,x//16*16-16))
    y=max(0,min((HEIGHT-64)//16*16,y//16*16-16))
    r=min(WIDTH,max(x+64,((r+15)//16+1)*16))
    b=max(y+64,((b+15)//16+1)*16)
    if b>HEIGHT or (r-x)*(b-y)>WIDTH*HEIGHT//2:
        return (0,0,WIDTH,HEIGHT)
    return x,y,r,b

def frame_packet(out,box,n):
    x,y,r,b=box
    full=box==(0,0,WIDTH,HEIGHT)
    body=encode(out if full else out.crop(box))
    if full:
        return packet(3,WIDTH,HEIGHT,body,n)
    return struct.pack('<HBBHHHHI',0,3,0,x,y,r-x,b-y,len(body)<<10|n%1024)+body

# RetroArch defaults. Backspace returns one level, Escape would quit.
RA_KEYS={**ARROWS,0:0xff0d,1:0xff08,2:ord('x'),3:ord('z'),
         4:ord('q'),5:ord('w'),8:0xffe2,9:0xff0d,13:0xffbe,30:0xffbe}

def mapped_keys(mask,axes):
    x,y=struct.unpack_from('<hh',axes)
    wanted={sym for bit,sym in RA_KEYS.items() if mask & (1<<bit)}
    if x < -16000: wanted.add(ARROWS[18])
    if x > 16000: wanted.add(ARROWS[19])
    if y < -16000: wanted.add(ARROWS[16])
    if y > 16000: wanted.add(ARROWS[17])
    return wanted

def session(v,p,channel=None):
    for sock in (v,p):
        sock.settimeout(5)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    screen=init(v)
    source=negotiate(exact(p,7))
    print(f'P4 connecté {WIDTH}x{HEIGHT} ({source}) VM {screen.width}x{screen.height}',
          'delta',DELTA,'JPEG',QUALITY,'PAD' if PAD else 'classic',flush=True)
    diag=None
    last_keys=None
    last_input=0
    axes=bytes(12)
    bar=not NATIVE
    toggle=False
    request(v,screen,False)
    pending=True
    game=dirty=False
    last=due=sent=full_at=0
    previous=None
    start=time.monotonic()
    count=partials=volume=0
    prep=ack=write=0.0
    held=set()
    keys=fingers=prev=n=0
    try:
        while True:
            now=time.monotonic()
            if PAD and DEBIAN and held and now-last_input>1.5:
                for sym in held:
                    v.sendall(struct.pack('>BB2xI',4,0,sym))
                held.clear()
            if sent and now-sent>6: raise TimeoutError('ACK P4')
            if not sent and now>=due:
                if (dirty or now-last>=2) and (n or dirty):
                    out=compose(screen,game,bar)
                    if PAD and bar and diag:
                        draw=ImageDraw.Draw(out)
                        draw.rectangle((0,0,WIDTH-81,32),fill="#081426")
                        draw.text((8,5),diag,fill="white",font_size=17)
                    base=previous if DELTA and now-full_at<10 and now-last<2 else None
                    box=region(base,out)
                    dirty=False
                    if box is not None:
                        data=frame_packet(out,box,n)
                        sent=time.monotonic()
                        prep+=sent-now
                        p.sendall(data)
                        written=time.monotonic()
                        volume+=len(data)
                        if box==(0,0,WIDTH,HEIGHT):
                            full_at=now
                        else:
                            partials+=1
                        previous=out if DELTA else None
                        n+=1
                        last=now
                    else:
                        due=now+1/30
                if not pending:
                    request(v,screen,True)
                    pending=True
            ready=select.select([p,v],[],[],max(0,due-now) if not sent and due>now else .1)[0]
            if v in ready:
                screen,resize=update(v,screen)
                if resize is not None:
                    pending=False
                    dirty=not resize
                    if resize:
                        previous=None
                        request(v,screen,False)
                        pending=True
            if p not in ready: continue
            k=exact(p,1)
            if k==b'R':
                if not sent:
                    continue
                stamp=time.monotonic()
                ack+=stamp-sent
                write+=written-sent
                count+=1
                dt=stamp-start
                if dt>=5:
                    print(f"ACK/s={count/dt:.1f} partiels={partials}/{count} "
                          f"Mbit/s={volume*8/dt/1e6:.2f} prep_ms={1000*prep/count:.1f} "
                          f"sendall_ms={1000*write/count:.1f} reste_ACK_ms={1000*(ack-write)/count:.1f} envoi_ACK_ms={1000*ack/count:.1f}",flush=True)
                    start=stamp
                    count=partials=volume=0
                    prep=ack=write=0.0
                due=last+1/30
                sent=0
                continue
            if PAD and k==b'J':
                keys=int.from_bytes(exact(p,4),'little') & 0xfffff
                axes=exact(p,12)
            elif k==b'G' and not PAD: keys=int.from_bytes(exact(p,4),'little')
            elif k==b'T':
                contacts=exact(p,1)[0]
                if contacts>5: raise ValueError('Touch count')
                fingers=touches(exact(p,contacts*5),bar)
                if not contacts: toggle=False
                if fingers & (1<<31) and not toggle:
                    toggle=True
                    bar=not bar
                    dirty=True
                if toggle: fingers=0
            else: raise ValueError('P4 input')
            mask=keys|fingers
            if PAD:
                if bar:
                    info="BTN %05X   L %d %d   R %d %d   LT %d   RT %d"%((keys,)+struct.unpack("<4h2H",axes))
                    if info!=diag: dirty=True
                    diag=info
                if channel is not None:
                    try:
                        channel.sendall(f"PAD {mask} {axes.hex()}\n".encode())
                        continue
                    except OSError:
                        if not DEBIAN or os.getenv('PG_INPUT')!='auto': raise
                        channel.close()
                        channel=None
                        print('Perte virtio, clavier VNC',flush=True)
                if not DEBIAN:
                    print("PAD",mask,axes.hex(),flush=True)
                    continue
                last_input=time.monotonic()
                wanted=mapped_keys(mask,axes)
                if last_keys!=keys or held!=wanted:
                    print(f'P4 BTN={keys:05X} TOUCH={fingers:08X} VNC={sorted(wanted)}',flush=True)
                    last_keys=keys
                for sym in sorted(held-wanted)+sorted(wanted-held):
                    v.sendall(struct.pack('>BB2xI',4,sym in wanted,sym))
                held=wanted
                continue
            if mask&8 and not prev&8:
                game=not game
                dirty=True
            prev=mask
            wanted={sym for bit,sym in (GAME if game else MENU).items() if mask&(1<<bit)}
            if mask&(1<<10): wanted.add(0xff1b)
            for sym in sorted(held-wanted)+sorted(wanted-held):
                v.sendall(struct.pack('>BB2xI',4,sym in wanted,sym))
            held=wanted
    finally:
        if PAD and not DEBIAN and channel is None: print("PAD",0,bytes(12).hex(),flush=True)
        for sym in held:
            v.sendall(struct.pack('>BB2xI',4,0,sym))

if __name__=='__main__':
    ip=ipaddress.IPv4Address(os.environ['PANEL'])
    if not ip.is_private or ip.is_loopback or ip.is_unspecified: raise SystemExit('Adresse LAN requise')
    while True:
        try:
            with socket.create_connection(('127.0.0.1',5995 if DEBIAN else 5996 if LAKKA else 5998),3) as v, socket.create_connection((str(ip),5011 if PAD else 5010),3) as p:
                if DEBIAN and PAD:
                    with socket.create_connection(('127.0.0.1',15061),3) as channel:
                        session(v,p,channel)
                else:
                    session(v,p)
        except (EOFError,OSError,ValueError) as err:
            print('Reconnexion',repr(err),flush=True)
            time.sleep(3)
