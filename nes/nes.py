"""Small Libretro NES frontend for PortallGames PAPP 0.1.0."""
import ctypes as c
import os, io, time, socket, struct
from pathlib import Path
from PIL import Image, ImageDraw
from server import exact, packet

class Game(c.Structure):
    _fields_=[('path',c.c_char_p),('data',c.c_void_p),('size',c.c_size_t),('meta',c.c_char_p)]

core=c.CDLL('/usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so')
U,P,S=c.c_uint,c.c_void_p,c.c_size_t
callbacks=[]
fmt=0
system_dir=c.create_string_buffer(b"/app")
frame=None
buttons=0
def bind(name,ret,*args):
    def register(fn):
        cb=c.CFUNCTYPE(ret,*args)(fn)
        callbacks.append(cb)
        getattr(core,'retro_set_'+name)(cb)
        return fn
    return register

@bind('environment',c.c_bool,U,P)
def environment(cmd,data):
    global fmt
    if cmd==9:
        P.from_address(data).value=c.addressof(system_dir)
        return True
    if cmd==10:
        val=U.from_address(data).value
        if val in (0,1,2):
            fmt=val
            return True
    if cmd==3:
        c.c_bool.from_address(data).value=True
        return True
    return False

@bind('video_refresh',None,P,U,U,S)
def video(ptr,w,h,pitch):
    global frame
    if ptr and w<=1024 and h<=1024:
        raw=c.string_at(ptr,h*pitch)
        frame=Image.frombytes('RGB',(w,h),raw,'raw',('BGR;15','BGRX','BGR;16')[fmt],pitch,1)

@bind('audio_sample',None,c.c_int16,c.c_int16)
def sample(l,r): pass
@bind('audio_sample_batch',S,P,S)
def batch(data,n): return n
@bind('input_poll',None)
def poll(): pass
@bind('input_state',c.c_int16,U,U,U,U)
def state(port,dev,index,key):
    if port or dev!=1 or key>=16: return 0
    return int(bool(buttons & (1<<key)))

def load(path):
    if not 16<=path.stat().st_size<=16777216: raise ValueError('Taille ROM')
    data=path.read_bytes()
    if not data.startswith(b'NES\x1a'): raise ValueError('Format iNES requis')
    buf=c.create_string_buffer(data)
    game=Game(bytes(path),c.cast(buf,P),len(data),None)
    core.retro_init()
    core.retro_load_game.restype=c.c_bool
    if not core.retro_load_game(c.byref(game)): raise ValueError('ROM refusée par Nestopia')
    core.retro_set_controller_port_device(0,1)
    print('Nestopia / Libretro • ROM chargée',path.name)
    return game,buf

# D-pad on left, select/start in centre, B/A on right.
def controls(keys,points):
    mask=0
    for bit,retro in [(0,8),(1,0),(8,2),(9,3),(16,4),(17,5),(18,6),(19,7)]:
        if keys>>bit&1: mask|=1<<retro
    for x,y in points:
        if x<128:
            dx,dy=x-64,y-120
            if abs(dx)>=abs(dy)*.55: mask|=1<<(6 if dx<0 else 7)
            if abs(dy)>abs(dx)*.55: mask|=1<<(4 if dy<0 else 5)
        else:
            mask|=1<<(2 if x<160 else 3 if x<192 else 0 if x<256 else 8)
    return mask

def session(s):
    global buttons
    s.settimeout(4)
    if exact(s,7)!=b'S\x01C\x10A0\x00': raise ValueError('Handshake')
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    keys=buttons=n=0
    points=[]
    start=target=time.monotonic()
    print('P4 connecté • 320x240')
    while True:
        time.sleep(max(0,target-time.monotonic()))
        now=time.monotonic()
        # Emulate at NTSC speed even when the display misses a frame.
        target=max(target,now-0.05)
        while target<=now:
            core.retro_run()
            target+=1/60.0988
        if frame is None: raise ValueError('Pas de vidéo')
        im=Image.new('RGB',(320,240))
        im.paste(frame.resize((320,222),Image.Resampling.NEAREST))
        d=ImageDraw.Draw(im)
        d.rectangle((0,222,319,239),fill='#09132d')
        d.text((7,224),'  <     D-PAD     >',fill='#58efdb')
        for x,label in [(128,'SEL'),(160,'RUN'),(220,'B'),(282,'A')]:
            d.text((x,224),label,fill='#ffc545')
        b=io.BytesIO()
        im.save(b,'JPEG',quality=86,subsampling=2)
        s.sendall(packet(3,320,240,b.getvalue(),n))
        while True:
            k=exact(s,1)
            if k==b'R': break
            if k==b'G': keys=int.from_bytes(exact(s,4),'little')
            elif k==b'T':
                count=exact(s,1)[0]
                if count>5: raise ValueError('Touch count')
                points=[struct.unpack('<BHH',exact(s,5))[1:] for _ in range(count)]
            else: raise ValueError('Commande inconnue')
        buttons=controls(keys,points)
        n+=1
        if n%300==0: print('ACK/s',round(n/(time.monotonic()-start),1))

if __name__=='__main__':
    panel=os.environ['PANEL']
    root=Path('/roms')
    name=os.getenv('ROM','')
    files=sorted(p for p in root.glob('*') if p.is_file() and p.suffix.lower()=='.nes' and not p.is_symlink())
    path=next((p for p in files if p.name==name),None) if name else next(iter(files),Path('/app/Comete.nes'))
    if not path: raise SystemExit('ROM absente')
    keep=load(path)
    while True:
        try:
            with socket.create_connection((panel,5010),3) as sock: session(sock)
        except (OSError,ValueError,EOFError) as err:
            print('Attente P4',repr(err))
            time.sleep(3)
