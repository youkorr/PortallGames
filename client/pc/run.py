"""The app (client/pc/host.cpp) against the real server code, with a moving picture in place of RetroArch.

python3 -B run.py STAGE HOST WIDTH HEIGHT RESERVED PREFIX
STAGE is written by console/portallretro/package.py --stage. Smooth, back to the waiting screen, Native, HOME."""
import os, sys, time, socket, subprocess, threading, tempfile, io, contextlib
from pathlib import Path
stage, binary, w, h, caps, name = sys.argv[1], sys.argv[2], *map(int, sys.argv[3:6]), sys.argv[6]
sys.path.insert(0, stage)
from PIL import Image, ImageDraw
import app, salon, transport
from covers import Covers
from shelf import Shelf
class Audio:
    n = 0
    lost = 0                    # blocks that waited too long: none here
    def pop(self):
        now = time.monotonic()
        if now < self.n: return None
        self.n = now + .02
        return transport.struct.pack('<HBBHHHHI', 0, 16, 0, 0, 0, 2, 48000, 3840 << 10) + bytes(3840)
class Proc:
    pid = 1
    def poll(self): return None
class Drawn:
    """Says 60 times a second that the game has drawn a picture, as frames.py does."""
    def __init__(self):
        self.count = self.first = self.last = 0; self.ends = socket.socketpair(); self.ends[0].setblocking(False)
        threading.Thread(target=self.draw, daemon=True).start()
    def draw(self):
        at = time.monotonic()
        while True:
            at += 1/60; time.sleep(max(0, at-time.monotonic())); self.ends[1].send(transport.struct.pack('<d', time.monotonic()))
    def fileno(self): return self.ends[0].fileno()
    def update(self, now):
        try: news = self.ends[0].recv(8192)
        except BlockingIOError: return
        for at, in transport.struct.iter_unpack('<d', news): self.count += 1; self.first = self.last = at
drawn = Drawn()
class Fake:
    """A moving picture in place of RetroArch, with sound."""
    frames = drawn
    def __init__(self, data, size): self.size, self.paused, self.audio, self.process, self.k = size, False, Audio(), Proc(), 0; self.sound_enabled = False; self.noise = Image.effect_noise(size, 60).convert('RGB')
    def start(self, game): self.started = time.monotonic()
    def stop(self): pass
    close = stop
    def pause(self, on): self.paused = on
    def keys(self, *a): pass
    def show_filter(self, *a): pass
    def frame(self):
        self.k += 1; im = self.noise.copy(); d = ImageDraw.Draw(im); W, H = self.size
        d.rectangle((0, 0, 40, 40), 'red'); d.rectangle((W-41, H-41, W-1, H-1), 'lime'); d.rectangle((self.k*7 % W, H//2, self.k*7 % W+60, H//2+40), 'yellow'); return im
salon.SoundRetro = Fake
salon.select_core = lambda game, *a: (game, '')
app.Session.launch = lambda self: (self.retro.start(self.pending), setattr(self, 'game', self.pending), setattr(self, 'pending', None), setattr(self, 'shortcuts', time.monotonic()+4), setattr(self, 'tracked', True), setattr(self, 'show_pad', False))
proc = subprocess.Popen([binary, str(w), str(h), str(caps), name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
def ask(c): proc.stdin.write(c+'\n'); proc.stdin.flush(); return proc.stdout.readline().strip()
problems, fps, gaps, out = [], [], [], io.StringIO()
loss = int(os.getenv('PG_LOSS') or 0)
def expect(ok, what):
    if not ok: problems.append(what)
time.sleep(1.2); ask('waiting'); port = int(ask('port'))
tmp = tempfile.TemporaryDirectory(); data = Path(tmp.name); app.DATA = data
def session(small, last):
    books = Shelf(data/'empty', data); books.cfg.update(small=small, audio=True)
    sock = socket.create_connection(('127.0.0.1', port), 3); end = []
    def run():
        try: salon.serve(sock, books, Covers(data))
        except Exception as e: end.append(repr(e))
    t = threading.Thread(target=run, daemon=True)
    with contextlib.redirect_stdout(out):
        t.start(); time.sleep(1.5); tag = 'smooth' if small else 'native'
        ask('menu-'+tag); ask('a'); time.sleep(2.5); ask('gap'); a = ask('count').split(); t0 = time.monotonic(); time.sleep(5 if loss else 3); b = ask('count').split(); gaps.append(int(ask('gap')))
        fps.append((int(b[0])-int(a[0]))/(time.monotonic()-t0)); ask('game-'+tag)
        im = Image.open(f'{name}game-{tag}.ppm').convert('RGB'); red, lime = im.getpixel((9, 9)), im.getpixel((im.width-10, im.height-10))
        expect(red[0] > 180 > red[1]+90 and lime[1] > 180 > lime[0]+90, f'{tag} the wrong way round: {red} {lime}')
        want = transport.render_size((w, h), small)
        expect(b[2] == '%dx%d' % want, f'size {b[2]} instead of {want}'); expect(not end, end); expect(fps[-1] > 15, f'{fps[-1]:.0f} pictures/s')
        if caps and last: expect(int(b[3]) == caps & 255, f'turn {b[3]}')
        if loss and not os.getenv('PG_NO_UDP'):
            expect(gaps[-1] < loss+150, f'{loss} ms without answers stopped the picture for {gaps[-1]} ms')
        if last: got = ask('home'); expect(got.startswith('home') and int(got.split()[1]) < 1500, got)
        else: sock.shutdown(2)
        t.join(8); expect(not t.is_alive(), 'server stuck')
        sock.close()
    if not last: time.sleep(1); ask('back')
session(True, False); session(False, True)
proc.stdin.close(); proc.wait(15); expect(proc.returncode == 0, f'code {proc.returncode}')
direct = 'images directes' in out.getvalue()
if caps: expect(direct, 'panel pictures not taken')
if not caps: expect(not direct, 'panel pictures on a stock launcher')
if os.getenv('PG_SAY'): print(out.getvalue(), file=sys.stderr)
udp = 'par UDP' in out.getvalue()
expect(udp != bool(os.getenv('PG_NO_UDP') or os.getenv('PORTALL_UDP') == '0'), 'answers by UDP: %s' % udp)
if udp: expect('garde le rythme' in out.getvalue(), 'pictures without the rhythm')
print(('FAIL ' if problems else 'OK   ')+f'{w}x{h} {"panel" if caps else "stock"} smooth {fps[0]:.0f}/s native {fps[1]:.0f}/s, longest wait {max(gaps)} ms', *problems, flush=True)
sys.exit(bool(problems))
