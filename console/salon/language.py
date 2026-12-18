"""One library session per container. Persist only the locale, never translated IDs."""
from pathlib import Path
from functools import lru_cache
from PIL import ImageFont
from ui import font

TABLE={}
for row in Path(__file__).with_name('strings.txt').read_text(encoding='utf8').splitlines():
    key,*values=row.split('|')
    if len(values)!=10 or not all(values) or key in TABLE:
        raise ValueError('Translation row '+key)
    TABLE[key]=values
CODES=TABLE['code']
NAMES=TABLE['name']
active=0

def select(code):
    global active
    active=CODES.index(code) if code in CODES else 0

def t(key):
    return TABLE[key][active]

@lru_cache(maxsize=32)
def japanese(pt,bold):
    weight='Bold' if bold else 'Regular'
    return ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-'+weight+'.ttc',pt,index=0)

def face(text,size,bold=True):
    return japanese(size,bold) if any(ord(c)>=0x3000 for c in text) else font(size,bold)

def label(d,xy,text,size,color='#f4f8ff',bold=False,anchor='lm',limit=0):
    text=' '.join(text.split())
    f=face(text,size,bold)
    if limit and f.getlength(text)>limit:
        while size>14 and f.getlength(text)>limit:
            size-=1
            f=face(text,size,bold)
        if f.getlength(text)>limit:
            lo,hi=0,len(text)
            while lo<hi:
                mid=(lo+hi+1)//2
                if f.getlength(text[:mid]+'…')<=limit:
                    lo=mid
                else:
                    hi=mid-1
            text=text[:lo]+'…'
    d.text(xy,text,font=f,fill=color,anchor=anchor)
