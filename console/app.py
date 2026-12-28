"""PortallGames 1.0 preview. One paired-by-ID P4 on a trusted LAN, no VM or VNC."""
import ctypes
import io
import os
from pathlib import Path
import select
import signal
import socket
import struct
import sys
import tempfile
import time

from PIL import Image, features

import connect
from library import SYSTEMS, Library, Game
from retro import Retro, controls, using_render_node
from ui import View

DATA = Path("/data")
ROMS = Path("/roms")
ZERO = (0,)*6
BOTH = (1 << 4) | (1 << 5)
ACTIONS = {0:"play", 1:"back", 2:"refresh", 3:"fav", 4:"prev", 5:"next", 9:"play",
           16:"up", 17:"down", 18:"left", 19:"right"}


def read(sock, count):
    buf = bytearray()
    while len(buf) < count:
        part = sock.recv(count-len(buf))
        if not part:
            raise EOFError("Écran déconnecté")
        buf.extend(part)
    return bytes(buf)


def resolution(hello):
    if len(hello) != 7 or hello[:3] != b"PG2":
        raise ValueError("PortallGames 1.0 ou PortallAuto 0.7.1 requis")
    w,h = struct.unpack_from("<HH", hello, 3)
    if not (320 <= w <= 1920 and 240 <= h <= 1080):
        raise ValueError(f"Taille du Launcher invalide {w}×{h}")
    return w,h


def picture(im, n, quality, tables=False, steps=None):
    """tables: the picture's own Huffman tables, 6 to 20 % lighter for 2 ms more. steps: its own quantization tables, in
    place of the usual ones at this quality. The P4 builds its decoder's from those each picture brings, whichever they are."""
    for level in (dict(qtables=steps) if steps else dict(quality=quality), dict(quality=42)):
        buf = io.BytesIO()
        # 4:2:0 by default; panel pictures ask for 4:2:2 (salon/transport.py).
        im.save(buf, "JPEG", subsampling=im.info.get("pg_subsampling", 2), optimize=tables, **level)
        if buf.tell() <= 1 << 20:
            return struct.pack("<HBBHHHHI",0,3,0,0,0,*im.size,(buf.tell()<<10)|(n%1024)) + buf.getvalue()
    raise ValueError("JPEG trop grand")


class Session:
    def __init__(self, size, lib, retro):
        self.lib = lib
        self.view = View(size)
        self.retro = retro
        self.mask = self.touch = 0
        self.axes = ZERO
        self.contact = self.show_pad = self.selection = False
        self.game = self.still = self.pending = None
        self.tracked = False
        self.shortcuts = 0.0
        self.notice = ""
        self.dirty = True

    def action(self, event):
        if self.pending:
            return
        if not self.game:
            self.notice = ""
            if event == "play" and self.lib.current:
                self.pending = self.lib.current
                self.notice = "Lancement de " + self.pending.title + "…"
            elif event == "back":
                self.lib.action("tab:0")
            else:
                self.lib.action(event)
                if event == "refresh":
                    self.notice = "Bibliothèque actualisée"
        elif not self.retro.paused:
            if event == "pause":
                self.retro.pause(True)
                self.selection = 0
                self.still = self.retro.frame()
                self.touch = 0
            elif event == "pad":
                self.show_pad = not self.show_pad
        elif event in ("up","down"):
            self.selection = 1 - self.selection
        elif event == "leave" or (event == "play" and self.selection):
            self.finish()
        elif event in ("play","resume","back"):
            self.retro.pause(False)
            self.still = None
        self.dirty = True

    def finish(self, notice=""):
        self.retro.stop()
        self.still = self.game = None
        self.touch = 0
        self.notice = notice
        self.dirty = True

    def tick(self):
        if self.game:
            status = self.retro.process.poll()
            if status is not None:
                print("PG arrêt RetroArch •", self.game.platform, "• code", status, flush=True)
                self.finish("Jeu fermé. Vérifie le fichier et les journaux." if status or not self.tracked else "")
            elif not self.tracked and time.monotonic() - self.retro.started > 2:
                if os.getenv("PG_RENDER") == "intel":
                    if using_render_node(self.retro.process.pid):
                        print("DRM OK • RetroArch utilise renderD128", flush=True)
                    else:
                        print("Attention, renderD128 absent des fichiers ouverts par RetroArch",flush=True)
                self.lib.played(self.game)
                self.tracked = True

    def render(self):
        self.dirty = False
        if self.game:
            if self.retro.paused:
                return self.view.pause(self.still, self.selection)
            return self.view.play(self.retro.frame(), self.show_pad, time.monotonic() < self.shortcuts)
        return self.view.render(self.lib, self.notice)

    def launch(self):
        game, self.pending = self.pending, None
        if game.path.is_file() and not game.path.is_symlink() and game.core.is_file():
            self.retro.start(game)
            self.game = game
            self.shortcuts = time.monotonic() + 4
            self.tracked = self.show_pad = False
        else:
            self.notice = "Jeu ou cœur absent. Actualise la bibliothèque."
            self.lib.action("refresh")
        self.dirty = True

    def pad(self, data):
        mask, *axes = struct.unpack("<I4h2H", data)
        self.axes = axes
        nav = mask
        if not self.game or self.retro.paused:
            for i, val in enumerate(axes[:2]):
                if abs(val) > 16000:
                    nav |= 1 << ((16 if i else 18) + int(val > 0))
        edge = nav & ~self.mask
        self.mask = nav
        if self.game and not self.retro.paused:
            if mask & BOTH == BOTH and edge & BOTH:
                self.action("pause")
        else:
            for bit, event in ACTIONS.items():
                if edge & (1 << bit):
                    self.action(event)
                    break
        self.keys()

    def fingers(self, data):
        points = [(x,y) for _,x,y in struct.iter_unpack("<BHH", data)]
        hits = list(self.view.hits(points))
        if self.game and points:
            self.shortcuts = time.monotonic() + 4
        self.touch = 0
        if len(points) < 3 and not self.contact and hits and not hits[0].isdigit():
            self.action(hits[0])
        if self.game and not self.retro.paused and len(points) < 3:
            for hit in hits:
                if hit.isdigit():
                    self.touch |= 1 << int(hit)
        self.contact = bool(points)
        self.keys()

    def keys(self):
        if self.game and not self.retro.paused:
            self.retro.keys(controls(self.touch | self.mask,self.axes,self.game.platform))


def serve(sock, lib):
    sock.settimeout(4)
    if sock.family == socket.AF_INET:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    size = resolution(read(sock,7))
    print("PortallGames • écran du Launcher", *size, flush=True)
    retro = Retro(DATA,size)
    session = Session(size,lib,retro)
    try:
        pump(sock,session)
    finally:
        retro.close()


def fps_limit(value):
    if value not in ("0", "30", "45", "60"):
        raise ValueError("Cadence attendue 30, 45, 60 ou 0 (libre)")
    return int(value)


def rate():
    try:
        return fps_limit(Path("/tmp/pg-fps").read_text().strip())
    except FileNotFoundError:
        return fps_limit(os.getenv("PG_FPS", "30"))


def next_frame(start, fps):
    # Budget includes capture + JPEG + send. One outstanding frame at most.
    return start + 1/fps if fps else start


def pump(sock, session):
    last = due = sent = 0
    last_report = time.monotonic()
    waiting = timing = None
    fps = rate()
    print("Cadence", fps or "libre", flush=True)
    stats_at = None
    count = 0
    totals = [0.0]*4
    while True:
        now = time.monotonic()
        session.tick()
        if now - last_report > 10:
            raise TimeoutError("Plus de nouvelles de la carte")
        if waiting and now - waiting > 6:
            raise TimeoutError("Pas de confirmation du P4")
        live = session.game and not session.retro.paused
        if not live:
            stats_at = None
            timing = None
            due = 0
        elif stats_at is None:
            stats_at = now
            count = 0
            totals = [0.0]*4
            fps = rate()
        if not waiting and (session.dirty or (live and now>=due)):
            frame = session.render()
            captured = time.monotonic()
            packet = picture(frame,sent,76 if live else 91)
            encoded = time.monotonic()
            sock.sendall(packet)
            waiting = last = time.monotonic()
            timing = (captured-now, encoded-captured, waiting-encoded) if live else None
            due = next_frame(now,fps) if live else 0
            sent += 1
            if session.pending:
                session.launch()
        elif not waiting and not live and now-last >= 3:
            sock.sendall(struct.pack("<HBBHHHHI",0,255,0,0,0,0,0,0))
            last = now
        delay = max(0, due-time.monotonic()) if live and not waiting else .1
        if not select.select([sock],[],[],delay)[0]:
            continue
        key = read(sock,1)
        if key == b"R":
            if waiting and timing and stats_at is not None:
                stamp = time.monotonic()
                count += 1
                for i, t in enumerate((*timing, stamp-waiting)):
                    totals[i] += t
                duration = stamp - stats_at
                if duration >= 5:
                    capture,jpeg,send,ack = (t*1000/count for t in totals)
                    print(f"En jeu • {count/duration:.1f} ACK/s • cible={fps or 'libre'} "
                          f"capture_ms={capture:.1f} jpeg_ms={jpeg:.1f} "
                          f"envoi_ms={send:.1f} attente_ACK_ms={ack:.1f}",flush=True)
                    stats_at = None
            waiting = timing = None
        elif key == b"J":
            session.pad(read(sock,16))
            last_report = time.monotonic()
        elif key == b"T":
            n = read(sock,1)[0]
            if n>5:
                raise ValueError("Nombre de contacts")
            session.fingers(read(sock,5*n))
        else:
            raise ValueError("Commande P4 inconnue")


def check():
    if not features.check("xcb"):
        raise RuntimeError("Pillow sans capture X11")
    for folder in SYSTEMS:
        core = Game("",Path(),folder,"").core
        handle = ctypes.CDLL(str(core))
        for symbol in ("retro_init", "retro_load_game", "retro_run", "retro_set_input_state"):
            getattr(handle,symbol)
    print(len(SYSTEMS),"systèmes configurés, modules chargés")
    with tempfile.TemporaryFile(dir=DATA):
        pass
    lib = Library(ROMS, DATA)
    print("Jeux détectés",len(lib.all)-1)
    for game in lib.all:
        if not os.access(game.path,os.R_OK):
            print("Fichier illisible",repr(game.path.name))
    # Run NES through the whole screen protocol before switching over from the old bridge.
    from smoke import smoke
    smoke((1024,600),Path("/empty"))


def main():
    os.umask(0o077)
    # Xvfb also works without this directory, but logs an alarming warning.
    Path("/tmp/.X11-unix").mkdir(exist_ok=True)
    Path(os.environ["HOME"]).mkdir(exist_ok=True)
    Path(os.environ["XDG_RUNTIME_DIR"]).mkdir(mode=0o700,exist_ok=True)
    if "--check" in sys.argv:
        check()
        print("Autotest PortallGames OK")
        return
    panel = connect.config(os.environ["PG_SCREEN"].upper())
    lib = Library(ROMS, DATA)
    print("PortallGames 1.0 • aperçu 2 •", len(lib.all)-1, "jeu(x) + Comète", flush=True)
    while True:
        try:
            target = connect.discover(panel)
            print("Connexion", *target, flush=True)
            with socket.create_connection(target,4) as sock:
                serve(sock, lib)
        except (OSError, EOFError, ValueError) as err:
            print("Reconnexion",repr(err),flush=True)
            time.sleep(2)


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    main()
