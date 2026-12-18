#!/usr/bin/env bash
# PortallGames • mesure facultative sur le réseau local de confiance.
# Une seule session PG2. Aucune écriture dans les jeux, sauvegardes ou images.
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
import math, os, signal, socket, statistics, time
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
    ui.label(d, (w//2,h//16), 'PortallGames   /   Test JPEG', max(12,h//22), ui.CYAN, True,'mm')
    d.rectangle((0,h-h//10,w,h), fill=ui.BG)
    ui.label(d, (w//2,h-h//20), 'Image fixe  •  Mesure en cours', max(10,h//28), ui.INK,False,'mm')
    return base

def confirmed(sock):
    # Les messages tactiles et manette partagent la connexion avec le R.
    deadline = clock() + 4
    while clock() < deadline:
        cmd = app.read(sock,1)
        if cmd == b'R':
            return
        if cmd == b'J':
            app.read(sock,16)
        elif cmd == b'T':
            n = app.read(sock,1)[0]
            if n>5:
                raise ValueError('Trop de contacts')
            app.read(sock,5*n)
        else:
            raise ValueError('Réponse PG2 inconnue')
    raise TimeoutError('Confirmation P4 absente')

def measure(sock, seconds=5):
    size = app.resolution(app.read(sock,7))
    print('Écran du Launcher %d × %d' % size)
    im = sample_image(size)
    results = {q: [] for q in (76,52,35)}
    index = 0
    for stage,q in enumerate((76,52,35,35,52,76),1):
        # Exclure les premières images après chaque changement.
        begin = None
        values = []
        while True:
            start = clock()
            data = app.picture(im,index,q)
            index += 1
            ready = clock()
            sock.sendall(data)
            confirmed(sock)
            end = clock()
            if begin is None:
                if len(values) < 4:
                    values.append(None)
                    continue
                values = []
                begin = start
            values.append(((ready-start)*1000,(end-ready)*1000))
            if end-begin >= seconds:
                break
        results[q].extend(values)
        print('%d/6  Q%d  %.1f Kio  %d images  aller-retour moyen %.2f ms' %
              (stage,q,(len(data)-16)/1024,len(values),mean(t for _,t in values)))
    print('=== PortallGames • bilan sur mire fixe ===')
    print("Délais en ms. Le trajet inclut l’envoi, le traitement P4 et le retour.")
    for q, measurements in results.items():
        jpg, trip = zip(*measurements)
        peak = sorted(trip)[math.ceil(.95*len(trip))-1]
        print('Q%d  %.1f Kio  JPEG %.2f  trajet %.2f  médiane %.2f  P95 %.2f  JPEG+trajet %.2f' %
              (q,(len(app.picture(im,0,q))-16)/1024,mean(jpg),mean(trip),statistics.median(trip),peak,mean(jpg)+mean(trip)))
    print('Hors capture du jeu. Viser JPEG+trajet sous 31,1 ms si la capture prend 2,2 ms.')

def main():
    signal.alarm(75)
    screen = connect.config(os.environ['PG_SCREEN'])
    target = connect.discover(screen)
    with socket.create_connection(target,4) as sock:
        sock.settimeout(4)
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
        measure(sock)

if __name__ == '__main__':
    main()
PYTHON
