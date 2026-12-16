"""PortallGames 0.1.0 — Orbite, interactive JPEG latency test."""
import io, ipaddress, math, os, socket, struct, time
from PIL import Image, ImageDraw

def packet(kind,w,h,body,n):
    return struct.pack('<HBBHHHHI',0,kind,0,0,0,w,h,len(body)<<10|n%1024)+body

def exact(s,n):
    b=bytearray()
    while len(b)<n:
        chunk=s.recv(n-len(b))
        if not chunk: raise EOFError
        b.extend(chunk)
    return bytes(b)

def tone(right):
    samples=[]
    for i in range(3840):
        v=int(3200*math.sin(math.pi*i/3840)*math.sin(math.tau*660*i/48000))
        samples.append(struct.pack('<hh',0,v) if right else struct.pack('<hh',v,0))
    return packet(16,2,48000,b''.join(samples),0)

def session(s,w,h,fps):
    s.settimeout(4)
    if exact(s,7)!=b'S\x01C\x10A0\x00': raise ValueError('Handshake')
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    x,y,score,keys,touch,n=.5,0,0,0,None,0
    start=prev=report=time.monotonic()
    ticks=0
    sound=False
    print('Connecté',w,h,fps,flush=True)
    while True:
        now=time.monotonic()
        dt=min(now-prev,.1)
        prev=now
        if touch is not None: x=touch/w
        else: x+=dt*(bool(keys&524288)-bool(keys&262144))*.8
        x=max(.055,min(.945,x))
        y+=dt*.58
        target=.5+.38*math.sin(1.7*(now-start))
        if y>=1:
            if abs(target-x)<.09:
                score+=1
                sound=True
            y=0
        im=Image.new('RGB',(w,h),'#09132d')
        d=ImageDraw.Draw(im)
        for j in range(85):
            a,b=j*73%w,(j*127+int((now-start)*(30+j%70)))%h
            d.line((a,b,a,b+2),'#426698')
        a,b=int(w*target),int(h*(.19+.69*y))
        d.ellipse((a-6,b-6,a+6,b+6),'#ffbc44')
        a,b=int(w*x),int(.88*h)
        d.polygon([(a-16,b+9),(a,b-9),(a+16,b+9),(a,b+5)],'#45ffdf')
        d.text((10,32),f'ORBIT  /  {score:03}     {w} x {h}',fill='white')
        buf=io.BytesIO()
        im.save(buf,'JPEG',quality=78,subsampling=2)
        if sound and os.getenv('AUDIO','1')=='1': s.sendall(tone(x>.5))
        sound=False
        s.sendall(packet(3,w,h,buf.getvalue(),n))
        deadline=time.monotonic()+4
        while True:
            if time.monotonic()>deadline: raise TimeoutError
            kind=exact(s,1)
            if kind==b'R': break
            if kind==b'G':
                new=int.from_bytes(exact(s,4),'little')
                sound|=bool(new&1 and not keys&1)
                keys=new
            elif kind==b'T':
                count=exact(s,1)[0]
                if count>5: raise ValueError('Touch count')
                data=exact(s,count*5)
                touch=int.from_bytes(data[1:3],'little') if count else None
            else: raise ValueError('Input')
        n+=1
        ticks+=1
        if now-report>=5:
            print('ACK/s %.1f  score %d'%(ticks/(now-report),score),flush=True)
            report,ticks=now,0
        time.sleep(max(0,now+1/fps-time.monotonic()))

if __name__=='__main__':
    ip=ipaddress.IPv4Address(os.environ['PANEL'])
    if not (ip.is_private and not ip.is_unspecified and not ip.is_multicast): raise SystemExit('IP locale requise')
    w,h=map(int,os.getenv('SIZE','320x240').split('x'))
    fps=int(os.getenv('FPS','60'))
    if (w,h) not in [(320,240),(480,272),(640,360),(640,480),(800,480)] or not 1<=fps<=60: raise SystemExit('SIZE/FPS invalide')
    while True:
        try:
            with socket.create_connection((str(ip),5010),3) as s: session(s,w,h,fps)
        except (OSError,ValueError,EOFError) as err:
            print('En attente',ip,repr(err),flush=True)
            time.sleep(3)
