#!/bin/bash
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
#
# PortallRetro • le même jeu sur un Guition 10 pouces avec Portall, pour comparer avec le launcher.
# À exécuter en root dans le terminal Unraid :
#
#   bash PortallRetro-test-guition.sh [adresse IP du Guition]
#
# Rien n'est installé ni modifié : ni sur le Guition, ni dans le conteneur PortallRetro, ni dans les sauvegardes.
# Un conteneur temporaire, avec les mêmes protections, lance le dernier jeu joué et disparaît à la fin.
# Avant : quitter le jeu sur le launcher, et arrêter le module Portall dans Home Assistant (sinon, le script l'attend).
set -euo pipefail
app=PortallRetro
test=PortallRetro-test
owner=portallretro-1
work=/tmp/portallretro-test-guition-1
node=/dev/dri/renderD128
fail(){ echo "ARRÊT : $*" >&2; exit 1; }
field(){ docker container inspect -f "$1" "$app"; }
screen=${1:-portall-guit-10-p4}
[[ $screen =~ ^[A-Za-z0-9][A-Za-z0-9.-]{0,62}$ ]] || fail 'Donne seulement l’adresse IP du Guition, par exemple 192.168.1.50.'
[[ $(id -u) == 0 ]] || fail 'Exécuter en root dans le terminal Unraid.'
command -v docker >/dev/null || fail 'Docker est absent.'
docker container inspect "$app" >/dev/null 2>&1 || fail "Conteneur $app absent."
if docker container inspect "$test" >/dev/null 2>&1; then fail 'Un test est déjà en cours. Attends sa fin, puis relance.'; fi
now=$(docker logs --since 13s "$app" 2>&1 || true)
if grep -qa '^En jeu ' <<<"$now"; then fail 'Un jeu tourne encore sur le launcher. Quitte-le, puis relance la commande.'; fi

# The last game played on the launcher: the same one runs here, and its log is the other column of the table.
mkdir -p "$work"
chmod 755 "$work"
docker logs "$app" 2>&1 | LC_ALL=C awk '
    /^Launcher /{ l=$0 }
    /^Image • /{ i=$0 }
    /^Démarrage /{ d=$0; from=l; how=i; n=0 }
    /^En jeu /{ row[n++]=$0 }
    END{ if(d!=""){ print from; print how; print d; for(k=n>12?n-12:0;k<n;k++) print row[k] } }' > "$work/avant.txt"
grep -qa '^Démarrage ' "$work/avant.txt" ||
    fail 'Aucune partie dans le journal. Joue une minute sur le launcher, quitte le jeu, puis relance cette commande.'

used=$(field '{{.Config.Image}}')
image=portallretro:essai-image3
docker image inspect "$image" >/dev/null 2>&1 || image=$used
[[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$image") == "$owner" ]] || fail "Image inattendue : $image"
roms=$(field '{{range .Mounts}}{{if eq .Destination "/roms"}}{{.Source}}{{end}}{{end}}')
[[ -d $roms && $roms != / ]] || fail 'Dossier des jeux introuvable.'

# The same means as the container's, and its settings but for the screen it belongs to.
cpus=$(field '{{.HostConfig.NanoCpus}}')
memory=$(field '{{.HostConfig.Memory}}')
((cpus > 0)) || cpus=2000000000
((memory > 0)) || memory=2147483648
opts=(--cpus "$(LC_ALL=C awk -v n="$cpus" 'BEGIN{ printf "%.2f", n/1e9 }')" --memory "$memory")
other=()
if [[ $image != "$used" ]]; then other=(autre); fi
settings=$(field '{{range .Config.Env}}{{println .}}{{end}}')
while IFS= read -r one; do
    if [[ $one =~ ^(PG_FPS|PG_RENDER|PG_SATURN|PG_PS2|PORTALL_[A-Z_]+)= ]]; then opts+=(-e "$one"); fi
done <<<"$settings"
if grep -qx 'PG_RENDER=intel' <<<"$settings"; then
    [[ -c $node ]] || fail 'GPU Intel renderD128 absent.'
    opts+=(--device "$node:$node:rw" --group-add "$(stat -c %g "$node")")
fi

cat > "$work/guition.py" <<'FIN_PYTHON'
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""The same game on a Portall screen as on the launcher's, to see what differs. Nothing is installed on the screen.

guition.py SCREEN BEFORE [OTHER]      SCREEN: its address, or its name on the network. BEFORE: the log of the launcher's last
game. OTHER: another version of the server ran it.

PortallRetro's own server runs here. In place of the app, this passes its pictures on to port 5000 of the screen, where Portall
takes packets with the same 16 bytes in front, and answers once the screen has them: TCP tells how many bytes have arrived.
The board serves one sender at a time, so Portall's add-on must let go of the screen."""
import io
import math
import os
import re
import select
import socket
import statistics
import struct
import subprocess
import sys
import time
from collections import deque
from pathlib import Path

HERE = os.environ.get('PG_APP', '/opt/pg')
sys.path.insert(0, HERE)
from PIL import Image, ImageDraw  # noqa: E402

CLOCK = time.monotonic
PORT = int(os.environ.get('PORTALL_PORT', '5000'))
WIDTH, HEIGHT = 800, 1280           # the panel, upright; the player holds it on its side
HEAD = struct.Struct('<HBBHHHHI')
TURNS = {1: Image.Transpose.ROTATE_90, 3: Image.Transpose.ROTATE_270}
# The board may keep the answer to the last bytes for a quarter of a second: a picture is there when all but these are.
TAIL = 8192
GOOD, MOST = int(os.environ.get('MESURES', '10')), int(os.environ.get('DUREE', '110'))


class Refused(Exception):
    pass


# --- the screen on the network -------------------------------------------------------------------------------------

def name_at(data, at):
    """A name of a DNS answer, and where it ends."""
    parts, end = [], None
    for _ in range(64):
        size = data[at]
        if size >= 192:
            end = end or at + 2
            at = (size & 63) << 8 | data[at + 1]
        elif size:
            parts.append(data[at + 1:at + 1 + size])
            at += 1 + size
        else:
            return b'.'.join(parts).lower(), end or at + 1
    raise ValueError


def address_in(data, name):
    asked, *counts = struct.unpack_from('>4H', data, 4)
    at = 12
    for _ in range(asked):
        at = name_at(data, at)[1] + 4
    for _ in range(sum(counts)):
        found, at = name_at(data, at)
        kind, _, _, size = struct.unpack_from('>HHIH', data, at)
        at += 10
        if kind == 1 and size == 4 and found == name.encode().lower() + b'.local':
            return socket.inet_ntoa(data[at:at + 4])
        at += size


def find(name):
    if re.fullmatch(r'\d+(\.\d+){3}', name):
        return name
    name = name.removesuffix('.local')
    question = struct.pack('>6H', 0, 0, 1, 0, 0, 0) + b''.join(bytes([len(p)]) + p.encode() for p in (name, 'local'))
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.settimeout(1)
        for _ in range(5):
            try:
                sock.sendto(question + struct.pack('>B2H', 0, 1, 1), ('224.0.0.251', 5353))
                while True:
                    try:
                        found = address_in(sock.recvfrom(4096)[0], name)
                    except (ValueError, IndexError, struct.error):
                        continue
                    if found:
                        return found
            except OSError:             # no answer yet
                pass
    raise Refused(f"Je ne trouve pas « {name} » sur le réseau.\n"
                  "Relance la même commande avec l’adresse IP du Guition à la fin (champ « host » de cet écran dans Portall).")


def knock(address, port):
    """Does anything of the board answer there? A refusal is an answer."""
    try:
        socket.create_connection((address, port), 3).close()
    except ConnectionRefusedError:
        pass
    except OSError:
        return False
    return True


def reach(address):
    """The line to the screen, once nobody else has it.

    The board serves one sender and lets one more wait, which hears nothing. Any other gets no answer at all, as if the board
    were not there. A line that waits is kept: closed, it would still hold that one place until the sender before it leaves."""
    told, hint, stop = False, 0, CLOCK() + 6
    while True:
        sock = why = None
        try:
            sock = socket.create_connection((address, PORT), 4)
        except ConnectionRefusedError:
            if not told:
                raise Refused(f"Le Guition répond à {address}, mais Portall n’écoute pas sur son port {PORT}.\n"
                              "A-t-il bien le firmware Portall ? S’il vient de démarrer, attends dix secondes et relance.") from None
            time.sleep(1)
        except OSError as err:          # nothing comes back
            why = err.strerror or err
        if sock:
            # A board that starts again says nothing to a line it has forgotten, unless it is asked.
            for option, value in ((socket.TCP_NODELAY, 1), (socket.TCP_KEEPIDLE, 5), (socket.TCP_KEEPINTVL, 2), (socket.TCP_KEEPCNT, 5)):
                sock.setsockopt(socket.IPPROTO_TCP, option, value)
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
        while True:
            now = CLOCK()
            if sock and select.select([sock], [], [], 1)[0]:
                try:
                    if sock.recv(1, socket.MSG_PEEK):       # its greeting
                        if told:
                            print('Le Guition est libre, le test commence.', flush=True)
                        return sock
                except OSError:
                    pass
                sock.close()
                sock = None
            if not told and (why or now > stop):
                if why and not (knock(address, 6053) or knock(address, 5999)):       # ESPHome's port, and one with nobody
                    raise Refused(f"Rien ne répond à {address} ({why}).\nLe Guition est-il allumé ? Est-ce bien son adresse ?")
                told, hint, stop = True, now + 75, now + 420
                print("Le Guition répond, mais il est déjà pris : Portall lui envoie encore sa page, et il n’accepte qu’un expéditeur.\n"
                      "Dans Home Assistant : Paramètres → Modules complémentaires (ou Applications) → Portall → Arrêter.\n"
                      "Laisse cette fenêtre ouverte : le test commencera tout seul…", flush=True)
            elif told and now > hint:
                hint = stop
                print("Toujours pris. Si Portall est déjà arrêté, débranche le Guition cinq secondes et rebranche-le : j’attends son retour…",
                      flush=True)
            if told and now > stop:
                raise Refused("Le Guition est resté pris. Arrête Portall, rallume le Guition, puis relance la commande.")
            if not sock:
                break


class Screen:
    """Portall's port. What is sent waits here, so that the time each byte arrives can be watched."""
    LONG = {ord('S'): 2, ord('A'): 3, ord('C'): 2, ord('H'): 2, ord('K'): 5}

    def __init__(self, address):
        self.sock = reach(address)
        self.out = deque()
        self.asked = self.number = self.fingers = self.taps = 0
        self.said = b''
        self.awake = None
        self.turn = int(os.environ.get('SENS', '3'))
        self.sock.setblocking(False)
        self.base = self.tcp()[0]
        self.got = 0

    def tcp(self):
        """Bytes arrived, shortest way there and back, time spent sending, of which held back by the board, sent, sent again."""
        raw = self.sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 232)
        return struct.unpack_from('<Q', raw, 120) + struct.unpack_from('<I', raw, 148) + struct.unpack_from('<2Q', raw, 168) \
            + struct.unpack_from('<2Q', raw, 200)

    def send(self, data):
        self.out.append(memoryview(data))
        self.asked += len(data)

    def picture(self, jpeg, w, h):
        """In the middle of the panel."""
        # The decoder fills whole blocks of 16. Named as they are, they reach the panel in one go and not line by line.
        w = (w + 15) & ~15
        self.number = (self.number + 1) % 1024
        self.send(HEAD.pack(0, 3, 0, (WIDTH - w) // 2, (HEIGHT - h) // 2, w, h, len(jpeg) << 10 | self.number) + jpeg)

    def listen(self, data):
        if not data:
            raise EOFError
        self.said += data
        while self.said:
            kind = self.said[0]
            size = self.LONG.get(kind, 1)
            if kind == ord('T'):
                size = 2 + 5 * self.said[1] if len(self.said) > 1 else 2
            if len(self.said) < size:
                return
            if kind == ord('S'):
                if self.awake and not self.said[1]:
                    print('  (le Guition passe en veille : la mesure continue ; touche-le pour revoir l’image)', flush=True)
                self.awake = bool(self.said[1])
            if kind == ord('T'):
                count = self.said[1]
                self.taps += bool(count and not self.fingers)
                self.fingers = count
            self.said = self.said[size:]

    def work(self, wait, *others):
        """Send what can be, hear what the screen says; which of the others have something to read."""
        ready, room, _ = select.select([self.sock, *others], [self.sock] if self.out else [], [], wait)
        while room and self.out:
            try:
                n = self.sock.send(self.out[0])
            except BlockingIOError:
                break
            if n < len(self.out[0]):
                self.out[0] = self.out[0][n:]
                break
            self.out.popleft()
        if self.sock in ready:
            self.listen(self.sock.recv(4096))
        self.got = self.tcp()[0] - self.base
        return ready

    def empty(self, most=10):
        """All of it sent, and nearly all of it there."""
        stop = CLOCK() + most
        while (self.out or self.got < self.asked - TAIL) and CLOCK() < stop:
            self.work(.01)


# --- what it shows ---------------------------------------------------------------------------------------------------

def font(size, bold=False):
    from ui import font as ours
    return ours(size, bold)


def jpeg(im, turn, quality, subsampling=1):
    buf = io.BytesIO()
    im.transpose(TURNS[turn]).save(buf, 'JPEG', quality=quality, subsampling=subsampling, optimize=True)
    return buf.getvalue()


def page(screen, title, *lines):
    im = Image.new('RGB', (HEIGHT, WIDTH), '#101a2d')
    d = ImageDraw.Draw(im)
    d.rectangle((0, 0, HEIGHT, 10), '#7c5cff')
    d.text((HEIGHT // 2, 250), title, 'white', font(64, True), 'mm')
    for n, line in enumerate(lines):
        d.text((HEIGHT // 2, 370 + 64 * n), line, '#c8d2e6', font(36), 'mm')
    screen.picture(jpeg(im, screen.turn, 90, 0), WIDTH, HEIGHT)


def upright(screen):
    """Which way up is it? A touch turns it over: that needs no knowledge of how the touches are laid out."""
    def ask():
        page(screen, 'PortallRetro sur Portall', 'Si ce texte est à l’envers, touche l’écran.', 'Sinon, ne touche à rien : le test commence.')
    screen.work(.5)                     # what it said on its own
    if screen.awake is False:
        print('Le Guition est en veille : touche son écran pour l’allumer.', flush=True)
        stop = CLOCK() + 60
        while not screen.awake and CLOCK() < stop:
            screen.work(.05)
    # The finger that woke it may still be there.
    stop = CLOCK() + .5
    while CLOCK() < stop or screen.fingers and CLOCK() < stop + 5:
        screen.work(.05)
    print('Regarde le Guition : si le texte est à l’envers, touche son écran.', flush=True)
    ask()
    stop, taps = CLOCK() + 9, screen.taps
    while CLOCK() < stop:
        screen.work(.05)
        if screen.taps != taps:
            taps = screen.taps
            screen.turn = 4 - screen.turn
            ask()
            stop = CLOCK() + 5


# --- the most it takes -----------------------------------------------------------------------------------------------

def link(screen, seconds=6):
    """Bytes the screen throws away: what the Wi-Fi carries when there is nothing to draw. Mbit/s."""
    noise = os.urandom(1 << 19)
    block = HEAD.pack(0, 255, 0, 0, 0, 0, 0, len(noise) << 10) + noise
    begin = CLOCK()
    mark = None
    while CLOCK() < begin + 1 + seconds:
        if len(screen.out) < 2:
            screen.send(block)
        screen.work(.01)
        if mark is None and CLOCK() > begin + 1:
            mark = CLOCK(), screen.got
    rate = (screen.got - mark[1]) * 8 / (CLOCK() - mark[0]) / 1e6
    screen.empty()
    return rate


def rush(screen, seconds=6):
    """Heavy full pictures, each as soon as there is room. A second, Kio each, Mbit/s."""
    # Fine grain over slow hills: as heavy as a game's fullest scenes at the best quality.
    hills = Image.effect_noise((10, 7), 60).resize((HEIGHT, WIDTH), Image.Resampling.BICUBIC)
    grain = Image.effect_noise((HEIGHT, WIDTH), 26)
    light = Image.blend(hills, grain, .5)
    ground = Image.merge('RGB', [light.point(lambda n, k=k: int(n * k)) for k in (.55, .5, .95)])
    film = []
    for n in range(24):
        im = ground.copy()
        d = ImageDraw.Draw(im)
        x = 640 + int(500 * math.sin(n * math.pi / 12))
        d.ellipse((x - 70, 330, x + 70, 470), '#7c5cff', 'white', 6)
        d.rectangle((0, 0, HEIGHT, 90), '#101a2d')
        d.text((HEIGHT // 2, 45), 'Images au maximum', 'white', font(48, True), 'mm')
        film.append(jpeg(im, screen.turn, 78))
    flight, count, size = deque(), 0, 0
    begin = CLOCK()
    mark = None
    while CLOCK() < begin + 1 + seconds:
        while flight and screen.got >= flight[0][0] - TAIL:
            size += flight.popleft()[1]
            count += 1
        if len(flight) < 3:
            data = film[screen.number % len(film)]
            screen.picture(data, WIDTH, HEIGHT)
            flight.append((screen.asked, len(data)))
        screen.work(.002)
        if mark is None and CLOCK() > begin + 1:
            mark = CLOCK()
            count = size = 0
    spent = CLOCK() - mark
    screen.empty()
    return count / spent, size / max(count, 1) / 1024, size * 8 / spent / 1e6


# --- the game --------------------------------------------------------------------------------------------------------

def serve(fd, file, wide):
    """The other process: PortallRetro's server, as in its container, with one game."""
    import app
    import salon
    import shelf
    from covers import Covers
    from dataclasses import replace
    if os.environ.get('PG_ROMS'):
        app.ROMS, app.DATA = Path(os.environ['PG_ROMS']), Path(os.environ['PG_ESSAI_DATA'])
    for folder in ('/tmp/.X11-unix', os.environ['HOME'], os.environ['XDG_RUNTIME_DIR']):
        Path(folder).mkdir(mode=0o700, parents=True, exist_ok=True)
    game = next((g for g in shelf.scan(app.ROMS) if g.path.name == file), None)
    if not game:
        print('ABSENT', flush=True)
        return
    shelf.scan = lambda root: [replace(game, uid='@demo')]
    books = shelf.Shelf(app.DATA / 'none', app.DATA)
    books.cfg.update(small=False, sharp=True, audio=False, wide=wide == '1')
    try:
        salon.serve(socket.socket(fileno=int(fd)), books, Covers(app.DATA))
    except (EOFError, ConnectionError):
        pass


def numbers(line):
    """The figures of a line of the log."""
    def value(pattern):
        m = re.search(pattern + r'([0-9.]+)', line)
        return float(m[1]) if m else None
    return dict(a=value('En jeu • '), q=value('• Q'), k=value(r'• Q\d+ • '), limit=value('plafond '), wifi=value('Wi-Fi '),
                world=value(' jeu='), quiet='son=non' in line)


def moving(row):
    return (row['world'] or row['a']) >= 20


def mean(rows, key):
    found = [r[key] for r in rows if r[key] is not None]
    return statistics.mean(found) if found else None


def play(screen, size, file, wide):
    """A game drawn at this size, in the middle of the panel. The lines of its log where the picture moves."""
    ours, theirs = socket.socketpair()
    child = subprocess.Popen([sys.executable, '-Bu', os.path.abspath(__file__), '--serveur', str(theirs.fileno()), file, wide],
                             pass_fds=[theirs.fileno()], stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    theirs.close()
    os.set_blocking(child.stdout.fileno(), False)
    text, log, rows = b'', [], []
    ours.settimeout(5)
    ours.sendall(struct.pack('<3sHH', b'PG2', *size))
    flight = deque()
    last = begin = CLOCK()
    pad = 0
    started = None
    _, _, *before = screen.tcp()

    def read(n):
        data = bytearray()
        while len(data) < n:
            more = ours.recv(n - len(data))
            if not more:
                raise EOFError
            data += more
        return bytes(data)

    try:
        while len(rows) < GOOD and CLOCK() < begin + 25 + MOST:
            ready = screen.work(.001 if flight else .02, ours, child.stdout)
            now = CLOCK()
            while flight and screen.got >= flight[0][2] - min(TAIL, flight[0][3] // 2):
                ref, timed, _, length, since = flight.popleft()
                tail = min(TAIL, length // 2)
                # From its first byte to its last: they follow those of the picture before, if there is one.
                spent = now - max(since, last) - (screen.tcp()[1] / 1e6 if since >= last else 0)
                last = now
                micros = max(100, int(spent * 1e6 * length / (length - tail)))
                ours.sendall(struct.pack('<cH5I', b'M', ref, micros, 0, 0, 0, 0) if timed else b'R')
            if ours in ready:
                head = read(16)
                _, kind, cmd, _, _, w, h, packed = HEAD.unpack(head)
                data = read(packed >> 10)
                if kind == 255:
                    if head[4:7] == b'PG5':
                        ours.sendall(b'W')
                    elif head[4:7] == b'PG7':
                        ours.sendall(b'O' + bytes([screen.turn]))
                    elif cmd != 0xe4:
                        screen.send(head)
                elif kind == 3 and (w, h) == size[::-1]:
                    screen.picture(data, w, h)
                    flight.append((packed & 1023, cmd == 0xd1, screen.asked, len(data), CLOCK()))
                    started = started or CLOCK()
                elif kind == 3:             # sent before it knew which way the panel stands
                    ours.sendall(b'R')
            if child.stdout in ready:
                more = child.stdout.read()
                if not more:
                    raise EOFError
                text += more
                *lines, text = text.split(b'\n')
                for line in lines:
                    log.append(line.decode(errors='replace'))
                    if log[-1] == 'ABSENT':
                        raise Refused(f'Le jeu « {file} » n’est plus dans le dossier des jeux.')
                    if log[-1].startswith('En jeu • '):
                        row = numbers(log[-1])
                        if moving(row):
                            rows.append(row)
                        print(f"  {row['a']:3.0f} images/s, {row['k']:3.0f} Kio, qualité {row['q']:2.0f}, "
                              f"{row['a'] * row['k'] * .008192:4.1f} Mbit/s" + ('' if moving(row) else '   (image presque fixe, non comptée)'), flush=True)
            if now >= pad:
                pad = now + .05
                mask = 0
                if started and now > started + 1.5 and not any('Démarrage' in x for x in log):
                    mask = int((now - started) % 1 < .3)        # A, on the only game there is
                ours.sendall(b'J' + struct.pack('<I4h2H', mask, *(0,) * 6))
    except (EOFError, ConnectionError, socket.timeout):
        if child.poll() is None and not rows:
            time.sleep(.5)
        if len(rows) < 3:
            raise Refused('Le jeu s’est arrêté :\n  ' + '\n  '.join(log[-12:])) from None
    finally:
        ours.close()
        try:
            child.wait(12)
        except subprocess.TimeoutExpired:
            child.kill()
    screen.empty()
    after = screen.tcp()[2:]
    busy, held, sent, again = (b - a for a, b in zip(before, after))
    said = [x for x in log if x.startswith('En jeu • ')]
    return rows, 100 * held / max(busy, 1), 100 * again / max(sent, 1), said[-1] if said else '\n    '.join(log[-4:])


# --- the table --------------------------------------------------------------------------------------------------------

def sent(rows):
    """Mbit/s"""
    return statistics.mean(r['a'] * r['k'] * .008192 for r in rows) if rows else None


def verdict(size, old, small, same, full, other):
    if not same or not full:
        print('Le jeu n’a presque pas bougé : le test n’a pas assez de mesures. Relance la commande, ou choisis un autre jeu.')
        return
    here, there = mean(same, 'wifi'), mean(old, 'wifi')
    if here and there:
        if here > there * 1.25:
            print(f'Le Guition avec Portall reçoit plus vite : {here:.0f} Mbit/s possibles, contre {there:.0f} avec le launcher.')
        elif here < there * .8:
            print(f'Le launcher reçoit plus vite : {there:.0f} Mbit/s possibles, contre {here:.0f} sur le Guition avec Portall.')
        else:
            print(f'Les deux reçoivent aussi vite : {here:.0f} Mbit/s possibles sur le Guition, {there:.0f} avec le launcher.')
    if old and size == small:
        print(f'Avec la même taille d’image, ce jeu envoie {sent(same):.0f} Mbit/s au Guition et {sent(old):.0f} au launcher.')
        if other:
            print('  Attention, le launcher avait une autre version du serveur : ces deux débits ne se comparent pas encore.')
    if old and not other and same[0]['quiet'] and not all(r['quiet'] for r in old):        # a server that says it
        print('  Attention, ta partie sur le launcher avait le son : en Bluetooth, il prend une bonne partie du Wi-Fi.')
    more = WIDTH * HEIGHT / (small[0] * small[1])
    print(f'En plein écran, le Guition a {more:.1f} fois plus de points à remplir : {sent(full):.0f} Mbit/s.'.replace('.', ',', 1))


def table(columns):
    """columns: (name, size, rows)"""
    def line(label, values, form):
        print(f'{label:<30}' + ''.join(f'{form % v if v is not None else "—":>15}' for v in values))
    print()
    line('', [name for name, _, _ in columns], '%s')
    line('taille de l’image', [size for _, size, _ in columns], '%d × %d')
    groups = [rows for _, _, rows in columns]
    line('images dessinées par le jeu', [mean(r, 'world') for r in groups], '%.1f')
    line('images envoyées par seconde', [mean(r, 'a') for r in groups], '%.1f')
    line('poids d’une image, Kio', [mean(r, 'k') for r in groups], '%.0f')
    line('qualité, sur 78', [mean(r, 'q') for r in groups], '%.0f')
    line('débit envoyé, Mbit/s', [sent(r) for r in groups], '%.1f')
    line('débit possible, Mbit/s', [mean(r, 'wifi') for r in groups], '%.0f')
    line('mesures de 5 secondes', [len(r) for r in groups], '%d')


def main(name, before, other=''):
    lines = Path(before).read_text(errors='replace').splitlines()
    file = next(m[1] for m in (re.match(r"Démarrage \S+ ['\"](.*)['\"] \(", x) for x in lines) if m)
    size = next((tuple(map(int, m.groups())) for m in (re.match(r'Launcher (\d+) × (\d+)', x) for x in lines) if m), (1024, 600))
    wide = '1' if any(x.startswith('Image •') and 'plein écran' in x for x in lines) else '0'
    old = [row for row in (numbers(x) for x in lines if x.startswith('En jeu • ')) if moving(row)]
    address = find(name)
    print(f'Guition • {address}', flush=True)
    screen = Screen(address)
    upright(screen)
    page(screen, 'Mesure du Wi-Fi', 'quelques secondes…')
    print('1 sur 4 • le Wi-Fi seul', flush=True)
    most = link(screen)
    print(f'  {most:.0f} Mbit/s', flush=True)
    print('2 sur 4 • de lourdes images en plein écran, le plus vite possible', flush=True)
    count, weight, rate = rush(screen)
    print(f'  {count:.0f} images/s de {weight:.0f} Kio, {rate:.0f} Mbit/s', flush=True)
    small = size if size[0] <= HEIGHT and size[1] <= WIDTH else (1024, 600)
    found = []
    for step, chosen in ((3, small), (4, (HEIGHT, WIDTH))):
        page(screen, 'Le jeu démarre', '%d × %d' % chosen, 'Il joue tout seul sa démonstration.')
        print(f"{step} sur 4 • {file} en {chosen[0]} × {chosen[1]}" + (', la même image que sur le launcher' if step == 3 else ', plein écran'), flush=True)
        screen.empty()
        time.sleep(1)
        if step == 3:                       # black around the smaller picture
            screen.picture(jpeg(Image.new('RGB', (HEIGHT, WIDTH)), screen.turn, 50), WIDTH, HEIGHT)
        found.append(play(screen, chosen, file, wide))
    page(screen, 'Terminé', 'Merci ! Le tableau est dans le terminal.', 'Tu peux relancer Portall dans Home Assistant.')
    screen.empty()
    (same, held, again, said), (full, held2, again2, said2) = found
    print()
    print(f'Jeu : {file}, sans le son sur le Guition')
    table((('launcher', size, old), ('Guition', small, same), ('Guition', (HEIGHT, WIDTH), full)))
    print()
    verdict(size, old, small, same, full, other)
    print(f'Le Guition au maximum : {most:.0f} Mbit/s sans image, {rate:.0f} Mbit/s avec {count:.0f} images/s de {weight:.0f} Kio.')
    print(f'Détails : retenu par la carte {held:.0f} et {held2:.0f} %, renvoyé {again:.1f} et {again2:.1f} %, aller-retour {screen.tcp()[1] / 1000:.1f} ms')
    print(f'  {said}\n  {said2}')
    print()
    print('C’est fini. Relance Portall dans Home Assistant, et colle tout ce texte dans la conversation.')


if __name__ == '__main__':
    if sys.argv[1] == '--serveur':
        serve(*sys.argv[2:])
    else:
        try:
            main(*sys.argv[1:])
        except Refused as err:
            sys.exit(f'ARRÊT : {err}')
        except (EOFError, ConnectionError):
            sys.exit('ARRÊT : le Guition a coupé la liaison. A-t-il redémarré, ou Portall est-il revenu ? Relance la commande.')
        except KeyboardInterrupt:
            sys.exit('Test interrompu.')
FIN_PYTHON
chmod 644 "$work/guition.py" "$work/avant.txt"

echo "Serveur • $image pour ce test, $used pour ta dernière partie sur le launcher"
docker run --rm --init --name "$test" --network host --shm-size=512m --read-only --pids-limit=192 \
    --cap-drop=ALL --security-opt=no-new-privileges --oom-score-adj=1000 \
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 "${opts[@]}" \
    --mount "type=bind,src=$roms,dst=/roms,readonly" --mount "type=bind,src=$work,dst=/essai,readonly" \
    --entrypoint python3 "$image" -Bu /essai/guition.py "$screen" /essai/avant.txt "${other[@]}"
