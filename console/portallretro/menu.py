"""PortallRetro library: a home screen with the last game and one tile per console, then the console's games.

The server draws every frame with PIL and the P4 only shows JPEG pictures, so motion is
time based: each frame shows where a short eased move has got to, whatever the frame rate.
lib.current stays the only source of the focused game, as in the PortallGames library.
Home and shelves are drawn at the panel's own size; the settings pages keep the shared 600-line canvas.
"""
import colorsys
from functools import lru_cache
import math
from pathlib import Path
import random
import time

from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageFont, ImageOps

import deck
import language
from deck import Deck as Base
from language import t
from library import SYSTEMS
from ui import APP, font

# Quiet graphite with warm white type. Colour comes from the games and from each console.
INK = '#111214'
CARD = '#1c1d21'
LINE = '#2c2e33'
TEXT = '#f3f0ea'
SOFT = '#a4a39f'
FOCUS = '#ffffff'
STAR = '#f2c14e'
deck.NIGHT, deck.PANEL, deck.MIST, deck.WHITE, deck.GOLD = INK, CARD, SOFT, TEXT, STAR
deck.MINT = '#e9e4da'

# One muted colour per console, never a logo or a maker's artwork.
TINTS = dict(
    nes='#c8553d', snes='#8e7cc3', n64='#3d8fd1', gamecube='#7a68c8', wii='#79b8d1', wiiu='#2f9fbf',
    gb='#8fae3e', gbc='#c9a43a', gba='#6f6ad0', nds='#9aa3ad', **{'3ds': '#cf4b55'},
    sg1000='#b5563f', mastersystem='#c4473a', megadrive='#3f6fd0', megacd='#4f8fd6', saturn='#8a8f99',
    dreamcast='#e08a2e', gamegear='#5e7b9a', psx='#a7abb5', ps2='#4161b0', ps3='#6d727d', psp='#7d8590',
    atari2600='#d9772b', atari7800='#c45d2a', lynx='#d4a72c', atarist='#2f9b84', amiga='#d0533f',
    neogeo='#c9a227', mame='#9a62b3')
ORDER = ('nes snes n64 gamecube wii wiiu gb gbc gba nds 3ds sg1000 mastersystem megadrive megacd saturn '
         'dreamcast gamegear psx ps2 ps3 psp atari2600 atari7800 lynx atarist amiga neogeo mame').split()

LEFT = 44                    # left edge of the text and of the first card
RATIO = 1.4                  # covers have the shape of a game box, taller than wide
SLOP = 18                    # a finger that moves less than this taps; more, it drags
DRAG_V, DRAG_H = 110, 100    # finger travel for one console, for one game
QUICK, CALM = 74, 91         # JPEG quality while moving, then for the settled frame


def find_font(name):
    # Bundled by install.py in system/plex; a system copy also works. Otherwise DejaVu.
    own = Path(__file__).resolve().parent / 'system/plex' / (name + '.woff')
    if own.is_file():
        return str(own)
    hits = sorted(Path('/usr/share/fonts').glob('**/' + name + '.[ot]tf'))
    return str(hits[0]) if hits else None


PLEX = {w: find_font('IBMPlexSans-' + w) for w in ('Regular', 'Medium', 'SemiBold', 'Bold')}
PLEX['Condensed'] = find_font('IBMPlexSansCondensed-SemiBold')


@lru_cache(maxsize=96)
def plex(size, weight='SemiBold'):
    path = PLEX.get(weight)
    if path:
        return ImageFont.truetype(path, size)
    return font(size, weight not in ('Regular', 'Medium'))


def face(text, size, bold=True):
    if any(ord(c) >= 0x3000 for c in text):
        return language.japanese(size, bold)
    return plex(size, 'SemiBold' if bold else 'Regular')


# Every label of the edition, settings and pause included, uses the same type.
language.face = face
deck.face = face


def write(d, xy, text, size, fill=TEXT, weight='SemiBold', anchor='ls', limit=0):
    text = ' '.join(str(text).split())
    f = face(text, size) if any(ord(c) >= 0x3000 for c in text) else plex(size, weight)
    if limit and f.getlength(text) > limit:
        while text and f.getlength(text + '…') > limit:
            text = text[:-1]
        text += '…'
    d.text(xy, text, font=f, fill=fill, anchor=anchor)
    return f.getlength(text)


def fit(text, size, least, room):
    """The largest bold size, down to least, at which a text fits."""
    while size > least and (face(text, size) if any(ord(c) >= 0x3000 for c in text)
                            else plex(size, 'Bold')).getlength(text) > room:
        size -= 1
    return size


def spaced(d, xy, text, size, fill, gap=1.6):
    # Small capitals with tracking, drawn letter by letter: Pillow has no tracking option.
    x, y = xy
    if any(ord(c) >= 0x3000 for c in text):
        return write(d, xy, text, size, fill)
    f = plex(size, 'Condensed' if PLEX['Condensed'] else 'SemiBold')
    for c in text.upper():
        d.text((x, y), c, font=f, fill=fill, anchor='ls')
        x += f.getlength(c) + gap
    return x - xy[0]


def ease(k):
    k = min(1.0, max(0.0, k))
    return 1 - (1 - k) ** 3


def mix(a, b, k):
    a, b = (bytes.fromhex(c[1:]) for c in (a, b))
    return '#' + bytes(round(x + (y - x) * k) for x, y in zip(a, b)).hex()


@lru_cache(maxsize=1)
def comet():
    """The cover of Comète, our own demo game: flat colours, drawn here. Its middle suits a wide tile too."""
    k, w, h = 2, 480, 672
    im = Image.new('RGB', (w * k, h * k), '#141a3c')
    d = ImageDraw.Draw(im)

    def disc(x, y, r, fill):
        d.ellipse([v * k for v in (x - r, y - r, x + r, y + r)], fill)

    def shape(points, fill):
        d.polygon([(x * k, y * k) for x, y in points], fill)

    def crystal(x, y, r):
        shape([(x, y - r), (x + r * .62, y), (x, y + r), (x - r * .62, y)], '#5fe0c8')
        shape([(x, y - r), (x + r * .62, y), (x, y)], '#b9fff0')
        shape([(x, y + r), (x - r * .62, y), (x, y)], '#2f9c94')

    hx, hy = 176, 252
    for r, fill in ((330, '#1b2350'), (240, '#242d64'), (160, '#2f3a7a')):
        disc(hx, hy, r, fill)
    stars = random.Random(7)
    for _ in range(70):
        disc(stars.uniform(8, w - 8), stars.uniform(8, h - 150), stars.choice((1, 1.4, 2.2)), '#cfd6ff')
    # The tail, from the head to the upper right corner, in three tones.
    for wide, far, fill in ((66, 1, '#ff7a45'), (46, .84, '#ffb14a'), (25, .64, '#ffe9a8')):
        ex, ey = hx + 330 * far, hy - 262 * far
        shape([(hx - wide * .62, hy - wide * .78), (ex, ey), (hx + wide * .62, hy + wide * .78)], fill)
        disc(hx, hy, wide, fill)
    disc(hx, hy, 15, '#ffffff')
    for x, y, r in ((372, 262, 26), (424, 176, 15), (66, 128, 17), (300, 508, 18), (112, 494, 24)):
        crystal(x, y, r)
    pt = 104 * k
    while plex(pt, 'Bold').getlength('COMÈTE') > (w - 120) * k:
        pt -= k
    write(d, (w * k // 2 + 3 * k, 433 * k), 'COMÈTE', pt, '#0b0f26', 'Bold', 'ms')
    write(d, (w * k // 2, 428 * k), 'COMÈTE', pt, TEXT, 'Bold', 'ms')
    # The ship that catches the crystals.
    shape([(150, 640), (240, 556), (330, 640), (240, 616)], '#e9e4da')
    shape([(240, 556), (330, 640), (240, 616)], '#b8b2a6')
    shape([(222, 604), (240, 580), (258, 604), (240, 612)], '#4d7ddb')
    shape([(224, 622), (240, 660), (256, 622), (240, 617)], '#ff7a45')
    return im.resize((w, h), Image.Resampling.LANCZOS)


class Tween:
    def __init__(self, value=0.0):
        self.a = self.b = float(value)
        self.start = 0.0
        self.span = 0.0

    def value(self, now):
        if not self.span or now >= self.start + self.span:
            return self.b
        return self.a + (self.b - self.a) * ease((now - self.start) / self.span)

    def go(self, target, now, span):
        if target == self.b and not self.busy(now):
            return
        self.a = self.value(now)
        self.b = float(target)
        self.start, self.span = now, span

    def snap(self, target):
        self.a = self.b = float(target)
        self.span = 0.0

    def busy(self, now):
        return bool(self.span) and now < self.start + self.span


@lru_cache(maxsize=96)
def rounded(size, radius, line=0):
    """A smooth rounded shape: whole, or only its outline."""
    big = (size[0] * 3, size[1] * 3)
    mask = Image.new('L', big)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big[0] - 1, big[1] - 1), radius * 3, None if line else 255,
                                           255 if line else None, line * 3)
    return mask.resize(size, Image.Resampling.BOX)


def flat(colour):
    """The nearest colour the panel shows whole. It keeps 5, 6 and 5 bits: a value in the middle of its step
    stays on that step through the JPEG, where one near an edge would come out as patches."""
    r, g, b = (int(c) for c in ImageColor.getrgb(colour)) if isinstance(colour, str) else (int(c) for c in colour[:3])
    return r & ~7 | 4, g & ~3 | 2, b & ~7 | 4


def ground(tint, size):
    """One plain colour, the console's over graphite. No gradient: on this panel's 16 bits
    a dark one shows as rings, like waves around the cover."""
    return Image.new('RGB', size, flat(mix(tint, INK, .56)))


def tone(art, tint):
    """The main colour of a cover, dark enough for white type; the console's colour when the cover is grey."""
    x = y = total = 0
    for r, g, b in art.resize((24, 24), Image.Resampling.BOX).getdata():
        h, s, v = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        x += math.cos(h * math.tau) * s * v
        y += math.sin(h * math.tau) * s * v
        total += s * v
    if total < 24 * 24 * .06:
        return ground(tint, (1, 1)).getpixel((0, 0))
    hue = math.atan2(y, x) / math.tau % 1
    return flat([c * 255 for c in colorsys.hsv_to_rgb(hue, .46, .37)])


def star(d, x, y, r):
    d.polygon([(x + r * (1 if n % 2 == 0 else .45) * math.sin(n * math.pi / 5),
                y - r * (1 if n % 2 == 0 else .45) * math.cos(n * math.pi / 5)) for n in range(10)], STAR)


class Deck(Base):
    def __init__(self, size, covers):
        super().__init__(size, covers)
        self.place = 'home'        # 'home', or 'shelf' for the games of one console
        self.card = 'hero'         # focused card of the home screen: 'hero' or the key of a shelf
        self.row_key = ''
        self.away = False          # a game has been on the screen: come back to the start of the home screen
        self.last = None           # uid this menu put in lib.current, to notice a change made elsewhere
        self.memory = {}
        self.zone = 'shelves'
        self.bar = 0
        self.scroll = Tween()      # home: how far the cards have moved, in pixels
        self.spot = Tween()        # home: where the ring is, in cards
        self.h = Tween()           # shelf: which game is in front
        self.enter = Tween()       # 1 or -1 down to 0 when a screen slides in
        self.bg_old = self.bg_new = None
        self.bg_start = 0.0
        self.quality = CALM
        self.settle = False
        self.still = False
        self.tiles = {}
        self.picks = {}
        self.favs = set()
        self.drag = None
        self.layout()

    def u(self, v):
        return int(round(v * self.k))

    def layout(self):
        """Sizes in design units, where the Tab5 (1280 x 720) has one unit per pixel."""
        w, h = self.size
        wide = min(w / 1280, h / 720) if w >= 1000 else min(w / 1024, h / 600)
        self.k = w / 720 if self.tall else wide
        W, H = w / self.k, h / self.k
        self.low = H - 64                                   # the key hints start here
        self.y0 = 178 if self.tall else 118
        if self.tall:
            room = self.low - self.y0 - 10
            self.hero = (LEFT, self.y0, W - 2 * LEFT, min(620, room * .55))
            self.ty = self.y0 + self.hero[3] + 30
            self.th = max(90, min(390, self.low - 88 - self.ty))
            self.tw = max(170, min(250, self.th * .641))
            self.x1 = LEFT
        else:
            tall = self.low - self.y0 - 38
            self.hero = (LEFT, self.y0, min(560, W * .44), tall)
            self.ty, self.th = self.y0, tall - 110
            self.tw = min(250, self.th * .641)
            self.x1 = LEFT + self.hero[2] + 28
        # The games of one console: the focused cover, then smaller ones.
        top = self.y0 + 64
        room = H - 138 - top
        self.ph = min(room, 400 if not self.tall else W * .62 * RATIO)
        self.fw = self.ph / RATIO
        self.sw = self.fw * .77
        self.py = top + ((room - self.ph) / 2 if self.tall else 0)
        size = self.u(84)
        with Image.open(APP / 'icon.png') as icon:
            self.badge = icon.convert('RGBA').resize((size, size), Image.Resampling.LANCZOS)
        # Only the round emblem: the icon's dark square would show on the coloured background.
        disc = Image.new('L', (size * 4, size * 4))
        ImageDraw.Draw(disc).ellipse((size * .22, size * .22, size * 3.78, size * 3.78), fill=255)
        self.badge.putalpha(ImageChops.darker(self.badge.getchannel('A'), disc.resize((size, size), Image.Resampling.BOX)))

    # Shelves ---------------------------------------------------------------
    def shelves(self, lib):
        """(key, name, colour, games): the consoles, then favourites and last games. The demo is a NES game."""
        consoles = {}
        demo = None
        for g in lib.all:
            if g.uid == '@demo':
                demo = g
            else:
                consoles.setdefault(g.platform, []).append(g)
        if demo:
            consoles.setdefault('nes', []).append(demo)
        by_uid = {g.uid: g for g in lib.all}
        keys = [k for k in ORDER if k in consoles] + [k for k in SYSTEMS if k in consoles and k not in ORDER]
        rows = [(k, SYSTEMS[k][0], TINTS.get(k, '#8a8f98'), consoles[k]) for k in keys]
        favs = [g for g in lib.all if g.uid in lib.favorites]
        if favs:
            rows.append(('favs', t('favs'), STAR, favs))
        recent = [by_uid[u] for u in lib.recent if u in by_uid][:12]
        if len(recent) > 1:
            rows.append(('recent', t('recent'), '#d9d4c9', recent))
        return rows

    def cards(self, rows):
        """Keys of the home screen, from left to right. Alone, a console needs no tile of its own."""
        return ['hero'] + ([row[0] for row in rows] if len(rows) > 1 else [])

    def resume(self, lib, rows):
        """The game of the large card: the last one played, otherwise the first of the library."""
        for uid in lib.recent:
            for g in lib.all:
                if g.uid == uid:
                    return g
        return next((g for row in rows for g in row[3] if g.uid != '@demo'), rows[0][3][0])

    def column(self, row):
        uid = self.memory.get(row[0])
        for c, g in enumerate(row[3]):
            if g.uid == uid:
                return c
        return 0

    def select(self, lib, game):
        if lib.tab:
            lib.tab = 0
            lib.filter()
        lib.pos = lib.all.index(game)
        self.last = game.uid

    def sync(self, lib, rows, now):
        """Follow changes made outside this menu: a game played, added or removed, a favourite."""
        if self.away:
            self.away = False
            self.start(now)
            self.enter.snap(0)
        cards = self.cards(rows)
        keys = [row[0] for row in rows]
        if lib.tab:
            lib.tab = 0
            lib.filter()
        game = lib.current
        if self.last is not None and game.uid != self.last and any(g.uid == self.last for g in lib.all):
            # Added from the import page: show it among its console's games.
            self.show(lib, rows, game, now)
        if self.place == 'shelf':
            if self.row_key in keys:
                row = rows[keys.index(self.row_key)]
                if game not in row[3]:
                    if self.row_key in ('favs', 'recent'):
                        self.select(lib, row[3][min(int(self.h.b), len(row[3]) - 1)])
                    else:
                        self.show(lib, rows, game, now)
            elif len(rows) > 1:
                self.show(lib, rows, game, now)
            else:
                self.place = 'home'
        if self.place == 'home':
            if self.card not in cards:
                self.card = 'hero'
                self.scroll.snap(0)
            n = cards.index(self.card)
            if self.spot.b != n and not self.spot.busy(now):
                self.spot.snap(n)
            row = rows[keys.index(self.card)] if n else None
            want = row[3][self.column(row)] if row else self.resume(lib, rows)
            if lib.current is not want:
                self.select(lib, want)
        self.last = lib.current.uid

    def show(self, lib, rows, game, now):
        for row in rows:
            if row[0] not in ('favs', 'recent') and game in row[3]:
                self.memory[row[0]] = game.uid
                self.open(lib, row, now)
                return

    def span(self, seconds):
        return 0 if self.still else seconds

    def start(self, now):
        """The home screen as it first appears, the large card in front. sync() then selects its game."""
        slide = self.place == 'shelf'
        self.place, self.card, self.zone = 'home', 'hero', 'shelves'
        self.spot.snap(0)
        if slide:
            self.scroll.snap(0)
            self.enter.snap(-1)
            self.enter.go(0, now, self.span(.24))
        else:
            self.scroll.go(0, now, self.span(.22))

    def play(self, *args):
        self.away = True
        return super().play(*args)

    def open(self, lib, row, now, side=1):
        """The games of one console."""
        self.zone = 'shelves'
        self.place, self.row_key = 'shelf', row[0]
        c = self.column(row)
        self.h.snap(c)
        self.select(lib, row[3][c])
        self.memory[row[0]] = row[3][c].uid
        self.enter.snap(side)
        self.enter.go(0, now, self.span(.24))

    def focus(self, lib, row, c, now):
        c = max(0, min(c, len(row[3]) - 1))
        self.select(lib, row[3][c])
        self.memory[row[0]] = row[3][c].uid
        self.h.go(c, now, self.span(.18))

    def pick(self, lib, rows, n, now):
        """Focus one card of the home screen."""
        cards = self.cards(rows)
        n = max(0, min(n, len(cards) - 1))
        self.card = cards[n]
        row = rows[n - 1] if n else None
        self.select(lib, row[3][self.column(row)] if row else self.resume(lib, rows))
        self.spot.go(n, now, self.span(.18))
        self.scroll.go(self.reach(n, len(cards)), now, self.span(.22))

    def reach(self, n, count):
        """How far to scroll so that card n is whole, with a piece of its neighbour."""
        w = self.size[0]
        step = self.u(self.tw + 28)
        first = self.u(self.x1)
        end = max(0, first + (count - 1) * step - self.u(28) + self.u(LEFT) - w)
        if n == 0:
            return 0
        left = first + (n - 1) * step
        more = self.u(LEFT + self.tw * .45)
        at = min(max(self.scroll.b, left + self.u(self.tw) + more - w), left - more)
        return int(max(0, min(at, end)))

    def visible(self):
        w = self.size[0]
        if self.place == 'home':
            return max(1, (w - self.u(LEFT)) // self.u(self.tw + 28) - 1)
        return max(2, int((w / self.k - LEFT - self.fw) / (self.sw + 24)))

    # Moves -----------------------------------------------------------------
    def navigate(self, lib, event):
        """Handle moves and the top bar. True when done, otherwise the event to run."""
        if not isinstance(event, str) or not lib.all:
            return event
        now = time.monotonic()
        rows = self.shelves(lib)
        self.sync(lib, rows, now)
        if event.startswith('bar:'):
            # A finger on a button leaves the pad's focus where it was, on the cards.
            self.zone, self.bar = 'shelves', int(event[4:])
            return self.press(lib, rows, now)
        dragged = event.startswith('drag:')
        if dragged:
            # A finger dragging the cards: the same moves as the arrows, never into the top bar.
            event = event[5:]
            self.zone = 'shelves'
        if event == 'hero':
            # Touching the large card plays its game, wherever the pad focus was.
            self.zone = 'shelves'
            if self.place == 'home':
                self.pick(lib, rows, 0, now)
            return 'play'
        if event in ('start', 'logo'):
            # The logo, or the hint that names the home screen.
            self.start(now)
            self.sync(lib, rows, now)
            return True
        if event == 'starred':
            self.zone = 'shelves'
            event = 'down'
        if event.startswith('card:'):
            n = int(event[5:])
            if self.place == 'home' and 0 < n <= len(rows):
                self.pick(lib, rows, n, now)
                self.open(lib, rows[n - 1], now)
            return True
        if event.startswith('tile:'):
            c = int(event[5:])
            self.zone = 'shelves'
            if self.place == 'shelf':
                row = next(row for row in rows if row[0] == self.row_key)
                if c == self.column(row):
                    return 'play'
                self.focus(lib, row, c, now)
            return True
        if self.zone == 'bar':
            if event in ('left', 'right'):
                self.bar = (self.bar + (1 if event == 'right' else -1)) % 3
            elif event in ('down', 'back'):
                self.zone = 'shelves'
            elif event == 'play':
                return self.press(lib, rows, now)
            elif event in ('up', 'prev', 'next'):
                pass
            else:
                return event
            return True
        if event in ('page_back', 'page_next') or event.startswith(('tab:', 'row:')):
            return True
        return (self.at_home if self.place == 'home' else self.at_shelf)(lib, rows, event, dragged, now)

    def at_home(self, lib, rows, event, dragged, now):
        cards = self.cards(rows)
        n = cards.index(self.card)
        if event in ('left', 'right', 'prev', 'next'):
            step = 1 if event in ('left', 'right') else self.visible()
            self.pick(lib, rows, n + (step if event in ('right', 'next') else -step), now)
        elif event == 'up':
            if not dragged:
                self.zone, self.bar = 'bar', 0
        elif event == 'down':
            favs = next((row for row in rows if row[0] == 'favs'), None)
            if favs and not dragged:
                self.open(lib, favs, now)
        elif event == 'back':
            self.start(now)
            self.sync(lib, rows, now)
        elif event == 'play' and n:
            self.open(lib, rows[n - 1], now)
        elif event == 'fav' and n:
            pass                    # a console is not a game
        else:
            return event
        return True

    def at_shelf(self, lib, rows, event, dragged, now):
        r = next(n for n, row in enumerate(rows) if row[0] == self.row_key)
        c = rows[r][3].index(lib.current)
        if event in ('left', 'right', 'prev', 'next'):
            step = 1 if event in ('left', 'right') else self.visible()
            self.focus(lib, rows[r], c + (step if event in ('right', 'next') else -step), now)
        elif event == 'down':
            if r + 1 < len(rows):
                self.open(lib, rows[r + 1], now)
        elif event == 'up':
            if r:
                self.open(lib, rows[r - 1], now, -1)
            elif not dragged:
                self.zone, self.bar = 'bar', 0
        elif event == 'back':
            self.start(now)
            self.sync(lib, rows, now)
        else:
            return event
        return True

    def gesture(self, points, fresh):
        """One finger on the home screen. Drag left or right to change card or game, up or down to
        change console; lift without moving to choose what was touched. Returns the events to run."""
        if not points:
            drag, self.drag = self.drag, None
            if drag and not drag['moved'] and drag['hit']:
                return [drag['hit']]
            return []
        # Travel is counted on the 600-line canvas: the same distance under the finger on every panel.
        (x, y), = [(px * self.canvas[0] // self.size[0], py * self.canvas[1] // self.size[1])
                   for px, py in points[:1]]
        if self.drag is None:
            if not fresh:
                return []           # a finger already down when the screen changed: wait for it to lift
            hit = next((n for n in self.hits(points[:1]) if not n.isdigit()), None)
            self.drag = {'x0': x, 'y0': y, 'ax': x, 'ay': y, 'axis': None, 'moved': False, 'hit': hit}
            return []
        g = self.drag
        if g['axis'] is None:
            dx, dy = x - g['x0'], y - g['y0']
            if max(abs(dx), abs(dy)) <= SLOP:
                return []
            g['axis'] = 'v' if abs(dy) >= abs(dx) else 'h'
            g['moved'] = True
        events = []
        if g['axis'] == 'v':
            while y - g['ay'] <= -DRAG_V:
                events.append('drag:down')
                g['ay'] -= DRAG_V
            while y - g['ay'] >= DRAG_V:
                events.append('drag:up')
                g['ay'] += DRAG_V
        else:
            while x - g['ax'] <= -DRAG_H:
                events.append('drag:right')
                g['ax'] -= DRAG_H
            while x - g['ax'] >= DRAG_H:
                events.append('drag:left')
                g['ax'] += DRAG_H
        return events

    def press(self, lib, rows, now):
        if self.bar == 1:
            return 'import'
        if self.bar == 2:
            return 'settings'
        games = [g for g in lib.all if g.uid != '@demo'] or lib.all
        pick = random.choice(games)
        if len(rows) > 1:
            self.show(lib, rows, pick, now)
        self.zone = 'shelves'
        return True

    def moving(self):
        now = time.monotonic()
        return (self.settle or now < self.bg_start + .22 or
                any(m.busy(now) for m in (self.scroll, self.spot, self.h, self.enter)))

    # Pictures --------------------------------------------------------------
    def art(self, game):
        return comet() if game.uid == '@demo' else super().art(game)

    def keep(self, key, make):
        """A finished picture, made once: covers are read only when a card is first drawn at this size."""
        key += (self.covers.generation, language.active)
        pic = self.tiles.get(key)
        if pic is None:
            if len(self.tiles) > 160:
                self.tiles.clear()
            pic = self.tiles[key] = make()
        return pic

    def paint(self, game, tint, size, art):
        w, h = size
        if art is None:
            # No cover: a card in the console's colour, its name and the title, always readable.
            pic = Image.new('RGB', size, mix(tint, INK, .76))
            d = ImageDraw.Draw(pic)
            d.rectangle((0, 0, w, max(5, w // 22)), tint)
            pad = max(8, w // 10)
            label = max(9, w // 12)
            while label > 7 and plex(label, 'Condensed' if PLEX['Condensed'] else 'SemiBold').getlength(
                    game.system.upper()) + len(game.system) > w - 2 * pad:
                label -= 1
            spaced(d, (pad, pad + label + w // 20), game.system, label, mix(tint, TEXT, .7), 1)
            pt = max(12, w // 8)
            y = pad + label + w // 20 + pt + pt // 3
            for line in deck.lines(game.title, pt, w - 2 * pad, max(1, min(5, int((h - pad - y) / (pt * 1.18)) + 1))):
                write(d, (pad, y), line, pt, TEXT, 'Bold', limit=w - 2 * pad)
                y += int(pt * 1.18)
            return pic
        if abs(art.width / art.height - w / h) < .18 * w / h:
            # Close to the tile's shape (most boxes): fill it, cropping a sliver.
            return ImageOps.fit(art, size, Image.Resampling.LANCZOS)
        # A wide or square cover: whole, on a plain card of the console's colour. Never blurred.
        pic = Image.new('RGB', size, mix(tint, CARD, .8))
        front = ImageOps.contain(art, size, Image.Resampling.LANCZOS)
        pic.paste(front, ((w - front.width) // 2, (h - front.height) // 2))
        return pic

    def band(self, game, tint, size):
        """The middle of a cover, filling a wide space. A small picture stays whole: enlarged it would blur."""
        art = self.art(game)
        if art is None:
            return self.paint(game, tint, size, None)
        if max(size[0] / art.width, size[1] / art.height) <= 1.6:
            return ImageOps.fit(art, size, Image.Resampling.LANCZOS, centering=(.5, .35))
        pic = Image.new('RGB', size, mix(tint, CARD, .6))
        k = min(2, size[0] / art.width, size[1] / art.height)
        front = art.resize((max(1, int(art.width * k)), max(1, int(art.height * k))), Image.Resampling.LANCZOS)
        pic.paste(front, ((size[0] - front.width) // 2, (size[1] - front.height) // 2))
        return pic

    def drawn(self, game):
        """Whether a game has a picture, without opening it."""
        if game.uid == '@demo' or game.platform in ('psp', 'nds', 'ps3') and self.art(game) is not None:
            return game.uid != '@demo'
        return self.covers.path(game).is_file() or any(
            game.path.with_suffix(ext).is_file() for ext in ('.jpg', '.png', '.jpeg', '.JPG', '.PNG'))

    def console(self, row, size):
        """The tile of one console: two of its covers, one whole, or titles when it has none."""
        key, _, tint, games = row
        some = tuple(g.uid for g in games[:40])
        mark = (self.covers.generation, len(games), some)
        if self.picks.get(key, (None,))[0] != mark:
            found = []
            for g in games[:40]:
                if self.drawn(g):
                    found.append(g)
                    if len(found) == 2:
                        break
            self.picks[key] = mark, found or games[:2]
        chosen = self.picks[key][1][:2 if size[1] >= self.u(180) else 1]
        gap = max(2, self.u(8))

        def make():
            pic = Image.new('RGB', size, INK)
            mask = rounded(size, self.u(16)).copy()
            colours = [TINTS.get(g.platform, tint) for g in chosen]
            if len(chosen) == 1:
                pic.paste(self.band(chosen[0], colours[0], size))
            else:
                half = (size[1] - gap) // 2
                for n, g in enumerate(chosen):
                    pic.paste(self.band(g, colours[n], (size[0], half)), (0, n * (size[1] - half)))
                mask.paste(0, (0, half, size[0], size[1] - half))
            return pic, mask
        return self.keep(('console', key, tuple(g.uid for g in chosen), size), make)

    def large(self, lib, game):
        """The large card: the last game, its picture, its name and the button that plays it."""
        size = self.u(self.hero[2]), self.u(self.hero[3])
        again = game.uid in lib.recent
        liked = game.uid in lib.favorites
        tint = TINTS.get(game.platform, '#8a8f98')

        def make():
            u, (w, h) = self.u, size
            tall = h - u(116)
            pic = Image.new('RGB', size, flat(mix('#%02x%02x%02x' % self.mood(game, tint), '#000000', .38)))
            pic.paste(self.band(game, tint, (w, tall)), (0, 0))
            d = ImageDraw.Draw(pic)
            text = t('continue' if again else 'play')
            pt = max(9, u(20))
            pw = int(plex(pt, 'Bold').getlength(text) if ord(text[0]) < 0x3000 else face(text, pt).getlength(text)) + u(80)
            box = (w - u(24) - pw, tall + u(30), w - u(24), tall + u(86))
            shape = box[2] - box[0], box[3] - box[1]
            pic.paste(TEXT, box[:2], rounded(shape, shape[1] // 2))
            my = (box[1] + box[3]) // 2
            d.polygon([(box[0] + u(26), my - u(10)), (box[0] + u(26), my + u(10)), (box[0] + u(43), my)], INK)
            write(d, (box[0] + u(54), my + u(8)), text, pt, INK, 'Bold')
            room = box[0] - u(26) - u(16)
            write(d, (u(26), tall + u(54)), game.title, fit(game.title, u(34), u(24), room), TEXT, 'Bold', limit=room)
            x = u(26)
            if liked:
                star(d, x + u(9), tall + u(82), u(10))
                x += u(28)
            write(d, (x, tall + u(88)), t('catch') if game.uid == '@demo' and not again else
                  game.system + (' · ' + t('last') if again else ''), max(9, u(19)), '#d3d1cc', 'Regular',
                  limit=box[0] - u(16) - x)
            return pic, rounded(size, u(20))
        return self.keep(('hero', game.uid, again, liked, size), make)

    def mood(self, game, tint):
        def make():
            art = self.art(game)
            return ground(tint, (1, 1)).getpixel((0, 0)) if art is None else tone(art, tint)
        return self.keep(('mood', game.uid), make)

    def cover(self, game, tint, box):
        """The game's whole cover, sharp, as large as the box allows."""
        art = self.art(game)
        bw, bh = box[2] - box[0], box[3] - box[1]
        if art is None:
            pw = min(bw, int(bh / RATIO))
            pic = self.paint(game, tint, (pw, int(pw * RATIO)), None)
        else:
            pic = ImageOps.contain(art, (bw, bh), Image.Resampling.LANCZOS)
        return pic, (box[0] + (bw - pic.width) // 2, box[1] + (bh - pic.height) // 2)

    def background(self, colour, now):
        """The plain colour behind everything; it changes in a few steps, each one the panel shows whole."""
        if self.bg_new is None or self.still:
            self.bg_old = self.bg_new = colour
        elif colour != self.bg_new:
            self.bg_old, self.bg_new, self.bg_start = self.shade(now), colour, now
        return self.shade(now)

    def behind(self, row):
        # The star's yellow would fill the screen with mustard: a quiet bronze instead.
        return ground('#8a7350' if row[0] == 'favs' else row[2], (1, 1)).getpixel((0, 0))

    def shade(self, now):
        k = ease((now - self.bg_start) / .22)
        if k >= 1 or self.bg_old == self.bg_new:
            return self.bg_new
        return flat([a + (b - a) * k for a, b in zip(self.bg_old, self.bg_new)])

    # Drawing ---------------------------------------------------------------
    def ring(self, im, box, soft):
        o, line, radius = self.u(8), max(2, self.u(4)), self.u(25)
        box = box[0] - o, box[1] - o, box[2] + o, box[3] + o
        if soft:
            im.paste(FOCUS, box[:2], rounded((box[2] - box[0], box[3] - box[1]), radius, line))
        else:
            ImageDraw.Draw(im).rounded_rectangle((box[0], box[1], box[2] - 1, box[3] - 1), radius, None, FOCUS, line)

    def topbar(self, im, d):
        u, w = self.u, self.size[0]
        im.paste(self.badge, (u(38), u(10)), self.badge)
        top, x = u(112 if self.tall else 29), w - u(LEFT)
        pt = max(9, u(20))
        for i, name in reversed(list(enumerate((t('surprise'), '+ ' + t('add'), t('settings'))))):
            width = int(face(name, pt).getlength(name)) + u(36)
            box = (x - width, top, x, top + u(46))
            self.targets['bar:' + str(i)] = box
            on = self.zone == 'bar' and self.bar == i
            im.paste(TEXT if on else '#9a9a9e', box[:2],
                     rounded((width, u(46)), u(23), 0 if on else max(1, u(2))))
            write(d, ((box[0] + box[2]) // 2, top + u(30)), name, pt, INK if on else TEXT, 'Medium', 'ms')
            x -= width + u(12)
        # The name takes what the buttons leave.
        room = (w if self.tall else x) - u(136) - u(20)
        size = fit('PortallRetro', u(46), u(26), room)
        end = u(136) + write(d, (u(136), u(52) + int(size * .35)), 'PortallRetro', size, TEXT, 'Bold')
        self.targets['logo'] = (u(38), u(10), int(end), u(94))

    def cap(self, d, x, y, name):
        """A key of the pad, drawn: letters, or arrows the typeface lacks. Returns its width."""
        u, pt = self.u, max(8, self.u(16))
        q = max(u(34), int(plex(pt, 'Bold').getlength(name)) + u(18)) if name not in ('<>', '^v', 'v') else u(38)
        cx, cy, a = x + q / 2, y - self.k * 7, self.k * 6
        d.rounded_rectangle((x, y - u(24), x + q, y + u(9)), u(8), None, '#9a9a9e', max(1, u(2)))
        if name == '<>':
            for s in (-1, 1):
                d.polygon([(cx + s * a * .5, cy - a), (cx + s * a * .5, cy + a), (cx + s * a * 1.8, cy)], TEXT)
        elif name in ('^v', 'v'):
            for s in ((-1, 1) if name == '^v' else (0,)):
                up = -1 if s < 0 else 1
                my = cy + s * a * .9
                d.polygon([(cx - a, my - up * a * .55), (cx + a, my - up * a * .55), (cx, my + up * a * .7)], TEXT)
        else:
            write(d, (int(cx), y - 1), name, pt, TEXT, 'Bold', 'ms')
        return q

    def footer(self, d, state, hints):
        """Key hints; a finger can use those that name an action."""
        u, (w, h) = self.u, self.size
        y, pt = h - u(24), max(9, u(20))
        if state.notice:
            write(d, (w // 2, y), state.notice, pt, STAR, 'Medium', 'ms', w - 2 * u(LEFT))
            return
        x = u(LEFT)
        for name, text, event in hints:
            wide = u(80 if len(name) > 3 else 44) + face(text, pt, False).getlength(text)
            if x + wide > w - u(20):
                break
            x0 = x
            x += self.cap(d, x, y, name) + u(10)
            x += int(write(d, (x, y), text, pt, TEXT, 'Regular'))
            if event:
                self.targets[event] = (x0 - u(8), y - u(34), min(w, x + u(8)), min(h, y + u(20)))
            x += u(28)

    def front(self, lib, state, rows, now, calm):
        """The home screen."""
        u, (w, h) = self.u, self.size
        cards = self.cards(rows)
        n = cards.index(self.card)
        game = lib.current
        hero = self.resume(lib, rows)
        colour = self.mood(hero, TINTS.get(hero.platform, '#8a8f98')) if not n else \
            self.behind(rows[n - 1])
        im = Image.new('RGB', self.size, self.background(colour, now))
        d = ImageDraw.Draw(im)
        slide = int(self.enter.value(now) * u(90))
        # On a tall panel the large card stays and only the consoles move under it.
        move = int(self.scroll.value(now))
        x, y = u(self.hero[0]) + slide - (0 if self.tall else move), u(self.y0)
        pic, mask = self.large(lib, hero)
        boxes = [(x, y, x + pic.width, y + pic.height)]
        if x + pic.width > 0:
            im.paste(pic, (x, y), mask)
            if x + pic.width > u(120):
                self.targets['hero'] = (max(0, x), y, x + pic.width, y + pic.height)
        size, ty = (u(self.tw), u(self.th)), u(self.ty)
        pt, small = max(9, u(25)), max(9, u(19))
        for i, row in enumerate(rows if len(cards) > 1 else ()):
            x = u(self.x1) + i * u(self.tw + 28) + slide - move
            boxes.append((x, ty, x + size[0], ty + size[1]))
            if x >= w or x + size[0] <= 0:
                continue
            pic, mask = self.console(row, size)
            im.paste(pic, (x, ty), mask)
            low = ty + size[1]
            d.rounded_rectangle((x, low + u(28), x + u(12), low + u(40)), max(1, u(3)), row[2])
            write(d, (x + u(22), low + u(42)), row[1], fit(row[1], pt, u(19), size[0] - u(22)), TEXT, 'Bold',
                  limit=size[0] - u(22))
            count = len(row[3])
            write(d, (x + u(22), low + u(72)), t('onegame') if count == 1 else t('manygames').replace('{}', str(count)),
                  small, '#d3d1cc', 'Regular', limit=size[0] - u(22))
            left, right = max(0, x), min(w, x + size[0])
            if right - left > u(24):
                self.targets['card:' + str(i + 1)] = (left, ty, right, low + u(76))
        if self.zone == 'shelves':
            at = min(self.spot.value(now), len(boxes) - 1)
            a, b = boxes[int(at)], boxes[min(int(at) + 1, len(boxes) - 1)]
            self.ring(im, [int(p + (q - p) * (at % 1)) for p, q in zip(a, b)], calm)
        if len(cards) == 1:
            self.welcome(d)
        self.topbar(im, d)
        hints = [('A', t('open') if n else t('continue' if game.uid in lib.recent else 'play'), 'play')]
        if n:
            hints.append(('B', t('home'), 'start'))
        if len(cards) > 1:
            hints.append(('<>', t('choose'), ''))
        if any(row[0] == 'favs' for row in rows):
            hints.append(('v', t('favs'), 'starred'))
        self.footer(d, state, hints + [('X', t('scan'), 'refresh'), ('SELECT', t('settings'), 'settings')])
        if calm and len(cards) > 1:
            # Make the next tiles now, while nothing moves: the first scroll then has nothing to load.
            for row in rows[max(0, n - 1):n + self.visible() + 1]:
                self.console(row, size)
        return im

    def welcome(self, d):
        """Only the demo: say how to add games, beside or under its card."""
        u, w = self.u, self.size[0]
        x, y = (u(LEFT), u(self.ty + 34)) if self.tall else (u(self.x1 + 14), u(self.y0 + 60))
        write(d, (x, y), t('welcome'), u(38), TEXT, 'Bold', limit=w - x - u(LEFT))
        y += u(44)
        pt = max(9, u(20))
        for text in (t('frompc'), t('drop')):
            for line in deck.lines(text, pt, w - x - u(LEFT), 3):
                write(d, (x, y), line, pt, '#d3d1cc', 'Regular', limit=w - x - u(LEFT))
                y += u(28)
            y += u(10)

    def games(self, lib, state, rows, now, calm):
        """The games of one console."""
        u, (w, h) = self.u, self.size
        key, title, tint, games = next(row for row in rows if row[0] == self.row_key)
        game = lib.current
        focus = games.index(game)
        if self.h.b != focus:
            self.h.go(focus, now, self.span(.18))
        im = Image.new('RGB', self.size, self.background(self.behind((key, title, tint)), now))
        d = ImageDraw.Draw(im)
        slide = int(self.enter.value(now) * u(90))
        base = u(self.y0 + 28)
        count = t('onegame') if len(games) == 1 else t('manygames').replace('{}', str(len(games)))
        small = max(9, u(20))
        end = u(LEFT) + write(d, (u(LEFT), base), title, u(36), TEXT, 'Bold', limit=w - u(2 * LEFT + 160))
        write(d, (end + u(18), base), count, small, '#d3d1cc', 'Regular')
        fw, sw, ph = u(self.fw), u(self.sw), u(self.ph)
        top, at = u(self.py), self.h.value(now)
        for c in range(max(0, int(at) - 2), len(games)):
            off = c - at
            near = max(0.0, 1 - abs(off))
            if off <= 0:
                x = u(LEFT) + off * (sw + u(34))
            else:
                x = u(LEFT) + min(off, 1) * (fw + u(34)) + max(0, off - 1) * (sw + u(24))
            x = int(x) + slide
            if x >= w:
                break
            pw = int(sw + (fw - sw) * near)
            tall = int(pw * RATIO) if pw != fw else ph
            if x + pw <= 0:
                continue
            g = games[c]
            shade = TINTS.get(g.platform, tint)
            full = (sw, int(sw * RATIO)) if pw == sw else (fw, ph)
            pic = self.keep(('tile', g.uid, full), lambda: self.paint(g, shade, full, self.art(g)))
            if pic.size != (pw, tall):
                pic = pic.resize((pw, tall), Image.Resampling.BILINEAR)     # growing: exact again once settled
            y = top + (ph - tall) // 2
            im.paste(pic, (x, y), rounded((pw, tall), u(16)))
            if g.uid in self.favs and key != 'favs':
                r = max(6, u(17))
                d.ellipse((x + pw - 2 * r - u(8), y + u(8), x + pw - u(8), y + u(8) + 2 * r), INK)
                star(d, x + pw - r - u(8), y + r + u(8), r * .72)
            if self.zone == 'shelves' and c == focus and near > .5:
                self.ring(im, (x, y, x + pw, y + tall), calm)
            left, right = max(0, x), min(w, x + pw)
            if right - left > u(24):
                self.targets['tile:' + str(c)] = (left, y, right, y + tall)
        base = top + ph + u(52)
        spot = f'{focus + 1} / {len(games)}'
        if key in ('favs', 'recent'):
            spot = game.system + ' · ' + spot
        end = u(LEFT) + write(d, (u(LEFT), base), game.title, u(32), TEXT, 'Bold',
                              limit=w - u(2 * LEFT + 24) - int(plex(small, 'Regular').getlength(spot)))
        write(d, (end + u(20), base), spot, small, '#d3d1cc', 'Regular')
        self.topbar(im, d)
        self.footer(d, state, [('A', t('play'), 'play'), ('B', t('home'), 'start'), ('Y', t('fav'), 'fav'),
                               ('^v', t('console'), ''), ('L R', t('page'), ''), ('X', t('scan'), 'refresh')])
        return im

    def launching(self, im, d, game, w, h):
        self.targets.clear()
        tint = TINTS.get(game.platform, '#8a8f98')
        pic, _ = self.cover(game, tint, (0, 0, min(330, w - 80), min(360, h - 200)))
        x, y = (w - pic.width) // 2, h // 2 - 50 - pic.height // 2
        im.paste(ground(tint, self.canvas))
        im.paste(pic, (x, y), rounded(pic.size, 12))
        write(d, (w // 2, y + pic.height + 56), game.title, 34, TEXT, 'Bold', 'ms', w - 80)
        write(d, (w // 2, y + pic.height + 92), t('starting') + '…', 20, SOFT, 'Regular', 'ms')

    def panel(self, d, lib, state):
        if state.page != 'settings':
            return super().panel(d, lib, state)
        w, h = self.canvas
        write(d, (32, 60), t('settings'), 31, TEXT, 'Bold', limit=w - 210)
        self.key(d, 'back', (w - 170, 23, w - 28, 76), '‹ ' + t('back'), 19)
        d.line((30, 94, w - 30, 94), LINE, 2)
        write(d, (33, 125), f"{t('display')} {state.panel[0]} × {state.panel[1]}   /   "
              f"{t('stream')} {state.size[0]} × {state.size[1]}", 16, SOFT, 'Medium', limit=w - 66)
        cfg = lib.cfg
        for n, (name, value, hint) in enumerate((
                ('language', t('name') + '  ›', ''),
                ('pads', t('test') + '  ›', ''),
                ('profile', *deck.video(cfg)),
                ('format', t('filled' if cfg.get('wide') else 'asmade'), t('formathelp')),
                ('online', t('on' if cfg.get('online') else 'off'), t('privacy')),
                ('audio', t('on' if cfg.get('audio') else 'off'), t('audiohelp')),
                ('motion', t('off' if cfg.get('still') else 'on'), t('motionhelp')))):
            y = 140 + n * 57
            box = (30, y, w - 30, y + 52)
            self.targets['option:' + str(n)] = box
            d.rounded_rectangle(box, 12, CARD, FOCUS if state.option == n else None, 2)
            write(d, (50, y + (23 if hint else 33)), t(name), 19, TEXT, 'SemiBold', limit=w - 304)
            write(d, (w - 50, y + (23 if hint else 33)), value, 17, TEXT, 'Medium', 'rs', 190)
            if hint:
                write(d, (50, y + 43), hint, 14, SOFT, 'Regular', limit=w - 100)

    def home(self, lib, state):
        self.targets.clear()
        self.still = bool(lib.cfg.get('still'))
        now = time.monotonic()
        if state.page or state.pending or not lib.all:
            self.units = self.canvas
            w, h = self.canvas
            im = Image.new('RGB', self.canvas, INK)
            d = ImageDraw.Draw(im)
            if state.page:
                self.panel(d, lib, state)
                deck_footer(self, d, w, h, state)
            elif state.pending:
                self.launching(im, d, state.pending, w, h)
            self.quality, self.settle = CALM, False
            return im.resize(self.size, Image.Resampling.LANCZOS) if im.size != self.size else im
        self.units = self.size
        rows = self.shelves(lib)
        self.sync(lib, rows, now)
        self.favs = lib.favorites
        moves = self.scroll, self.spot, self.h, self.enter
        calm = not any(m.busy(now) for m in moves)
        im = (self.front if self.place == 'home' else self.games)(lib, state, rows, now, calm)
        # Drawing can start a move or a change of colour: one more frame, at full quality, ends it.
        moving = not self.still and (any(m.busy(now) for m in moves) or now < self.bg_start + .22)
        self.quality = QUICK if moving else CALM
        self.settle = moving
        return im


def deck_footer(view, d, w, h, state):
    d.line((24, h - 46, w - 24, h - 46), LINE)
    if state.page == 'pads':
        text = t('legacy') if not state.players.multi else 'P1  /  P2  /  P3  /  P4'
        write(d, (w // 2, h - 17), text, 16, SOFT, 'Medium', 'ms', w - 50)
    elif state.notice:
        write(d, (w // 2, h - 17), state.notice, 16, STAR, 'Medium', 'ms', w - 50)
    else:
        write(d, (w // 2, h - 17), f"↕ {t('choose')}   ·   A {t('ok')}   ·   B {t('back')}", 16, SOFT, 'Medium', 'ms')
