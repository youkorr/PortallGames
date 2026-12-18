"""Read-only import. System choices and artwork live in /data, never in the ROM tree."""
from pathlib import Path
import json
import re
import tempfile
from library import Game, Library, SYSTEMS, scan

def save(path, data):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as out:
        json.dump(data, out)
    Path(out.name).replace(path)

def title(stem):
    return re.sub(r'(?:\s*\([^()]+\)|\s*\[[^]]+\])+$', '', stem).strip() or stem


def iso_dir(f, record=None):
    """Read only bounded ISO9660 directories, no mounting or extraction."""
    if record is None:
        f.seek(16*2048)
        pvd = f.read(2048)
        if pvd[:7] != b'\x01CD001\x01' or pvd[128:130] != b'\x00\x08':
            return {}
        record = pvd[156:190]
    if len(record) < 34 or not record[25] & 2:
        return {}
    size = int.from_bytes(record[10:14], 'little')
    if not 0 < size <= 256*1024:
        return {}
    f.seek(2048*int.from_bytes(record[2:6], 'little'))
    data = f.read(size)
    entries = {}
    i = 0
    while i < len(data):
        n = data[i]
        if n == 0:
            i = (i//2048+1)*2048
            continue
        if n < 34 or i+n > len(data):
            break
        item = data[i:i+n]
        entries[item[33:33+item[32]].split(b';')[0].upper()] = item
        i += n
    return entries


def iso_bytes(f, record, limit):
    if not record or record[25] & 2:
        return b''
    size = int.from_bytes(record[10:14], 'little')
    if not 0 < size <= limit:
        return b''
    f.seek(2048*int.from_bytes(record[2:6], 'little'))
    return f.read(size)


def identify(path):
    if path.suffix.lower() != '.iso':
        return None
    with path.open('rb') as f:
        head = f.read(32)
        if head[24:28] == bytes.fromhex('5d1c9ea3'):
            return 'wii'
        if head[28:32] == bytes.fromhex('c2339f3d'):
            return 'gamecube'
        files = iso_dir(f)
        if b'PSP_GAME' in files:
            return 'psp'
        if b'PS3_GAME' in files:
            return 'ps3'
        if re.search(rb'(?im)^\s*BOOT2\s*=', iso_bytes(f, files.get(b'SYSTEM.CNF'), 16384)):
            return 'ps2'
    return None


class Shelf(Library):
    def __init__(self, root, data):
        super().__init__(root, data)
        self.settings = data / 'salon.json'
        try:
            self.cfg = json.loads(self.settings.read_text())
        except FileNotFoundError:
            self.cfg = {}
        self.assigned = self.cfg.setdefault('systems', {})
        self.reload(self.all)
        self.pos = 0

    def toggle(self, key):
        self.cfg[key] = not self.cfg.get(key, False)
        save(self.settings, self.cfg)

    def reload(self, games=None):
        current = self.current
        self.unresolved = []
        self.ignored = 0
        # The catalogue already handles all 27 subfolders, including multi-file layouts.
        if games is None:
            games = scan(self.root)
        items = [g for g in games if g.uid != '@demo' and '/' in g.uid]
        demo = next(g for g in games if g.uid == '@demo')
        for path in sorted(self.root.iterdir()) if self.root.is_dir() else ():
            try:
                if path.name.startswith('.') or path.is_symlink() or not path.is_file() or not path.stat().st_size:
                    continue
                ext = path.suffix[1:].lower()
                if ext in ('jpg','jpeg','png','txt','nfo','part','tmp','crdownload'):
                    continue
                choices = [k for k,(_,_,types) in SYSTEMS.items() if ext in types.split()]
                if not choices or ext in ('bin','rpx','self','xex','ccd','cue','gdi'):
                    self.ignored += 1
                    continue
                system = self.assigned.get(path.name)
                if system not in choices:
                    system = choices[0] if len(choices)==1 else identify(path)
                if system not in choices:
                    self.unresolved.append((path, choices))
                    continue
                items.append(Game(path.name, path, system, title(path.stem)))
            except OSError:
                self.ignored += 1
        self.all = sorted(items, key=lambda g: (g.title.casefold(), g.uid)) + [demo]
        self.filter()
        if current in self.games:
            self.pos = self.games.index(current)

    def assign(self, index, system):
        path, options = self.unresolved[index]
        if system not in options:
            raise ValueError('Console incompatible')
        self.assigned[path.name] = system
        save(self.settings, self.cfg)
        self.tab = 0
        self.reload()
        self.pos = next((i for i,g in enumerate(self.games) if g.path==path), 0)

    def action(self, event):
        if event == 'refresh':
            self.reload()
        elif event in ('prev','next'):
            self.pos = (self.pos + (-1 if event=='prev' else 1)) % max(len(self.games),1)
        else:
            super().action(event)
