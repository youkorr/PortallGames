# Dessin original de l’icône PortallRetro. Exécuter depuis ce dossier : python3 icon.py
import math
from PIL import Image, ImageDraw, ImageFilter
import importlib.util
spec=importlib.util.spec_from_file_location('mk','pixels.py'); mk=importlib.util.module_from_spec(spec)
import sys; sys.argv=['x']
src=open('pixels.py').read().split('for name,f in')[0]; exec(src, mk.__dict__)
S=mk.S; N=mk.N; BG=mk.BG

def portal(ring=(98,108,128,255), accent=(255,138,61,255), studs=6):
    im,d=mk.tile()
    c=N/2
    # Glowing centre: radial gradient with soft ripples (generic portal, no glyphs or chevrons).
    glow=Image.new('RGBA',(N,N),(0,0,0,0)); g=ImageDraw.Draw(glow)
    R=29*S
    for i in range(R,0,-S):
        t=i/R
        col=(int(20+40*(1-t)), int(90+140*(1-t)), int(200+55*(1-t)), 255)
        g.ellipse((c-i,c-i,c+i,c+i),fill=col)
    for k in (8,15,22):
        g.ellipse((c-k*S,c-k*S,c+k*S,c+k*S),outline=(170,235,255,90),width=S)
    im.alpha_composite(glow)
    d=ImageDraw.Draw(im)
    # Ring with notches.
    d.ellipse((c-39*S,c-39*S,c+39*S,c+39*S),outline=ring,width=9*S)
    for a in range(0,360,15):
        r=math.radians(a); x0=c+30*S*math.cos(r); y0=c+30*S*math.sin(r); x1=c+38*S*math.cos(r); y1=c+38*S*math.sin(r)
        d.line((x0,y0,x1,y1),fill=(70,78,96,255),width=S)
    # Studs evenly spaced (not chevrons).
    for i in range(studs):
        r=math.radians(-90+i*360/studs)
        x=c+34.5*S*math.cos(r); y=c+34.5*S*math.sin(r)
        d.ellipse((x-3.2*S,y-3.2*S,x+3.2*S,y+3.2*S),fill=accent)
    mk.pad(d,44,45,2,(244,235,221,255),(18,20,28,255),(255,77,109,255),(46,230,168,255))
    return im

big=portal(); small=big.resize((88,88),Image.LANCZOS); small.save('portallretro-C.png')
a=Image.open('portallretro-A.png')
sheet=Image.new('RGBA',(620,420),(236,236,240,255)); d=ImageDraw.Draw(sheet)
for i,(label,ic) in enumerate((('PortallRetro C (anneau)',small),('PortallRetro A',a))):
    x=i*310+20; b=ic.resize((264,264),Image.LANCZOS)
    sheet.paste(b,(x,20),b); sheet.paste(ic,(x+88,300),ic); d.text((x+70,395),label,fill=(30,30,30,255))
sheet.save('apercu-anneau.png')
