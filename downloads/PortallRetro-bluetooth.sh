#!/bin/bash
# PortallRetro • Bluetooth du P4 avec l'Atom Lite : met le launcher à jour par le réseau, puis surveille le son et la manette.
# bash PortallRetro-bluetooth.sh ADRESSE_IP_DU_P4 maj     envoie le launcher bt6 sur la carte SD du P4 (réglages et Wi-Fi gardés)
# bash PortallRetro-bluetooth.sh ADRESSE_IP_DU_P4         1 minute : ce qui se connecte, ce qui décroche, et pourquoi
ip=${1:-} mode=${2:-suivi}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] && [[ $mode =~ ^(maj|suivi)$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [maj]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-bluetooth.XXXXXX) || exit 1
depot=https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher
prendre() {     # fichier, adresse, empreinte
  curl -fsSL -o "$W/$1" "$2" && echo "$3  $W/$1" | sha256sum -c --status || { echo "$1 : introuvable ou différent, rien n'est lancé."; exit 1; }
}
prendre papp_dev.py "$depot/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py" ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb
[[ $mode == maj ]] && prendre launcher.bin "$depot/e71d34a42d7f2df3181c57ae3ab157d9772e519a/USB28/launcher_waveshare_p4_7b_052_rx6_yuv5_bt6_sd.bin" 35579ce4a121af512f8ab94f83b1d99b76505c67be6aa51f2e0b16047e9a1423
cat > "$W/bluetooth.py" <<'PY'
# Lancé par PortallRetro-bluetooth.sh dans l'image de PortallRetro. Entrée : le journal de PortallRetro.
import collections, json, os, re, sys, threading, time
from papp_dev import DevLink, DevLinkError, BT, INFO, REBOOT

ip, mode = sys.argv[1:3]
DUREE = float(os.getenv('PG_DUREE', '60'))
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

journal, raisons = collections.deque(maxlen=40), []
def sur_log(app, texte):
    for l in re.sub(r'\x1b\[[0-9;]*m', '', texte).splitlines():
        l = re.sub(r'(?:[0-9A-Fa-f]{2}[:-]?){5}[0-9A-Fa-f]{2}\b', '**', l.strip())
        if re.match(r'[WE] \(|I \(\d+\) lx_bt', l) and 'no matching command' not in l:
            journal.append(time.strftime('%H:%M:%S  ') + re.sub(r'^([IWE]) \(\d+\) ', r'\1 ', l)[:150])
            m = re.search(r'disc complete: hdl \S+ rsn 0x([0-9a-f]+)', l)
            if m: raisons.append(int(m[1], 16))
def lier(): return DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
try: dl = lier(); info = dl.json(INFO)
except (DevLinkError, OSError, ValueError) as e:
    sys.exit(f"Le P4 ne répond pas à DevLink : {e}\nSi l'écran est allumé et DevLink activé, débranche son alimentation 10 secondes, puis recommence.")
dire(f"{info.get('board_name', '?')} • launcher {info.get('launcher', '?')}")

def maj():
    donnees = open('/w/launcher.bin', 'rb').read() if os.path.exists('/w/launcher.bin') else open('launcher.bin', 'rb').read()
    version, projet = (donnees[a:a + 32].split(b'\0')[0].decode() for a in (48, 80))
    if projet != 'launcher_' + info.get('board', '?'): sys.exit(f"Ce launcher est fait pour un autre écran ({projet}) : rien n'est envoyé.")
    if info.get('launcher') == version: sys.exit(f'Le launcher {version} est déjà installé.')
    if info.get('app_state') != 'idle': sys.exit("Une application est ouverte sur le P4 : reviens à l'accueil du launcher, puis recommence.")
    if not info.get('sd'): sys.exit("Le launcher ne voit pas de carte SD : la mise à jour passe par elle. Rien n'est envoyé.")
    dire(f'Envoi du launcher {version} ({len(donnees) / 1e6:.1f} Mo) sur la carte SD…')
    with open('/tmp/launcher.bin', 'wb') as f: f.write(donnees)
    try: dl.put('/tmp/launcher.bin', '/sd/update/launcher.bin')
    except (DevLinkError, OSError) as e: sys.exit(f"\nEnvoi arrêté : {e}\nLe launcher actuel n'a pas changé. Recommence la commande.")
    try: dl.request(REBOOT)
    except (DevLinkError, OSError): pass
    dl.close()
    print(f"\n>>> Le P4 redémarre. SUR L'ÉCRAN, à la question « Install launcher {version} from the SD card? », touche « Install ».\n"
          ">>> N'éteins rien pendant l'installation. J'attends, 5 minutes au plus.", flush=True)
    fin, vu = time.time() + float(os.getenv('PG_ATTENTE', '300')), ''
    time.sleep(float(os.getenv('PG_PAUSE', '10')))
    while time.time() < fin:
        try: d = lier(); vu = d.json(INFO).get('launcher', ''); d.close()
        except (DevLinkError, OSError, ValueError): pass
        if vu == version: dire(f'✔ Launcher {version} installé, réglages gardés.'); return 0
        time.sleep(5)
    print(f"Pas encore installé (vu : {vu or 'aucune réponse'}). Le fichier attend sur la carte SD : la question revient à chaque démarrage du P4.")
    return 1

releves, partie = [], [None]
def lire():
    for ligne in sys.stdin:
        m = re.match(r'En jeu • ([\d.]+) ACK/s • Q\d+ • ([\d.]+) Kio', ligne)
        if m: partie[0] = float(m[1]), float(m[2]); continue
        m = re.match(r'P4 • réception ([\d.]+)', ligne)
        if m and partie[0]: releves.append((*partie[0], float(m[1]))); partie[0] = None

ENCEINTE = {'off': 'éteinte dans le launcher', 'no dongle': 'attend la clé', 'connecting': 'connexion…', 'connected': 'connectée, sans son',
            'playing': 'connectée, le son passe', 'retry': 'pas connectée, nouvel essai bientôt'}
def manettes(e):
    l = [f"{p['name'] or 'manette'} {'connectée' if p['connected'] else 'pas connectée'}" for p in e['pads']]
    if e['pairing']: l.append('appairage en cours…')
    return ', '.join(l) or 'aucune'
def suivi():
    threading.Thread(target=lire, daemon=True).start()
    vu, premier, dernier, temps, coupures, essais, erreurs, arret = {}, None, None, collections.Counter(), [], 0, [], ''
    dire(f'Je surveille pendant {DUREE:.0f} secondes : allume l’enceinte, lance un jeu et joue. Ctrl+C pour finir avant.')
    debut = avant = time.time(); fin = debut + DUREE
    try:
        while time.time() < fin:
            e = json.loads(dl.request(BT, b'status', timeout=15).decode('utf-8', 'replace'), strict=False)
            premier, dernier, maintenant = premier or e, e, time.time()
            if e['pairing'] or e.get('scanning'): fin = min(max(fin, maintenant + 20), debut + 3 * DUREE)    # pas au milieu d'un appairage
            s = e['speaker']
            temps[s['state']] += maintenant - avant; avant = maintenant
            ici = {'clé': e['dongle'] or 'aucune', 'enceinte': f"{s['name'] or 'aucune'}, {ENCEINTE.get(s['state'], s['state'])}" + (f" ({s['error']})" if s['error'] else ''),
                   'manettes': manettes(e) + (f" ({e['pads_error']})" if e['pads_error'] else '')}
            if vu and e.get('losses', 0) > vu['pertes']: dire(f"✘ LA CLÉ A DÉCROCHÉ : {e['last_loss']}")
            if vu and vu['état'] in ('connected', 'playing') and s['state'] not in ('connected', 'playing'): coupures.append(e.get('losses', 0) > vu['pertes'])
            if e['pairing'] and not vu.get('appairage'): essais += 1
            if e['pads_error'] and e['pads_error'] not in erreurs: erreurs.append(e['pads_error'])
            for k, v in ici.items():
                if vu.get(k) != v: dire(f'{k} : {v}')
            vu = dict(ici, pertes=e.get('losses', 0), état=s['state'], appairage=e['pairing'])
            time.sleep(.5)
    except KeyboardInterrupt: print('Arrêt demandé')
    except (DevLinkError, OSError, ValueError, KeyError) as x: arret = f"le P4 a cessé de répondre après {time.time() - debut:.0f} secondes ({x})"
    if not premier: print('CONCLUSION :', arret or 'rien mesuré'); return 1
    n = dernier.get('losses', 0) - premier.get('losses', 0)
    trous = dernier.get('serial_gaps', 0) - (premier.get('serial_gaps', 0) if not n else 0)
    s = dernier['speaker']; bon = temps['playing'] + temps['connected']; radio = coupures.count(False)
    print('--- Résultat (à copier en entier)')
    print(f"{info.get('launcher', '?')} • clé {dernier['dongle'] or 'aucune'} • ligne numérotée {'oui' if dernier.get('serial_numbered') else 'non'} • octets reçus {dernier.get('serial_rx', '?')}"
          f" • pertes rattrapées {trous}, trames abîmées {dernier.get('serial_damaged', '?')} • décrochages {n}, {dernier.get('losses', 0)} depuis l'allumage ({dernier.get('last_loss') or 'aucun'})")
    print(f"enceinte {s['name'] or 'aucune'} : {temps['playing']:.0f} s avec le son, {temps['connected']:.0f} s sans, sur {time.time() - debut:.0f} • coupures {len(coupures)}, dont {radio} sans que la clé décroche"
          f" • raisons radio {' '.join(f'{r:#04x}' for r in raisons) or 'aucune'} • {s['error'] or 'pas d’erreur'}")
    print(f"manettes : {manettes(dernier)} • appairages {essais} • {'; '.join(erreurs) or 'pas d’erreur'}")
    try:
        r = json.loads(dl.request(BT, b'radio', timeout=15).decode('utf-8', 'replace'))
        print(f"radio : puissance {r.get('tx_dbm', '?')} dBm • signal {r.get('rssi', '?')} • {r.get('channels', '?')} canaux • Wi-Fi canal {r.get('wifi_channel', '?')}")
    except (DevLinkError, OSError, ValueError): pass
    if len(releves) > 2:
        i, k, m = (sum(x) / len(releves[1:]) for x in zip(*releves[1:]))
        print(f'jeu : {i:.1f} images/s • {k:.0f} Kio par image • réception {m:.1f} ms • {k * 8.192 / max(m, .1):.1f} Mbit/s ({len(releves) - 1} relevés)')
    else: print('jeu : aucune image mesurée')
    if n or coupures or erreurs or arret or not bon: print('Journal :', *(journal or ['vide']), sep='\n  ')
    cause = dernier.get('last_loss', '')
    if arret: c = arret + '.'
    elif 'serial_numbered' not in dernier and 'ESP32' in dernier['dongle']: c = "ce launcher n'est pas le bt6 : lance d'abord la même commande avec « maj » à la fin."
    elif not dernier['dongle'] and not n: c = "aucune clé Bluetooth reconnue. Débranche l'Atom, rebranche-le, puis recommence."
    elif 'ESP32' in dernier['dongle'] and not dernier.get('serial_numbered') and dernier['running']: c = "l'Atom n'a pas encore le programme 1.1.0 : flashe-le, puis recommence."
    elif n: c = f"la clé a décroché {n} fois. " + ("Son alimentation est trop faible." if 'supply' in cause else "Son alimentation a été coupée un instant." if 'power was cut' in cause else
              "Elle s'est débranchée, ou l'USB l'a coupée." if cause == 'unplugged' else "Son programme a planté." if 'crashed' in cause else "Sa liaison ne donnait plus rien.")
    else:
        c = f"la clé tient ({trous} perte{'s' * (trous > 1)} sur sa ligne, rattrapée{'s' * (trous > 1)})."
        if radio: c += f" L'enceinte s'est coupée {radio} fois quand même : " + ("signal radio trop faible, appuie une fois sur le bouton de l'Atom." if 8 in raisons else "la coupure est entre l'enceinte et la clé.")
        elif bon: c += f" Le son tient : {bon:.0f} secondes, aucune coupure."
        elif s['name'] and s['on']: c += f" L'enceinte ne s'est pas connectée ({s['error'] or ENCEINTE.get(s['state'], s['state'])})."
        if any(p['connected'] for p in dernier['pads']): c += ' La manette est connectée.'
        elif essais: c += f" La manette ne s'est pas connectée ({erreurs[-1] if erreurs else 'pas de message'})."
    print('CONCLUSION :', c)
    return 0
code = maj() if mode == 'maj' else suivi()
dl.close()
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
# Ctrl+C : la surveillance s'arrête et donne son résultat, ce script l'attend
trap : INT
exec 3< <(exec docker logs -f --since 1s PortallRetro 2>&1); suivi=$!
docker run --rm -i --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/bluetooth.py "$ip" "$mode" <&3 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
kill "$suivi" 2>/dev/null
rm -f "$W/papp_dev.py" "$W/bluetooth.py" "$W/launcher.bin"; rmdir "$W"
exit $code
