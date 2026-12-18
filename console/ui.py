"""A French 1024×600 library, with touch targets shared by drawing and hit testing."""
from functools import lru_cache
import random

from PIL import Image, ImageDraw, ImageFont, ImageOps

from library import APP

BG = "#09101f"
PANEL = "#131f33"
INK = "#f4f8ff"
CYAN = "#4aefe6"
MUTED = "#a3b3cb"
YELLOW = "#ffcf69"
ACCENTS = {"psp":"#71dbff", "psx":"#819aff", "nes":"#ff897f", "gb":"#ace386",
           "snes":"#ae9aff", "gba":"#b997ff", "nds":"#6be8bb", "megadrive":"#55acf9"}


@lru_cache(maxsize=32)
def font(size, bold=False):
    return ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans" +
                              ("-Bold" if bold else "") + ".ttf", size)


def label(d, xy, text, size, color=INK, bold=False, anchor="lm", limit=0):
    face = font(size, bold)
    text = " ".join(text.split())
    if limit and face.getlength(text) > limit:
        while text and face.getlength(text + "…") > limit:
            text = text[:-1]
        text += "…"
    d.text(xy, text, font=face, fill=color, anchor=anchor)


def center(box):
    a, b, c, e = box
    return (a+c)//2, (b+e)//2


@lru_cache(maxsize=2)
def landscape(space):
    # A local illustration keeps the UI usable without artwork or external scraping.
    im = Image.new("RGB", (996, 460))
    d = ImageDraw.Draw(im)
    rng = random.Random(37)
    stops = [(0, (17,24,76)), (175,(78,56,158)), (293,(250,103,127)), (460,(19,17,60))]
    if space:
        stops = [(0,(7,12,43)), (180,(19,42,110)), (290,(14,128,169)), (460,(58,22,93))]
    for (a, c), (b, e) in zip(stops, stops[1:]):
        for y in range(a,b):
            d.line((0,y,996,y),tuple(round(i+(j-i)*(y-a)/(b-a)) for i,j in zip(c,e)))
    for _ in range(130):
        x,y = rng.randrange(996), rng.randrange(230)
        r = rng.choice([1,1,1,2])
        d.ellipse((x-r,y-r,x+r,y+r), "#d8efff")
    if space:
        for x,y,r in [(119,84,38),(751,160,119)]:
            d.ellipse((x-r,y-r,x+r,y+r), "#69f4e3")
            d.ellipse((x-r+8,y-r+8,x+r+20,y+r+20), "#343579")
        for x,y in [(560,70),(430,162),(290,205)]:
            for n in range(11):
                d.line((x-n*22,y+n*8,x-n*22-24,y+n*8+9),fill=(191-15*n,250-16*n,255-9*n),width=10-n)
            d.ellipse((x-8,y-8,x+8,y+8),"white")
    else:
        for y in range(-135,136):
            if y>0 and y%23 < 3+y//20:
                continue
            r = int((135**2-y*y)**.5)
            d.line((515-r,190+y,515+r,190+y), (255,171-int(y*.5),108-int(y*.32)))
    for layer, color in enumerate(("#614590","#312762","#161637")):
        if space:
            color = ("#1c6894","#164775","#101d48")[layer]
        points = [(x, 294+layer*31-int(abs(x-500)*rng.uniform(.10,.34))-rng.randrange(40))
                  for x in range(-50,1101,50)]
        d.polygon(points+[(1100,460),(-50,460)],color)
        d.line(points, "#73f9ff" if space else "#fc7bca",width=2)
    if not space:
        for x in range(-1500,2500,100):
            d.line((510,310,x,460),"#694088",2)
        for y in (330,341,357,382,417,459):
            d.line((0,y,996,y),"#a0468a",2)
        d.polygon([(479,310),(544,310),(830,460),(152,460)],"#211938")
        for x,y in ((479,152),(544,830)):
            d.line((x,310,y,460),"#66edf9",6)
        for i in (0,1,2,3):
            y=313+10*2**i
            d.line((510,y,510,y+4*2**i), "#fbdfab",2**(i+1))
    return im.resize((498,230),Image.Resampling.LANCZOS)


def art(game):
    im = landscape(game.uid == "@demo").copy()
    for ext in (".jpg", ".png", ".jpeg"):
        cover = game.path.with_suffix(ext)
        try:
            if cover.is_symlink() or not cover.is_file() or cover.stat().st_size > 8*1024**2:
                continue
            with Image.open(cover, formats=("JPEG","PNG")) as pic:
                if pic.width*pic.height > 10000000:
                    continue
                pic.thumbnail(im.size)
                im = ImageOps.pad(pic.convert("RGB"), im.size, color="#1e2a41")
                break
        except (OSError, ValueError, Image.DecompressionBombError):
            continue
    return im


class View:
    def __init__(self, size):
        self.size = size
        self.targets = {}
        self.logo = Image.open(APP/"icon.png").convert("RGBA").resize((46,46))

    def hits(self, points):
        for x,y in points:
            x,y = x*1024//self.size[0], y*600//self.size[1]
            for name,(l,t,r,b) in self.targets.items():
                if l <= x < r and t <= y < b:
                    yield name

    def button(self, d, name, box, title, size=18, bg=PANEL, fg=INK):
        self.targets[name] = box
        d.rounded_rectangle(box, 13, bg)
        label(d, center(box), title, size, fg, True, "mm")

    def render(self, lib, notice=""):
        self.targets.clear()
        im = Image.new("RGB", (1024,600), BG)
        im.paste(self.logo, (29,19), self.logo)
        d = ImageDraw.Draw(im)
        label(d, (84,42), "PortallGames", 27, bold=True)
        for i,title in enumerate(["Mes jeux","Favoris","Récents"]):
            x = 485+i*140
            self.targets[f"tab:{i}"] = x-65,8,x+65,77
            label(d,(x,42),title,21,CYAN if i==lib.tab else MUTED,True,"mm")
            if i==lib.tab:
                d.rounded_rectangle((x-43,72,x+43,76),2,CYAN)
        self.button(d,"refresh",(852,17,995,66),"↻  Actualiser",16)
        d.line((30,84,994,84),"#21324a")
        game = lib.current
        start = lib.pos//4*4
        count = len(lib.games)
        if game:
            label(d,(34,120),"Bibliothèque",22,bold=True)
            label(d,(440,120),f"{lib.pos+1}  /  {count}",17,MUTED,True,"rm")
            for n,g in enumerate(lib.games[start:start+4],start):
                y=151+(n-start)*80
                box=(30,y,443,y+70)
                self.targets[f"row:{n}"]=box
                active=n==lib.pos
                d.rounded_rectangle(box,13,"#123449" if active else PANEL,
                                    CYAN if active else None,2)
                color = ACCENTS.get(g.platform,CYAN)
                d.rounded_rectangle((44,y+17,49,y+53),2,color)
                fav = g.uid in lib.favorites
                label(d,(64,y+23),g.title,19,INK,True,limit=335 if fav else 360)
                info = g.system + ("   •   Démo incluse" if g.uid=="@demo" else "")
                label(d,(64,y+49),info,15,color)
                if fav:
                    label(d,(414,y+35),"★",22,YELLOW,False,"mm")
            if count > 4:
                self.button(d,"prev",(30,476,228,527),"▲   Précédent",16)
                self.button(d,"next",(245,476,443,527),"▼   Suivant",16)
            d.rounded_rectangle((470,104,994,527),21,PANEL)
            mask = Image.new("L",(498,230))
            ImageDraw.Draw(mask).rounded_rectangle((0,0,497,229),15,255)
            im.paste(art(game),(483,117),mask)
            label(d,(497,373),game.system.upper(),16,ACCENTS.get(game.platform,CYAN),True)
            size = 22 if font(22,True).getlength(game.title) < 470 else 24
            words = game.title.split()
            first = ""
            while words and font(size,True).getlength((first+" "+words[0]).strip()) < 470:
                first = (first+" "+words.pop(0)).lstrip()
            if not first:
                first = words.pop(0) if words else game.platform
            label(d,(497,404),first,size,INK,True,limit=470)
            if words:
                label(d,(497,433)," ".join(words),22,INK,True,limit=470)
            else:
                extra = "Attrape les cristaux avec la croix."
                if game.uid != "@demo":
                    extra = game.path.suffix[1:].upper() + "   •   " + game.platform + "/"
                    if game.path.name != game.title + game.path.suffix:
                        extra += "   " + game.path.stem.removeprefix(game.title).strip()
                label(d,(497,434),extra,15,MUTED,limit=470)
            self.button(d,"play",(489,458,890,512),"▶   Jouer",22,CYAN,BG)
            fav = game.uid in lib.favorites
            self.button(d,"fav",(902,458,975,512),"★" if fav else "☆",28,"#243852",YELLOW if fav else INK)
        else:
            title,helptext = ("Aucun favori", "Ajoute une étoile à un jeu dans Mes jeux.") if lib.tab==1 else (
                               "Aucun jeu récent","Lance un jeu pour le retrouver ici.")
            label(d,(512,254),title,32,INK,True,"mm")
            label(d,(512,304),helptext,21,MUTED,False,"mm")
            self.button(d,"back",(389,360,635,424),"Mes jeux",21,CYAN,BG)
        d.line((30,547,994,547),"#21324a")
        if notice:
            label(d,(512,574),notice,17,YELLOW,True,"mm",960)
        else:
            for x,key,hint in [(32,"↕","Choisir"),(194,"↔","Onglets"),(362,"A","Jouer"),
                               (502,"Y","Favori"),(651,"X","Actualiser"),(839,"L + R","Pause")]:
                w=58 if len(key)>1 else 34
                d.rounded_rectangle((x,558,x+w,589),9,"#243852")
                label(d,(x+w//2,573),key,16,CYAN,True,"mm")
                label(d,(x+w+10,574),hint,16,INK)
        return im.resize(self.size, Image.Resampling.LANCZOS)

    def play(self, im, show, shortcuts):
        d = ImageDraw.Draw(im)
        w,h = im.size
        self.targets.clear()
        def key(name, box, title):
            self.targets[name]=box
            screen=tuple(k*(w if i%2==0 else h)//(1024 if i%2==0 else 600)
                         for i,k in enumerate(box))
            d.rounded_rectangle(screen,9,"#101a2d",outline="#45849e")
            label(d,center(screen),title,max(12,min(18,h//32)),INK,True,"mm")
        if not (show or shortcuts):
            # Keep the pause shortcut active even when the image fills the screen.
            self.targets["pause"] = (936,9,1014,63)
            return im
        key("pause",(936,9,1014,63),"II")
        key("pad",(10,9,88,63),"×" if show else "✚")
        if show:
            for n,x,y,keyname in [(16,96,330,"▲"),(17,96,486,"▼"),(18,18,408,"◀"),(19,174,408,"▶"),
                                  (0,852,486,"A"),(1,930,408,"B"),(2,774,408,"X"),(3,852,330,"Y"),
                                  (4,18,222,"L"),(5,930,222,"R"),(8,411,516,"SEL"),(9,537,516,"START")]:
                key(str(n),(x,y,x+74,y+74),keyname)
        return im

    def pause(self, im, selection):
        im = Image.blend(im, Image.new("RGB",im.size,BG),.78)
        self.targets.clear()
        card = Image.new("RGB",(458,302),PANEL)
        d=ImageDraw.Draw(card)
        label(d,(229,48),"Pause",31,INK,True,"mm")
        for i, (name,title) in enumerate([("resume","Reprendre"),("leave","Quitter le jeu")]):
            y = 90+i*80
            box=(24,y,434,y+64)
            self.button(d,name,box,title,22,CYAN if i==selection else BG,BG if i==selection else INK)
            self.targets[name]=(307,149+y,717,213+y)
        label(d,(229,265),"A   Valider        B   Reprendre",17,MUTED,True,"mm")
        w,h=self.size
        im.paste(card.resize((458*w//1024,302*h//600)),(283*w//1024,149*h//600))
        return im
