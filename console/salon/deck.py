"""Tablet library and settings. All menu coordinates are shared with the touch map."""
from functools import lru_cache
import random

from PIL import Image, ImageDraw, ImageOps, ImageFilter
from ui import View, font, center
import language as lang
from language import label, face, t
from library import SYSTEMS

NIGHT = '#090f1d'
PANEL = '#18243b'
MIST = '#b4c4d9'
MINT = '#62f5d1'
WHITE = '#f6f9ff'
GOLD = '#ffcb68'
PALETTES = [
    ('#0b1449','#155ea8','#71fcde','#3c88a5','#244172','#101b45'),
    ('#180f42','#944590','#ffbc75','#8c497e','#492b63','#211839'),
    ('#13285b','#24609c','#ffa99d','#856e99','#334476','#1b2342'),
    ('#0c243f','#146574','#fff0ad','#2c8887','#195765','#112941'),
]

@lru_cache(maxsize=4)
def wallpaper(number):
    # Painted at 2x to keep the horizon and diagonal trails smooth after scaling.
    sky,mid,sun,far,near,ground=PALETTES[number]
    canvas=Image.new('RGB',(1800,800))
    d=ImageDraw.Draw(canvas)
    rng=random.Random(631+number)
    def rgb(value):
        return bytes.fromhex(value[1:])
    for lo,hi,c1,c2 in ((0,360,sky,mid),(360,590,mid,sun),(590,800,sun,ground)):
        for y in range(lo,hi):
            k=(y-lo)/(hi-lo)
            d.line((0,y,1800,y),tuple(round(a+(b-a)*k) for a,b in zip(rgb(c1),rgb(c2))))
    for _ in range(250):
        x,y=rng.randint(0,1799),rng.randint(0,410)
        r=rng.choice([1,1,1,2,3])
        d.ellipse((x-r,y-r,x+r,y+r),'#c9f3ff')
    cx,cy,r=1255,365,221
    if number==0:
        d.ellipse((cx-r,cy-r,cx+r,cy+r),sun)
        d.ellipse((cx-r+13,cy-r-5,cx+r+40,cy+r-21),'#2345a0')
        d.ellipse((cx-r+24,cy-r-4,cx+r+55,cy+r-72),'#242c77')
        d.arc((cx-387,cy-68,cx+387,cy+74),1,170,fill='#66dcec',width=6)
        for x,y,z in [(808,305,5),(1003,234,3),(1457,93,2),(1514,243,2)]:
            d.polygon([(x,y-z),(x+50*z,y-24*z),(x+5*z,y+z),(x,y+z)],'#54cfff')
            d.line((x,y,x+29*z,y-13*z),WHITE,z)
            d.ellipse((x-2*z,y-2*z,x+2*z,y+2*z),WHITE)
    else:
        for dy in range(-r,r):
            if dy>15 and dy%34<dy//13:
                continue
            dr=int((r*r-dy*dy)**.5)
            d.line((cx-dr,cy+dy,cx+dr,cy+dy), (255,234-(dy+r)//4,169-(dy+r)//8))
    for j,c in enumerate((far,near,ground)):
        pts=[]
        for x in range(-60,1930,65):
            y=int(575+62*j-min(600,abs(x-1210))*rng.uniform(.18,.57)-rng.randrange(8,87))
            pts.append((x,y))
        d.polygon(pts+[(1900,800),(-20,800)],c)
        for (x,y),(xx,yy) in zip(pts,pts[1:]):
            if yy<y:
                d.polygon([(x,y),(xx,yy),(xx-40,yy+88),(x-34,y+65)],near if j==0 else ground)
                d.line((x,y,xx,yy),sun,3)
    if number:
        d.polygon([(1184,600),(1230,600),(1670,800),(746,800)],NIGHT)
        for i in [1,2,3,4,5]:
            y=600+6*i*i
            d.line((1207,y,1207,y+i*7),sun,i*3)
        for x,u in [(1184,750),(1230,1670)]:
            d.line((x,600,u,800),sun,6)
    else:
        for x,y,r in [(1020,493,38),(1612,337,23),(1132,342,17),(1325,73,9)]:
            d.polygon([(x,y-r),(x+r//2,y),(x,y+r),(x-r//2,y)],MINT)
            d.polygon([(x,y-r),(x+r//2,y),(x,y+r)],WHITE)
    return canvas.resize((1125,500),Image.Resampling.LANCZOS)


def crop(im,size):
    return ImageOps.fit(im,size,method=Image.Resampling.LANCZOS,centering=(.65,.45))


def round_paste(image,art,x,y,radius):
    w,h=art.size
    mask=Image.new('L',(w,h))
    ImageDraw.Draw(mask).rounded_rectangle((0,0,w-1,h-1),radius,fill=255)
    image.paste(art,(x,y),mask)


def backdrop(game):
    return wallpaper(0 if game.uid=='@demo' else 1+sum(game.title.encode())%3)


def lines(title,pt,width,rows):
    if any(ord(c)>=0x3000 for c in title):
        out=['']
        for c in title:
            if face(title,pt).getlength(out[-1]+c)>width:
                if len(out)==rows:
                    out[-1]=out[-1][:-1]+'…'
                    break
                out.append('')
            out[-1]+=c
        return out
    words=title.split()
    out=[]
    while words and len(out)<rows:
        s=words.pop(0)
        while words and face(title,pt).getlength(s+' '+words[0])<width:
            s+=' '+words.pop(0)
        out.append(s)
    if words:
        out[-1]+='…'
    return out


def video(cfg):
    """The video profile's name and its line of help."""
    if cfg.get('small') or not cfg.get('sharp'):
        return t('fast' if cfg.get('small') else 'native'),t('restart')
    return t('sharp'),t('sharphelp')


class Deck(View):
    def __init__(self,size,covers):
        super().__init__(size)
        self.covers=covers
        w,h=size
        self.tall=w/h < 1.28
        self.canvas=(700,round(700*h/w)) if self.tall else (round(600*w/h),600)
        if self.tall:
            self.canvas=(700,max(780,min(1340,self.canvas[1])))
        self.units=self.canvas
        self.slots=3 if self.tall else max(3,min(6,(self.canvas[0]-128)//182))

    def hits(self,points):
        for x,y in points:
            x=x*self.units[0]//self.size[0]
            y=y*self.units[1]//self.size[1]
            for name,(l,t,r,b) in self.targets.items():
                if l<=x<r and t<=y<b:
                    yield name

    def play(self,*args):
        self.units=(1024,600)
        return super().play(*args)

    def pause(self,im,selection):
        self.units=(1024,600)
        self.targets.clear()
        im=Image.blend(im,Image.new('RGB',im.size,NIGHT),.78)
        card=Image.new('RGB',(458,302),PANEL)
        d=ImageDraw.Draw(card)
        label(d,(229,48),t('pause'),31,WHITE,True,'mm')
        for n,key in enumerate(('resume','leave')):
            y=90+80*n
            box=(24,y,434,y+64)
            self.targets[key]=(307,149+y,717,213+y)
            d.rounded_rectangle(box,13,MINT if n==selection else NIGHT)
            label(d,center(box),t(key),22,NIGHT if n==selection else WHITE,True,'mm',394)
        label(d,(229,265),f"A {t('ok')}   •   B {t('resume')}",17,MIST,True,'mm',430)
        w,h=self.size
        im.paste(card.resize((458*w//1024,302*h//600)),(283*w//1024,149*h//600))
        return im

    def key(self,d,name,box,text,pt=18,active=False,fg=WHITE):
        self.targets[name]=box
        d.rounded_rectangle(box,14,MINT if active else PANEL)
        label(d,center(box),text,pt,NIGHT if active else fg,True,'mm',box[2]-box[0]-10)

    def art(self,g):
        return self.covers.local(g,self.covers.generation)

    def header(self,im,d,lib):
        w,h=im.size
        im.paste(self.logo,(23,17),self.logo)
        if w>=925 or self.tall:
            label(d,(77,40),'PortallGames',23,WHITE,True)
        x=w-211
        self.key(d,'import',(x,17,x+124,63),'+ '+t('add'),17)
        if lib.unresolved:
            d.ellipse((x+111,15,x+126,30),GOLD)
        self.key(d,'settings',(w-76,17,w-23,63),'⚙',26)
        y=105 if self.tall else 40
        mid=w//2 if self.tall else (w-6)//2 if w>=925 else (w-124)//2
        step=175 if self.tall else min(143,(w-(488 if w>=925 else 330))//3)
        for i,tab in enumerate((t('games'),t('favs'),t('recent'))):
            xc=mid+(i-1)*step
            self.targets[f'tab:{i}']=(xc-step//2,y-28,xc+step//2,y+29)
            label(d,(xc,y),tab,17 if step<118 else 20,MINT if i==lib.tab else MIST,True,'mm',step-4)
            if i==lib.tab:
                d.rounded_rectangle((xc-24,y+22,xc+24,y+25),2,MINT)

    def hero(self,im,d,g,lib,top,bottom):
        width=im.width-48
        height=bottom-top
        cover=self.art(g)
        art=backdrop(g) if cover is None else cover
        tall=self.tall
        if tall:
            bg=crop(art,(width,height))
            shade=Image.linear_gradient('L').resize((width,height)).point(lambda n:min(255,max(0,int((n-60)*2.3))))
        else:
            bg=crop(art,(width,height))
            shade=Image.linear_gradient('L').rotate(-90).resize((width,height)).point(lambda n:min(255,max(0,int((n-54)*1.7))))
        if cover is not None:
            bg=bg.filter(ImageFilter.GaussianBlur(14))
            bg=Image.blend(bg,Image.new('RGB',bg.size,NIGHT),.40)
        bg=Image.composite(Image.new('RGB',bg.size,'#152743'),bg,shade)
        if cover is not None:
            poster=ImageOps.contain(cover,(width-48,height-230) if tall else (int(width*.41),height-26),Image.Resampling.LANCZOS)
            cx=width//2 if tall else int(width*.76)
            round_paste(bg,poster,cx-poster.width//2,13 if tall else (height-poster.height)//2,10)
        round_paste(im,bg,24,top,24)
        x=52
        y=bottom-186 if tall else top+41
        info=t('demo')+' / NES' if g.uid=='@demo' else g.system.upper()+'   /   '+g.path.suffix[1:].upper()
        label(d,(x,y),info,16,MINT,True)
        text_width=width-50 if tall else int(width*.50)
        pt=34 if tall else min(48,int(width*.055))
        rows=2 if tall else 3
        while pt>25 and face(g.title,pt).getlength(g.title)>text_width*rows*.90:
            pt-=2
        for j,s in enumerate(lines(g.title,pt,text_width,rows)):
            label(d,(x,y+18+pt//2+j*(pt+3)),s,pt,WHITE,True,limit=text_width)
        if g.uid=='@demo' and not tall:
            label(d,(x,y+111),t('catch'),18,MIST,limit=text_width)
        self.key(d,'play',(x,bottom-80,x+197,bottom-25),'▶ '+t('play'),21,True)
        fav=g.uid in lib.favorites
        self.key(d,'fav',(x+210,bottom-80,x+273,bottom-25),'★' if fav else '☆',28,False,GOLD if fav else WHITE)

    def strip(self,im,d,lib,y):
        w=im.width
        total=len(lib.games)
        count=min(total,self.slots)
        first=lib.pos//self.slots*self.slots
        label(d,(26,y+14),(t('library'),t('favs'),t('recent'))[lib.tab],19,WHITE,True)
        label(d,(w-28,y+14),f'{lib.pos+1}  /  {total}',16,MIST,True,'rm')
        left=77 if total>self.slots else 26
        if total>self.slots:
            for name,x,arrow in [('page_back',19,'‹'),('page_next',w-62,'›')]:
                self.key(d,name,(x,y+43,x+43,y+143),arrow,33)
        step=min(238,(w-left*2+12)//max(1,count))
        for i,game in enumerate(lib.games[first:first+count]):
            x=left+step*i
            right=x+step-12
            at=y+38
            self.targets[f'row:{first+i}']=(x,at,right,at+106)
            focus=first+i==lib.pos
            d.rounded_rectangle((x,at,right,at+106),14,PANEL,MINT if focus else '#263751',3 if focus else 1)
            pic=self.art(game)
            thumb=crop(pic if pic is not None else backdrop(game),(right-x-10,63))
            round_paste(im,thumb,x+5,at+5,10)
            sys=game.system if len(game.system)<=11 else game.platform.upper()
            sw=min(right-x-19,int(font(12,True).getlength(sys))+16)
            d.rounded_rectangle((x+11,at+11,x+11+sw,at+33),7,NIGHT)
            label(d,(x+18,at+22),sys,12,WHITE,True,limit=sw-9)
            if game.uid in lib.favorites:
                label(d,(right-20,at+49),'★',21,GOLD,True,'mm')
            label(d,(x+12,at+85),game.title,16,MINT if focus else WHITE,True,limit=right-x-22)

    def panel(self,d,lib,state):
        w,h=self.canvas
        page=state.page
        label(d,(32,49),t(page),31,WHITE,True,limit=w-210)
        self.key(d,'back',(w-170,23,w-28,76),'‹ '+t('back'),19)
        d.line((30,94,w-30,94),'#2d425e',2)

        def row(n,title,desc,value):
            at=150+n*108
            box=(30,at,w-30,at+93)
            self.targets['option:'+str(n)]=box
            d.rounded_rectangle(box,17,PANEL,MINT if state.option==n else None,2)
            label(d,(51,at+29),title,21,WHITE,True,limit=w-282)
            label(d,(w-55,at+29),value,18,MINT,True,'rm',180)
            label(d,(51,at+63),desc,16,MIST,limit=w-104)

        if page=='language':
            for n,name in enumerate(lang.NAMES):
                x=30+(n%2)*(w-46)//2
                y=116+(n//2)*85
                self.key(d,'locale:'+str(n),(x,y,x+(w-74)//2,y+71),name,23,state.option==n)
        elif page=='pads':
            label(d,(33,122),t('padhelp'),18,MIST,limit=w-67)
            for i,ident,buttons,values in state.players.readings():
                y=150+i*97
                live=ident is not None or (not i and not state.players.multi)
                d.rounded_rectangle((30,y,w-30,y+86),15,PANEL)
                label(d,(49,y+43),f'P{i+1}',26,MINT if live else MIST,True)
                if live:
                    name='%04X:%04X'%ident if ident else 'PG2'
                    label(d,(118,y+25),name,17,MIST,True)
                    label(d,(260,y+25),buttons,20,GOLD,True,limit=w-316)
                    coords='L (%d, %d)     R (%d, %d)     LT %d     RT %d'%values
                    label(d,(118,y+59),coords,18,WHITE,limit=w-168)
                else:
                    label(d,(118,y+43),t('inactive'),18,MIST)
        elif page=='import':
            label(d,(33,123),t('frompc'),18,MIST,limit=w-66)
            row(0,t('library'),t('drop'),'↻ '+t('scan'))
            if lib.unresolved:
                path,choices=lib.unresolved[state.index]
                row(1,path.name,t('file'),f'‹  {state.index+1} / {len(lib.unresolved)}  ›')
                row(2,t('console'),t('choose_console'),'‹ '+SYSTEMS[choices[state.choice]][0]+' ›')
                self.key(d,'associate',(35,483,w-35,541),t('confirm'),20,state.option==3)
            else:
                row(1,t('multi'),t('cue'),'psx, saturn…')
                row(2,t('sorted'),t('local'),str(len(lib.all)-1))
                if lib.ignored:
                    label(d,(39,503),f"{t('skipped')} · {lib.ignored}",18,GOLD,limit=w-76)
                self.targets.pop('option:1')
                self.targets.pop('option:2')
        else:
            label(d,(33,122),f"{t('display')} {state.panel[0]} × {state.panel[1]}   /   {t('stream')} {state.size[0]} × {state.size[1]}",18,MIST,True,limit=w-66)
            for n,(name,value,hint) in enumerate((
                ('language',t('name')+'  ›',''),
                ('pads',t('test')+'  ›',''),
                ('profile',*video(lib.cfg)),
                ('online',t('on' if lib.cfg.get('online') else 'off'),t('privacy')),
                ('audio',t('on' if lib.cfg.get('audio') else 'off'),t('audiohelp')))):
                y=146+n*80
                self.targets['option:'+str(n)]=(30,y,w-30,y+71)
                d.rounded_rectangle((30,y,w-30,y+71),14,PANEL,MINT if state.option==n else None,2)
                center_y=y+(22 if hint else 36)
                label(d,(50,center_y),t(name),21,WHITE,True,limit=w-304)
                label(d,(w-50,center_y),value,19,MINT,True,'rm',190)
                if hint:
                    label(d,(50,y+50),hint,16,MIST,limit=w-100)

    def home(self,lib,state):
        self.units=self.canvas
        self.targets.clear()
        im=Image.new('RGB',self.canvas,NIGHT)
        d=ImageDraw.Draw(im)
        w,h=im.size
        if state.page:
            self.panel(d,lib,state)
        else:
            self.header(im,d,lib)
            if lib.current:
                self.hero(im,d,lib.current,lib,148 if self.tall else 81,h-222)
                self.strip(im,d,lib,h-205)
            else:
                label(d,(w//2,h//2-56),t('emptyfav' if lib.tab==1 else 'emptyrec'),29,WHITE,True,'mm')
                self.key(d,'back',(w//2-140,h//2,w//2+140,h//2+62),t('games'),21,True)
        d.line((24,h-46,w-24,h-46),'#20304a')
        if state.page=='pads':
            text=t('legacy') if not state.players.multi else 'P1  /  P2  /  P3  /  P4'
            label(d,(w//2,h-23),text,16,MIST,True,'mm',w-50)
        elif state.notice:
            label(d,(w//2,h-23),state.notice,16,GOLD,True,'mm',w-50)
        elif state.page:
            label(d,(w//2,h-23),f"↕ {t('choose')}  •  A {t('ok')}  •  B {t('back')}",16,MIST,True,'mm')
        else:
            hints=f"← → {t('choose')}  •  L/R {t('tabs')}  •  A {t('play')}  •  Y {t('fav')}  •  X {t('scan')}  •  L+R {t('pause')}"
            label(d,(w//2,h-23),hints,14 if w<860 else 16,MIST,True,'mm',w-36)
        return im.resize(self.size,Image.Resampling.LANCZOS) if im.size!=self.size else im
