#!/usr/bin/env bash
# PortallGames • mesure facultative sur le réseau local de confiance.
# Essai PG2 avec une ou deux images en vol. Aucune écriture dans les jeux, sauvegardes ou images.
set -euo pipefail
export LC_ALL=C
die() { printf '%s\n' "$*" >&2; exit 1; }
one=portall-games-one
gpu=portall-games-gpu
probe="pg-mesure-$$-$RANDOM"
meta() { docker container inspect -f "$2" "$1"; }
[[ $(meta "$one" '{{index .Config.Labels "org.portall.owner"}}') == one-preview1 ]] || die 'Preview 1 attendue.'
[[ $(meta "$gpu" '{{index .Config.Labels "org.portall.owner"}}') == one-preview2 ]] || die 'Preview 2 attendue.'
[[ $(meta "$one" '{{.State.Status}}') == running && $(meta "$gpu" '{{.State.Status}}') == exited ]] ||
    die 'Prévu pour la Preview 1 en marche et la Preview 2 arrêtée. Aucune modification.'
panel=$(meta "$one" '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^PG_SCREEN=//p')
[[ $panel =~ ^[0-9A-F]{8}$ && $panel != 00000000 ]] || die 'ID écran incorrect.'
image=$(meta "$gpu" '{{.Image}}')
[[ $image =~ ^sha256:[a-f0-9]{64}$ ]] || die 'Image locale inconnue.'
docker image inspect "$image" >/dev/null
# Éviter la coupure d'une partie, même en pause.
docker exec "$one" python3 -BS -c '
from pathlib import Path
for p in Path("/proc").glob("[0-9]*/comm"):
    try:
        if p.read_bytes().strip() == b"retroarch": raise SystemExit(1)
    except FileNotFoundError:
        pass
' || die 'Quitte le jeu et reviens à la bibliothèque avant la mesure. Aucun arrêt effectué.'
echo "Écran $panel • laisse la PAPP ouverte. Retour automatique à la Preview 1 après le test."
restore(){
    local code=$?
    trap - EXIT INT TERM HUP
    if docker container inspect "$probe" >/dev/null 2>&1; then
        docker stop -t 3 "$probe" >/dev/null 2>&1 || true
    fi
    if ! docker start "$one" >/dev/null; then
        echo 'Relance manuellement avec docker start portall-games-one' >&2
        exit 1
    fi
    echo 'Redémarrage demandé pour portall-games-one.'
    exit "$code"
}
trap restore EXIT
trap 'exit 130' INT
trap 'exit 143' TERM HUP
docker stop -t 15 "$one" >/dev/null
docker run --rm --pull=never -i --name "$probe" --init --network host \
    --user 99:100 --read-only --memory=256m --cpus=1 --pids-limit=40 \
    --cap-drop=ALL --security-opt=no-new-privileges -e "PG_SCREEN=$panel" \
    --entrypoint python3 "$image" -Bu - <<'PYTHON'
import math, os, queue, signal, socket, statistics, threading, time
from PIL import Image, ImageChops, ImageDraw
import app, connect, ui
clock = time.monotonic
mean = statistics.mean

def sample_image(size):
    # La même mire est reprise à chaque qualité. La texture élargit la plage de poids.
    base = ui.landscape(False).resize(size, Image.Resampling.BICUBIC)
    texture = Image.effect_noise(size, 10)
    base = ImageChops.add(base, Image.merge('RGB', (texture,)*3), offset=-128)
    w, h = size
    d = ImageDraw.Draw(base)
    d.rectangle((0,0,w,h//8), fill=ui.BG)
    ui.label(d, (w//2,h//16), 'PortallGames   /   Test de débit', max(12,h//22), ui.CYAN, True,'mm')
    d.rectangle((0,h-h//10,w,h), fill=ui.BG)
    ui.label(d, (w//2,h-h//20), 'Mesure en cours  •  Laisse la PAPP ouverte', max(10,h//28), ui.INK,False,'mm')
    return base

# Même image de fond, même cadence maximale dans les deux modes.
ORDER = ((76,1), (76,2), (52,1), (52,2))
LIMIT = 32
CAPTURE = .0022
WARM = 4

def receive(sock, events):
    # Horodater à la lecture sur un fil distinct, y compris pendant l'encodage.
    try:
        while True:
            key = app.read(sock,1)
            if key == b'R':
                events.put_nowait(clock())
            elif key == b'J':
                app.read(sock,16)
            elif key == b'T':
                n = app.read(sock,1)[0]
                if n>5:
                    raise ValueError('Trop de contacts')
                app.read(sock,n*5)
            else:
                raise ValueError('Réponse PG2 inconnue')
    except (OSError, EOFError, ValueError, queue.Full) as err:
        try:
            events.put_nowait(err)
        except queue.Full:
            pass

class Link:
    def __init__(self, sock):
        self.sock = sock
        self.sock.settimeout(4)
        if sock.family == socket.AF_INET:
            sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        self.size = app.resolution(app.read(sock,7))
        self.events = queue.Queue(maxsize=8)
        self.serial = 0
        self.worker = threading.Thread(target=receive, args=(sock,self.events), daemon=True)
        self.worker.start()

    def close(self):
        try:
            self.sock.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.sock.close()
        self.worker.join(timeout=1)

    def ack(self,timeout):
        stamp = self.events.get(timeout=timeout)
        if isinstance(stamp,Exception):
            raise stamp
        return stamp

def series(link, im, quality, window, frames=112):
    if window not in (1,2) or frames <= WARM+2:
        raise ValueError('Paramètres de série invalides')
    sent, done, sizes = [], [], []
    due = 0
    d = ImageDraw.Draw(im)
    w,h = im.size
    for i in range(frames):
        # Aucun crédit supplémentaire sur le retour tactile ou manette.
        while len(sent)-len(done) >= window:
            try:
                done.append(link.ack(3))
            except queue.Empty:
                raise TimeoutError('P4 sans confirmation depuis 3 s') from None
        delay = due-clock()
        if delay>0:
            time.sleep(delay)
        start = clock()
        due = start + 1/LIMIT
        # Simuler le coût de capture observé. La mire est réencodée à chaque tour.
        time.sleep(CAPTURE)
        y = h-6
        d.rectangle((0,y,w,h),fill=ui.BG)
        d.rectangle((0,y,(i+1)*w//frames,h),fill=ui.CYAN)
        packet = app.picture(im,link.serial,quality)
        link.serial += 1
        sizes.append(len(packet)-16)
        sent.append(start)
        link.sock.sendall(packet)

    # La PAPP peut regrouper deux images. Ne jamais fabriquer de confirmation.
    while len(done)<len(sent):
        try:
            done.append(link.ack(1.0))
        except queue.Empty:
            break
    if len(done)<=WARM or any(t<s for s,t in zip(sent,done)):
        raise ValueError('Confirmations insuffisantes ou incohérentes')
    lost = len(sent)-len(done)
    gaps = [(b-a)*1000 for a,b in zip(done[WARM-1:],done[WARM:])]
    # Les R ne portent pas de numéro. Après un regroupement, l'appariement est inconnu.
    lag = [] if lost else [(a-s)*1000 for s,a in zip(sent[WARM:],done[WARM:])]
    return dict(gaps=gaps,lag=lag,miss=lost,kib=mean(sizes)/1024,
                count=len(done),sent=len(sent))

def p95(items):
    return sorted(items)[math.ceil(len(items)*.95)-1]

def report(q,window,rows):
    gaps = [v for row in rows for v in row['gaps']]
    lat = [v for row in rows for v in row['lag']]
    received = sum(row['count'] for row in rows)
    sent = sum(row['sent'] for row in rows)
    lag = ('%.1f/%.1f ms' % (statistics.median(lat),p95(lat))
           if received==sent else 'non mesurable')
    return ('%s Q%d  %.1f Kio  %.2f ACK/s  %d/%d  intervalle P95 %.1f ms  délai médian/P95 %s'
            % ('AB'[window-1],q,mean(r['kib'] for r in rows),1000/mean(gaps),
               received,sent,p95(gaps),lag))

def open_panel(panel):
    endpoint = connect.discover(panel)
    sock = socket.create_connection(endpoint,4)
    try:
        return Link(sock)
    except Exception:
        sock.close()
        raise

def run(panel,frames=112):
    results = {pair:[] for pair in ORDER}
    link = None
    im = None
    print('A = une image en vol. B = deux au maximum. Plafond commun de 32 images/s.')
    print('Mire avec capture simulée de 2,2 ms. Délai mesuré du début de préparation au retour R.')
    try:
        for i,(q,window) in enumerate(ORDER+ORDER[::-1],1):
            if link is None:
                link = open_panel(panel)
                if im is None:
                    print('Launcher %d × %d' % link.size)
                    im = sample_image(link.size)
                if im.size != link.size:
                    raise ValueError('Résolution modifiée pendant le test')
            row = series(link,im,q,window,frames)
            results[q,window].append(row)
            print('%d/8' % i,report(q,window,[row]))
            if row['miss']:
                print('Confirmation manquante. Nouvelle connexion avant la prochaine série.')
                link.close()
                link = None
    finally:
        if link is not None:
            link.close()
    print('=== PortallGames • bilan du flux ===')
    for (q,window),rows in results.items():
        print(report(q,window,rows))
    print("Intervalle = temps entre deux confirmations. Le délai ne mesure pas la latence de la manette.")
    return results

if __name__ == '__main__':
    signal.alarm(120)
    run(connect.config(os.environ['PG_SCREEN']))
PYTHON
