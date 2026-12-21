"""PortallRetro library: one shelf per console, Reprendre and Favoris first, eased motion.

The server draws every frame with PIL and the P4 only shows JPEG pictures, so motion is
time based: each frame shows where a short eased move has got to, whatever the frame rate.
lib.current stays the only source of the focused game, as in the PortallGames library.
"""
from functools import lru_cache
from pathlib import Path
import random
import time

from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps

import deck
import language
from deck import Deck as Base
from language import t
from library import SYSTEMS
from ui import font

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

TOP, LEFT = 306, 44          # centre line of the focused shelf, left edge of the focused tile
BIG, FOCUSED, SMALL = 150, 172, 104
PITCH = 180                  # centre to centre between two shelves
MASK = TOP - FOCUSED // 2 - 34   # shelves slide under the title area above this line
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


@lru_cache(maxsize=64)
def rounded(size, radius):
    mask = Image.new('L', size)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius, fill=255)
    return mask


@lru_cache(maxsize=4)
def veil(size):
    # Darkens the left side for the title and the bottom for the shelves, over any artwork.
    w, h = size
    left = Image.linear_gradient('L').rotate(-90).resize((w, h)).point(lambda n: int(n * .7))
    low = Image.linear_gradient('L').resize((w, h)).point(lambda n: int(max(0, n - 70) * 1.3))
    return ImageChops.lighter(left, low).point(lambda n: min(232, n + 64))


@lru_cache(maxsize=4)
def fade(width, height):
    # Soft edge where the shelves slide under the title area.
    return Image.linear_gradient('L').rotate(180).resize((width, height))


class Deck(Base):
    def __init__(self, size, covers):
        super().__init__(size, covers)
        self.memory = {}
        self.row_key = ''
        self.zone = 'shelves'
        self.bar = 0
        self.rows_seen = ()
        self.v = Tween()
        self.h = Tween()
        self.focus_row = None
        self.bg_key = None
        self.bg_old = None
        self.bg_new = None
        self.bg_start = 0.0
        self.quality = CALM
        self.settle = False
        self.still = False
        self.tiles = {}
        self.favs = set()
        self.badge = self.logo.resize((34, 34), Image.Resampling.LANCZOS)

    # Shelves ---------------------------------------------------------------
    def shelves(self, lib):
        consoles = {}
        demo = None
        for g in lib.all:
            if g.uid == '@demo':
                demo = g
            else:
                consoles.setdefault(g.platform, []).append(g)
        by_uid = {g.uid: g for g in lib.all}
        rows = []
        recent = [by_uid[u] for u in lib.recent if u in by_uid][:12]
        if recent:
            rows.append(('recent', t('continue'), '#d9d4c9', recent))
        favs = [g for g in lib.all if g.uid in lib.favorites]
        if favs:
            rows.append(('favs', t('favs'), STAR, favs))
        keys = [k for k in ORDER if k in consoles] + [k for k in SYSTEMS if k in consoles and k not in ORDER]
        for k in keys:
            rows.append((k, SYSTEMS[k][0], TINTS.get(k, '#8a8f98'), consoles[k]))
        if demo:
            rows.append(('demo', t('demo'), '#d9d4c9', [demo]))
        return rows

    def locate(self, lib, rows):
        """Row and column of lib.current, keeping the shelf the player is browsing."""
        game = lib.current
        keys = [r[0] for r in rows]
        if self.row_key in keys:
            r = keys.index(self.row_key)
            if game in rows[r][3]:
                return r, rows[r][3].index(game)
        for r, row in enumerate(rows):
            if row[0] not in ('recent', 'favs') and game in row[3]:
                return r, row[3].index(game)
        return 0, 0

    def column(self, row):
        uid = self.memory.get(row[0])
        for c, g in enumerate(row[3]):
            if g.uid == uid:
                return c
        return 0

    def focus(self, lib, rows, r, c, now):
        key, _, _, games = rows[r]
        c = max(0, min(c, len(games) - 1))
        game = games[c]
        lib.tab = 0
        lib.filter()
        lib.pos = lib.all.index(game)
        self.memory[key] = game.uid
        span = 0 if self.still else 1
        if key != self.row_key:
            self.row_key = key
            self.v.go(r, now, .23 * span)
            self.h.snap(c)
        else:
            self.h.go(c, now, .18 * span)

    def visible(self):
        return max(2, (self.canvas[0] - LEFT) // (BIG + 18) - 1)

    def navigate(self, lib, event):
        """Handle moves and the top bar. True when done, otherwise the event to run."""
        if not isinstance(event, str) or not lib.all:
            return event
        now = time.monotonic()
        rows = self.shelves(lib)
        if lib.tab:
            lib.tab = 0
            lib.filter()
        r, c = self.locate(lib, rows)
        self.row_key = rows[r][0]
        self.memory[self.row_key] = lib.current.uid
        if event.startswith('bar:'):
            self.zone, self.bar = 'bar', int(event[4:])
            return self.press(lib, rows, now)
        if event.startswith('tile:'):
            rr, cc = (int(n) for n in event[5:].split(':'))
            self.zone = 'shelves'
            if (rr, cc) == (r, c):
                return 'play'
            if rr < len(rows):
                self.focus(lib, rows, rr, cc, now)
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
        if event in ('left', 'right'):
            self.focus(lib, rows, r, c + (1 if event == 'right' else -1), now)
        elif event in ('prev', 'next'):
            step = self.visible()
            self.focus(lib, rows, r, c + (step if event == 'next' else -step), now)
        elif event == 'down' and r + 1 < len(rows):
            self.focus(lib, rows, r + 1, self.column(rows[r + 1]), now)
        elif event == 'up':
            if r:
                self.focus(lib, rows, r - 1, self.column(rows[r - 1]), now)
            else:
                self.zone, self.bar = 'bar', 0
        elif event == 'back':
            if c:
                self.focus(lib, rows, r, 0, now)
            elif r:
                self.focus(lib, rows, 0, self.column(rows[0]), now)
        elif event in ('down', 'page_back', 'page_next') or event.startswith(('tab:', 'row:')):
            pass
        else:
            return event
        return True

    def press(self, lib, rows, now):
        if self.bar == 1:
            return 'import'
        if self.bar == 2:
            return 'settings'
        games = [g for g in lib.all if g.uid != '@demo'] or lib.all
        pick = random.choice(games)
        for r, row in enumerate(rows):
            if row[0] not in ('recent', 'favs') and pick in row[3]:
                self.zone = 'shelves'
                self.focus(lib, rows, r, row[3].index(pick), now)
        return True

    def moving(self):
        now = time.monotonic()
        return self.settle or self.v.busy(now) or self.h.busy(now) or now < self.bg_start + .26

    # Pictures --------------------------------------------------------------
    def tile(self, game, tint, size):
        # Covers are read only when a tile is first painted at this size, never on every frame.
        key = (game.uid, self.covers.generation, size)
        pic = self.tiles.get(key)
        if pic is None:
            if len(self.tiles) > 240:
                self.tiles.clear()
            pic = self.tiles[key] = self.paint(game, tint, size, self.art(game))
        return pic

    def paint(self, game, tint, size, art):
        if art is None:
            pic = Image.new('RGB', (size, size), mix(tint, CARD, .78))
            d = ImageDraw.Draw(pic)
            d.rectangle((0, 0, size, max(4, size // 28)), tint)
            pad = max(9, size // 13)
            spaced(d, (pad, pad + size // 9), game.system, max(10, size // 13), tint, 1)
            pt = max(13, size // 8)
            y = pad + size // 9 + pt + 8
            for line in deck.lines(game.title, pt, size - 2 * pad, 3 if size > 120 else 2):
                write(d, (pad, y), line, pt, TEXT, 'Bold')
                y += pt + 4
            ext = game.path.suffix[1:].upper() if game.uid != '@demo' else 'NES'
            write(d, (pad, size - pad), ext, max(10, size // 14), SOFT, 'Medium')
            return pic
        back = ImageOps.fit(art, (24, 24), Image.Resampling.BILINEAR).resize((size, size), Image.Resampling.BICUBIC)
        back = Image.blend(back, Image.new('RGB', back.size, INK), .35)
        front = ImageOps.contain(art, (size, size), Image.Resampling.LANCZOS)
        back.paste(front, ((size - front.width) // 2, (size - front.height) // 2))
        return back

    def background(self, game, tint):
        key = (game.uid, self.covers.generation, self.canvas)
        if key == self.bg_key:
            return
        art = self.art(game)
        w, h = self.canvas
        if art is None:
            across = Image.linear_gradient('L').rotate(-90).resize((w, h))
            down = Image.linear_gradient('L').resize((w, h))
            pic = Image.composite(Image.new('RGB', (w, h), INK), Image.new('RGB', (w, h), mix(tint, INK, .62)),
                                  ImageChops.add(across, down, 2.0).point(lambda n: min(255, 40 + n)))
        else:
            pic = ImageOps.fit(art, (32, 19), Image.Resampling.BILINEAR).resize((w, h), Image.Resampling.BICUBIC)
            pic = Image.composite(Image.new('RGB', (w, h), INK), pic, veil((w, h)))
        first = self.bg_new is None
        self.bg_old = pic if first else self.bg_new
        self.bg_new = pic
        self.bg_key = key
        # The first picture appears at once: no fade, and the full JPEG quality.
        self.bg_start = 0 if first or self.still else time.monotonic()

    # Drawing ---------------------------------------------------------------
    def topbar(self, im, d, w):
        im.paste(self.badge, (LEFT - 2, 18), self.badge)
        write(d, (LEFT + 42, 43), 'PortallRetro', 20, TEXT, 'SemiBold')
        x = w - 28
        for i, name in reversed(list(enumerate((t('surprise'), '+ ' + t('add'), t('settings'))))):
            width = int(plex(16).getlength(name)) + 30
            box = (x - width, 17, x, 55)
            self.targets['bar:' + str(i)] = box
            on = self.zone == 'bar' and self.bar == i
            d.rounded_rectangle(box, 19, TEXT if on else None, None if on else '#4a4b50', 1)
            write(d, ((box[0] + box[2]) // 2, 42), name, 16, INK if on else TEXT, 'Medium', 'ms')
            x -= width + 10

    def info(self, d, lib, row, c, w):
        game = lib.current
        key, title, tint, games = row
        x, y = LEFT, 98
        d.rounded_rectangle((x, y - 11, x + 8, y - 3), 2, TINTS.get(game.platform, tint))
        spaced(d, (x + 16, y), game.system if key in ('recent', 'favs', 'demo') else title, 13, SOFT, 1.8)
        if lib.all == [game]:
            write(d, (x, y + 44), t('welcome'), 38, TEXT, 'Bold', limit=w - 2 * LEFT)
            for n, line in enumerate(deck.lines(t('frompc'), 17, min(620, w - 2 * LEFT), 2)):
                write(d, (x, y + 76 + n * 24), line, 17, SOFT, 'Regular')
            return
        pt = 38
        while pt > 26 and face(game.title, pt).getlength(game.title) > w - 2 * LEFT:
            pt -= 2
        write(d, (x, y + 44), game.title, pt, TEXT, 'Bold', limit=w - 2 * LEFT)
        meta = [game.path.suffix[1:].upper() if game.uid != '@demo' else t('catch')]
        if game.uid in lib.favorites:
            meta.insert(0, '★ ' + t('favs'))
        meta.append(f'{c + 1} / {len(games)}')
        write(d, (x, y + 73), '   ·   '.join(meta), 16, SOFT, 'Regular', limit=w - 2 * LEFT)

    def shelf(self, im, d, row, r, s, hx, w, h, mask_y, focus_c):
        key, title, tint, games = row
        near = max(0.0, 1 - abs(r - s))
        size = SMALL + (BIG - SMALL) * near
        centre = TOP + (r - s) * PITCH
        if centre - size / 2 > h - 50 or centre + size / 2 < mask_y - 40:
            return
        step = size + 14 + 4 * near
        head = int(centre - (size + (FOCUSED - size) * near) / 2 - 16)
        cols = hx if key == self.row_key else self.column(row)
        for c, g in enumerate(games):
            off = c - cols
            if off < -2:
                continue
            grow = near * max(0.0, 1 - abs(off))
            side = (FOCUSED - size) / 2 * near * (1 if off > 0 else -1) * min(1.0, abs(off))
            px = int(round(size + (FOCUSED - size) * grow)) // 2 * 2
            cx = LEFT + FOCUSED * near / 2 + size * (1 - near) / 2 + off * step + side
            left, top = int(cx - px / 2), int(centre - px / 2)
            if left > w:
                break
            if left + px < 0:
                continue
            pic = self.tile(g, TINTS.get(g.platform, tint), px)
            im.paste(pic, (left, top), rounded((px, px), max(8, px // 14)))
            if g.uid in self.favs and key != 'favs':
                d.ellipse((left + px - 22, top + 8, left + px - 8, top + 22), STAR)
            if top + px / 2 > mask_y and left >= -px // 3 and left + px <= w + px // 3:
                box = (max(0, left), max(int(mask_y), top), min(w, left + px), min(h - 50, top + px))
                if box[2] - box[0] > 20 and box[3] - box[1] > 20:
                    self.targets[f'tile:{r}:{c}'] = box
            if self.zone == 'shelves' and key == self.row_key and c == focus_c and grow > .5:
                d.rounded_rectangle((left - 5, top - 5, left + px + 4, top + px + 4), max(12, px // 12), None, FOCUS, 3)
        dim = int(150 * (1 - near))
        if dim:
            band = (0, max(0, head - 16), w, min(h, int(centre + size / 2) + 4))
            im.paste(INK, band, Image.new('L', (band[2] - band[0], band[3] - band[1]), dim))
        if head > mask_y - 4:
            colour = TEXT if near > .5 else SOFT
            end = LEFT + spaced(d, (LEFT, head), title, 13, colour, 1.8)
            write(d, (end + 10, head), str(len(games)), 13, tint if near > .5 else '#6d6c68', 'Medium')

    def footer(self, d, w, h, state):
        d.line((LEFT, h - 46, w - LEFT, h - 46), LINE)
        if state.notice:
            write(d, (w // 2, h - 17), state.notice, 16, STAR, 'Medium', 'ms', w - 2 * LEFT)
            return
        x = LEFT
        for keyname, text in (('A', t('play')), ('Y', t('fav')), ('X', t('scan')), ('L R', t('page')),
                              ('SELECT', t('settings'))):
            kw = int(plex(12, 'Bold').getlength(keyname)) + 14
            if x + kw + 12 + plex(15, 'Regular').getlength(text) > w - LEFT:
                break
            d.rounded_rectangle((x, h - 34, x + kw, h - 12), 6, None, '#5a5a5e', 1)
            write(d, (x + kw // 2, h - 18), keyname, 12, TEXT, 'Bold', 'ms')
            x += kw + 8 + int(write(d, (x + kw + 8, h - 17), text, 15, SOFT, 'Regular')) + 22

    def launching(self, im, d, game, w, h):
        self.targets.clear()
        tint = TINTS.get(game.platform, '#8a8f98')
        self.background(game, tint)
        im.paste(self.bg_new)
        im.paste(INK, (0, 0, w, h), Image.new('L', (w, h), 120))
        px = 220
        im.paste(self.tile(game, tint, px), ((w - px) // 2, h // 2 - 170), rounded((px, px), 16))
        write(d, (w // 2, h // 2 + 100), game.title, 30, TEXT, 'Bold', 'ms', w - 80)
        write(d, (w // 2, h // 2 + 138), t('starting') + '…', 17, SOFT, 'Regular', 'ms')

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
                ('profile', t('fast' if cfg.get('small') else 'native'), t('restart')),
                ('online', t('on' if cfg.get('online') else 'off'), t('privacy')),
                ('audio', t('on' if cfg.get('audio') else 'off'), t('audiohelp')),
                ('motion', t('off' if cfg.get('still') else 'on'), t('motionhelp')))):
            y = 142 + n * 67
            box = (30, y, w - 30, y + 60)
            self.targets['option:' + str(n)] = box
            d.rounded_rectangle(box, 12, CARD, FOCUS if state.option == n else None, 2)
            write(d, (50, y + (26 if hint else 37)), t(name), 19, TEXT, 'SemiBold', limit=w - 304)
            write(d, (w - 50, y + (26 if hint else 37)), value, 17, TEXT, 'Medium', 'rs', 190)
            if hint:
                write(d, (50, y + 48), hint, 14, SOFT, 'Regular', limit=w - 100)

    def home(self, lib, state):
        self.units = self.canvas
        self.targets.clear()
        self.still = bool(lib.cfg.get('still'))
        w, h = self.canvas
        im = Image.new('RGB', self.canvas, INK)
        d = ImageDraw.Draw(im)
        now = time.monotonic()
        moving = False
        if state.page:
            self.panel(d, lib, state)
            deck_footer(self, d, w, h, state)
        elif state.pending:
            self.launching(im, d, state.pending, w, h)
        elif lib.all:
            if lib.tab:
                lib.tab = 0
                lib.filter()
            rows = self.shelves(lib)
            if not self.row_key and not lib.pos:
                # First picture: start on the first shelf, not on the first title of the alphabet.
                lib.pos = lib.all.index(rows[0][3][0])
                self.row_key = rows[0][0]
            r, c = self.locate(lib, rows)
            keys = tuple(k for k, *_ in rows)
            if keys != self.rows_seen or rows[r][0] != self.row_key:
                # A new or removed shelf (favourite, first game played): no slide from a stale place.
                self.rows_seen = keys
                self.v.snap(r)
                self.h.snap(c)
                self.row_key = rows[r][0]
            elif self.h.b != c:
                self.h.go(c, now, 0 if self.still else .18)
            self.memory[self.row_key] = lib.current.uid
            self.favs = lib.favorites
            tint = rows[r][2] if rows[r][0] not in ('recent', 'favs', 'demo') else TINTS.get(lib.current.platform, '#8a8f98')
            self.background(lib.current, tint)
            k = 1.0 if self.still else ease((now - self.bg_start) / .26)
            im.paste(self.bg_new if k >= 1 else Image.blend(self.bg_old, self.bg_new, k))
            s, hx = self.v.value(now), self.h.value(now)
            mask_y = MASK
            for n, row in enumerate(rows):
                if abs(n - s) < 3.2:
                    self.shelf(im, d, row, n, s, hx, w, h, mask_y, c)
            top = int(mask_y) - 2
            strip = (self.bg_new if k >= 1 else Image.blend(self.bg_old, self.bg_new, k)).crop((0, 0, w, top + 10))
            im.paste(strip.crop((0, 0, w, top)), (0, 0))
            im.paste(strip.crop((0, top, w, top + 10)), (0, top), fade(w, 10))
            for key in [k for k in self.targets if k.startswith('tile:')]:
                if self.targets[key][1] < top + 10:
                    del self.targets[key]
            self.topbar(im, d, w)
            self.info(d, lib, rows[r], c, w)
            self.footer(d, w, h, state)
            moving = self.v.busy(now) or self.h.busy(now) or k < 1
        self.quality = QUICK if moving else CALM
        self.settle = moving
        return im.resize(self.size, Image.Resampling.LANCZOS) if im.size != self.size else im


def deck_footer(view, d, w, h, state):
    d.line((24, h - 46, w - 24, h - 46), LINE)
    if state.page == 'pads':
        text = t('legacy') if not state.players.multi else 'P1  /  P2  /  P3  /  P4'
        write(d, (w // 2, h - 17), text, 16, SOFT, 'Medium', 'ms', w - 50)
    elif state.notice:
        write(d, (w // 2, h - 17), state.notice, 16, STAR, 'Medium', 'ms', w - 50)
    else:
        write(d, (w // 2, h - 17), f"↕ {t('choose')}   ·   A {t('ok')}   ·   B {t('back')}", 16, SOFT, 'Medium', 'ms')
