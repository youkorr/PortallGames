#!/usr/bin/env bash
# PortallGames • une partie avec la Preview 2 Intel sur un réseau de confiance.
# Réutilise les sauvegardes de la Preview 1. Les ROMs sont en lecture seule.
set -euo pipefail
export LC_ALL=C
die() { printf '%s\n' "$*" >&2; exit 1; }
one=portall-games-one
gpu=portall-games-gpu
probe="pg-jeu-$$-$RANDOM"
profile=${1:-fluide}
case "$profile" in natif|fluide) ;; *) die "Utilisation : bash Portall-Jeu-P4.sh [fluide|natif]" ;; esac
node=/dev/dri/renderD128
roms=/mnt/user/PortallGames/roms
data=/mnt/user/appdata/portall-games/one-data
[[ -d $roms && -d $data && ! -L $roms && ! -L $data ]] || die 'Dossiers de la Preview 1 absents.'
[[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] || die 'Périphérique Intel absent.'
[[ $(awk '/MemAvailable:/{print $2}' /proc/meminfo) -ge 1572864 ]] || die 'Moins de 1,5 Gio disponibles.'
meta() { docker container inspect -f "$2" "$1"; }
[[ $(meta "$one" '{{index .Config.Labels "org.portall.owner"}}') == one-preview1 ]] || die 'Preview 1 attendue.'
[[ $(meta "$gpu" '{{index .Config.Labels "org.portall.owner"}}') == one-preview2 ]] || die 'Preview 2 attendue.'
[[ $(meta "$one" '{{.State.Status}}') == running && $(meta "$gpu" '{{.State.Status}}') == exited ]] ||
    die 'Prévu pour la Preview 1 en marche et la Preview 2 arrêtée. Aucune modification.'
panel=$(meta "$one" '{{range .Config.Env}}{{println .}}{{end}}' | sed -n 's/^PG_SCREEN=//p')
[[ $panel =~ ^[0-9A-F]{8}$ && $panel != 00000000 ]] || die 'ID écran incorrect.'
image=$(meta "$gpu" '{{.Image}}')
[[ $image =~ ^sha256:[a-f0-9]{64}$ ]] || die 'Image locale inconnue.'
[[ $(meta "$gpu" '{{.Config.Image}}') == portall-games:1.0-preview2 ]] || die 'Image Preview 2 requise.'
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
echo "Écran $panel • profil $profile • laisse la PAPP ouverte. Retour à la Preview 1 en quittant le jeu."
echo "Lance un jeu, puis utilise Pause et Quitter le jeu après avoir sauvegardé."
restore(){
    local code=$?
    trap - EXIT INT TERM HUP
    if docker container inspect "$probe" >/dev/null 2>&1; then
        docker stop -t 15 "$probe" >/dev/null 2>&1 || true
        if [[ $(meta "$probe" '{{.State.Running}}' 2>/dev/null) == true ]]; then
            echo "Vérifie l'arrêt de $probe avant de relancer portall-games-one." >&2
            exit 1
        fi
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
    --user 99:100 --read-only --memory=2g --cpus=2 --pids-limit=192 \
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 \
    --device "$node:$node:rw" --group-add "$(stat -c '%g' "$node")" \
    --mount "type=bind,src=$roms,dst=/roms,readonly" \
    --mount "type=bind,src=$data,dst=/data" \
    --cap-drop=ALL --security-opt=no-new-privileges -e "PG_SCREEN=$panel" \
    -e PG_RENDER=intel -e "PG_PROFILE=$profile" --log-opt max-size=5m --log-opt max-file=2 \
    --entrypoint python3 "$image" -Bu - 2>&1 <<'PYTHON' | sed -u '/^\[INFO\]/ { /Renderer:/!d; } ; /^\[libretro INFO\]/d'
import math, os, select, signal, socket, statistics, struct, sys, time
from pathlib import Path
import app, connect

clock = time.monotonic
mean = statistics.mean
DETAIL = struct.Struct('<H5I')
# Dimensions multiples de 16. Le PPA du Launcher ajuste les deux axes par pas de 1/16.
SIZES = {(1024,600):(816,480), (1280,720):(1024,576), (800,480):(640,384)}

def render_size(panel,profile):
    return SIZES.get(panel,panel) if profile=='fluide' else panel

def detail(payload,serial):
    number,*times = DETAIL.unpack(payload)
    if number != serial%1024:
        raise ValueError('Confirmation P4 décalée')
    return [v/1000 for v in times]

def stats(rows):
    if not rows:
        return
    gaps,delays,captures,encodings,weights,trips,extra=zip(*rows)
    def p95(values):
        return sorted(values)[math.ceil(.95*len(values))-1]
    print('JEU  %.2f ACK/s  %.1f Kio  capture %.2f  JPEG %.2f  trajet %.2f  délai médian/P95 %.1f/%.1f ms  n=%d'
          % (1000/mean(gaps),mean(weights),mean(captures),mean(encodings),
             mean(trips),statistics.median(delays),p95(delays),len(rows)))
    if all(extra):
        values=[mean(col) for col in zip(*extra)]
        print('P4   réception %.2f  file %.2f  décodage %.2f  attente %.2f  présentation %.2f  reste %.2f ms'
              % (*values,mean(trips)-sum(values)))

def pump(sock,session):
    number=0
    next_at=last=0
    last_pad=clock()
    pending=previous=None
    was_playing=False
    rows=[]
    while True:
        session.tick()
        now=clock()
        if now-last_pad>10 or (pending and now-pending[3]>6):
            raise TimeoutError('P4 sans réponse')
        live=bool(session.game and not session.retro.paused)
        if not live and previous is not None:
            stats(rows)
            rows.clear()
            previous=None
        if not pending and (session.dirty or (live and now>=next_at)):
            frame=session.render()
            rendered=clock()
            packet=app.picture(frame,number,52 if live else 91)
            if live:
                # Cmd 0xd1 requests a timed reply. Original PG2 clients ignore it.
                packet=packet[:3]+b'\xd1'+packet[4:]
            encoded=clock()
            sock.sendall(packet)
            pending=(number,now,rendered,encoded,len(packet)-16,live,
                     session.pending is not None,was_playing and not session.game)
            next_at=now+1/60
            last=clock()
            number+=1
        elif not pending and not live and now-last>=3:
            sock.sendall(struct.pack('<HBBHHHHI',0,255,0,0,0,0,0,0))
            last=now
        delay=max(0,next_at-clock()) if live and not pending else .1
        if not select.select([sock],[],[],delay)[0]:
            continue
        key=app.read(sock,1)
        if key==b'J':
            session.pad(app.read(sock,16))
            last_pad=clock()
        elif key==b'T':
            n=app.read(sock,1)[0]
            if n>5:
                raise ValueError('Trop de contacts')
            session.fingers(app.read(sock,n*5))
        elif key in (b'R',b'M') and pending:
            serial,start,rendered,encoded,size,measure,launch,finished=pending
            pending=None
            values=detail(app.read(sock,DETAIL.size),serial) if key==b'M' else None
            stamp=clock()
            if finished:
                return
            if launch:
                session.launch()
                was_playing=bool(session.game)
            if measure and session.game and session.tracked and not session.retro.paused:
                if previous is not None:
                    rows.append(((stamp-previous)*1000,(stamp-start)*1000,
                                 (rendered-start)*1000,(encoded-rendered)*1000,
                                 size/1024,(stamp-encoded)*1000,values))
                    if sum(r[0] for r in rows)>=5000:
                        stats(rows)
                        rows.clear()
                previous=stamp
        else:
            raise ValueError('Réponse PG2 inattendue')

def serve(sock,lib):
    sock.settimeout(4)
    if sock.family==socket.AF_INET:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    panel=app.resolution(app.read(sock,7))
    size=render_size(panel,os.getenv('PG_PROFILE','fluide'))
    print('Launcher %d × %d  •  flux %d × %d  •  Q52 en jeu  •  une image en vol' % (*panel,*size))
    retro=app.Retro(app.DATA,size)
    try:
        pump(sock,app.Session(size,lib,retro))
    finally:
        retro.close()

def main():
    os.umask(0o077)
    Path('/tmp/.X11-unix').mkdir(exist_ok=True)
    Path(os.environ['HOME']).mkdir(exist_ok=True)
    Path(os.environ['XDG_RUNTIME_DIR']).mkdir(mode=0o700,exist_ok=True)
    games=app.Library(app.ROMS,app.DATA)
    panel=connect.config(os.environ['PG_SCREEN'])
    target=connect.discover(panel)
    with socket.create_connection(target,4) as sock:
        try:
            serve(sock,games)
        except EOFError:
            print('PAPP déconnectée. Fin de la session.')

if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    main()
PYTHON
