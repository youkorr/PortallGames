"""Local read-only ROM catalogue. Never interpret a filename as an option or a core."""
from dataclasses import dataclass
import json
from pathlib import Path
import re

# Folder -> display name, module, accepted single-file formats.
SYSTEMS = {
    "psp": ("PSP", "ppsspp", "iso cso pbp"),
    "psx": ("PlayStation", "pcsx_rearmed", "chd pbp cue"),
    "nes": ("NES", "nestopia", "nes"),
    "snes": ("Super Nintendo", "bsnes_mercury_performance", "sfc smc"),
    "gb": ("Game Boy", "gambatte", "gb"),
    "gbc": ("Game Boy Color", "gambatte", "gbc"),
    "gba": ("Game Boy Advance", "mgba", "gba"),
    "nds": ("Nintendo DS", "desmume", "nds"),
    "megadrive": ("Mega Drive", "genesis_plus_gx", "md gen bin"),
    "mastersystem": ("Master System", "genesis_plus_gx", "sms"),
    "gamegear": ("Game Gear", "genesis_plus_gx", "gg"),
}
APP = Path(__file__).resolve().parent


@dataclass(frozen=True)
class Game:
    uid: str
    path: Path
    platform: str
    title: str

    @property
    def system(self):
        return SYSTEMS[self.platform][0]

    @property
    def core(self):
        name = SYSTEMS[self.platform][1] + "_libretro.so"
        return APP / "pad" / name


def scan(root):
    games = []
    for folder, (_, _, formats) in SYSTEMS.items():
        path = root / folder
        if not path.is_dir() or path.is_symlink():
            continue
        for rom in path.rglob("*"):
            rel = rom.relative_to(root)
            if any(part.startswith(".") for part in rel.parts):
                continue
            if rom.suffix[1:].lower() not in formats.split() or rom.is_symlink():
                continue
            if not rom.is_file() or not rom.stat().st_size:
                continue
            title = re.sub(r"(?:\s*\([^()]+\)|\s*\[[^\]]+\])+$", "", rom.stem)
            games.append(Game(str(rel), rom, folder, title.strip() or rom.stem))
    games.sort(key=lambda g: (g.title.casefold(), g.uid))
    games.append(Game("@demo", APP / "Comete.nes", "nes", "Comète"))
    return games


class Library:
    def __init__(self, root, data):
        self.root = root
        self.file = data / "library.json"
        self.favorites = set()
        self.recent = []
        if self.file.is_file():
            state = json.loads(self.file.read_text())
            self.favorites = set(state["favorites"])
            self.recent = state["recent"]
        self.all = scan(root)
        self.tab = self.pos = 0
        self.filter()

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(favorites=sorted(self.favorites), recent=self.recent)))
        tmp.replace(self.file)

    def filter(self):
        if self.tab == 1:
            self.games = [g for g in self.all if g.uid in self.favorites]
        elif self.tab == 2:
            games = {g.uid: g for g in self.all}
            self.games = [games[k] for k in self.recent if k in games]
        else:
            self.games = self.all
        self.pos = max(0, min(self.pos, len(self.games)-1))

    @property
    def current(self):
        return self.games[self.pos] if self.games else None

    def played(self, game):
        self.recent = [game.uid] + [uid for uid in self.recent if uid != game.uid][:31]
        self.save()
        if self.tab == 2:
            self.pos = 0
            self.filter()

    def action(self, event):
        if event == "refresh":
            self.all = scan(self.root)
        elif event == "fav" and self.current:
            self.favorites.symmetric_difference_update([self.current.uid])
            self.save()
        elif event in ("up", "down") and self.games:
            self.pos = (self.pos + (1 if event == "down" else -1)) % len(self.games)
        elif event in ("next", "prev"):
            self.pos += 4 if event == "next" else -4
        elif event in ("left", "right"):
            self.tab = (self.tab + (1 if event == "right" else -1)) % 3
            self.pos = 0
        elif event.startswith("tab:"):
            self.tab = int(event[4:])
            self.pos = 0
        elif event.startswith("row:"):
            self.pos = int(event[4:])
        self.filter()
