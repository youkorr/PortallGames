"""PYTHONPATH=server python batocera/test_delta.py"""
import os
os.environ.update(PANEL_MODE='waveshare',PG_DELTA='1')
from bridge import *
import random
rng=random.Random(42)
canvas0=Image.frombytes("RGB",(WIDTH,HEIGHT),rng.randbytes(WIDTH*HEIGHT*3))
full=(0,0,WIDTH,HEIGHT)
assert region(None,canvas0)==full and region(canvas0,canvas0)==None
for x,y in [(0,0),(1023,599),(32,575),(1010,32),(520,230)]:
    frame=canvas0.copy()
    frame.putpixel((x,y),(0,0,0))
    a,b,c,d=region(canvas0,frame)
    assert a<=x<c and b<=y<d and c-a>=64 and d-b>=64
    assert (a,b,c,d)==full or all(v%16==0 for v in (a,b,c,d))
assert region(canvas0,Image.new("RGB",canvas0.size))==full
for scene in ('cursor','scroll'):
    prev=None
    baseline=delta=partial=0
    for i in range(60):
        im=Image.new("RGB",(WIDTH,HEIGHT),'#081426')
        draw=ImageDraw.Draw(im)
        for j in range(10):
            draw.text((40,60+j*48),f'Console {j}',fill='white',font_size=22)
        draw.rectangle((240+i*8,120,270+i*8,148),fill='orange')
        if scene=='scroll':
            im=ImageChops.offset(im,i*3,i*2)
        box=region(prev,im)
        msg=frame_packet(im,box,i)
        _,typ,_,x,y,w,h,k=struct.unpack('<HBBHHHHI',msg[:16])
        assert typ==3 and k>>10==len(msg)-16 and k%1024==i
        tile=Image.open(io.BytesIO(msg[16:]))
        assert tile.size==(w,h)
        if i==0: display=tile.copy()
        else: display.paste(tile,(x,y))
        ref=frame_packet(im,full,i)
        assert ImageChops.difference(Image.open(io.BytesIO(ref[16:])),display).getbbox() is None
        baseline+=len(ref)
        delta+=len(msg)
        partial+=box!=full
        prev=im
    print(scene,baseline,delta,partial)
