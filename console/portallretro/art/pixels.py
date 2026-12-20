# Fonctions de dessin partagées par icon.py. La fin du fichier sert seulement aux aperçus.
from PIL import Image, ImageDraw
S=4; N=88*S
BG=(18,20,28,255)

def tile():
    im=Image.new('RGBA',(N,N),(0,0,0,0)); d=ImageDraw.Draw(im)
    d.rounded_rectangle((0,0,N-1,N-1),radius=18*S,fill=BG)
    return im,d

def pad(d,cx,cy,u,body,dark,b1,b2):
    # Pixel gamepad, u = pixel size in final pixels
    P=lambda x,y,w,h,c: d.rectangle(((cx+x*u)*S,(cy+y*u)*S,(cx+(x+w)*u)*S-1,(cy+(y+h)*u)*S-1),fill=c)
    P(-9,-3,18,7,body); P(-8,-4,16,1,body); P(-8,4,16,1,body)      # body with clipped corners
    P(-10,-2,1,5,body); P(9,-2,1,5,body)
    P(-11,0,1,5,body); P(10,0,1,5,body); P(-10,3,3,3,body); P(7,3,3,3,body)  # grips
    P(-7,-1,5,1,dark); P(-5,-3,1,5,dark)                            # D-pad
    P(3,-1,2,2,b1); P(6,-3,2,2,b2)                                   # buttons
    P(-1,-2,2,1,dark)                                                # select

def arch(d,x0,y0,x1,y1,width,color):
    r=(x1-x0)//2
    d.rounded_rectangle((x0*S,y0*S,x1*S,y1*S),radius=r*S,outline=color,width=width*S)
    d.rectangle(((x0)*S,(y0+r)*S,(x1)*S,(y1)*S),outline=color,width=width*S)
    d.rectangle(((x0+width)*S,(y0+r)*S,(x1-width)*S,(y1-width)*S),fill=BG)
    d.rounded_rectangle(((x0+width)*S,(y0+width)*S,(x1-width)*S,(y1-width)*S),radius=(r-width)*S,fill=BG)

def variant_a():
    im,d=tile()
    arch(d,18,10,70,78,4,(255,138,61,255))
    d.rectangle((12*S,74*S,76*S,78*S-1),fill=(255,138,61,255))
    pad(d,44,50,2,(244,235,221,255),BG,(255,77,109,255),(46,230,168,255))
    return im

def variant_b():
    im,d=tile()
    d.rounded_rectangle((12*S,16*S,76*S,66*S),radius=8*S,outline=(255,176,59,255),width=4*S)
    for y in range(20,64,4):   # scanlines inside the screen
        d.rectangle((16*S,y*S,72*S,y*S+S-1),fill=(30,33,46,255))
    pad(d,44,41,2,(244,235,221,255),BG,(255,77,109,255),(46,230,168,255))
    d.rectangle((30*S,70*S,58*S,74*S-1),fill=(255,176,59,255))
    return im

for name,f in (('A',variant_a),('B',variant_b)):
    big=f(); small=big.resize((88,88),Image.LANCZOS)
    small.save(f'portallretro-{name}.png')
# Comparison sheet: existing icons, then A and B, each at 3x, plus 1x previews.
old=Image.open('/home/user/PortallGames/console/community/portallgames/icon.png').convert('RGBA')
por=Image.open('/tmp/claude-0/s/785134537316/scratchpad/gil/community/portall/icon.png').convert('RGBA')
items=[('PortallGames',old),('Portall',por),('PortallRetro A',Image.open('portallretro-A.png')),('PortallRetro B',Image.open('portallretro-B.png'))]
W=4*300; sheet=Image.new('RGBA',(W,420),(236,236,240,255)); d=ImageDraw.Draw(sheet)
for i,(label,ic) in enumerate(items):
    x=i*300+18
    sheet.paste(ic.resize((264,264),Image.LANCZOS),(x,20),ic.resize((264,264),Image.LANCZOS))
    sheet.paste(ic,(x+88,300),ic)
    d.text((x+90,395),label,fill=(30,30,30,255))
sheet.save('apercu.png')
