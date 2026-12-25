#!/bin/bash
# PortallRetro • test radio : quel réglage Bluetooth rend le débit Wi-Fi à un P4 (launcher bt1 à bt3), pendant une partie avec
# le son sur l'enceinte Bluetooth. Chaque réglage est essayé puis remis comme avant ; rien n'est enregistré dans le P4.
# bash PortallRetro-test-radio.sh ADRESSE_IP_DU_P4 [court]      court : seulement avec et sans le son, 2 minutes
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] && [[ ${2:-} =~ ^(court)?$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [court]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-radio.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-radio.sh dans le conteneur, pendant une partie. Entrée : le journal de PortallRetro.
# Change un réglage Bluetooth du P4 à la fois, mesure, puis remet tout comme avant. Rien n'est enregistré.
import collections, json, os, re, sys, threading, time
from papp_dev import DevLink, DevLinkError, BT, CRASH, INFO, PING

ip = sys.argv[1]
MESURES = 3                     # relevés de 5 secondes gardés à chaque passage, après un relevé jeté
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

releves, verrou, suite = [], threading.Lock(), [None]
def lire():
    for ligne in sys.stdin:
        m = re.match(r'En jeu • ([\d.]+) ACK/s • Q\d+ • ([\d.]+) Kio', ligne)
        if m: suite[0] = float(m[1]), float(m[2]); continue
        m = re.match(r'P4 • réception ([\d.]+)', ligne)
        if m and suite[0]:
            with verrou: releves.append((*suite[0], float(m[1])))
            suite[0] = None
threading.Thread(target=lire, daemon=True).start()

journal = collections.deque(maxlen=30)
def sur_log(app, texte):
    for l in re.sub(r'\x1b\[[0-9;]*m', '', texte).splitlines():
        l = re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', '**', l.strip())
        if re.match(r'[WE] \(|I \(\d+\) lx_bt', l) and 'no matching command' not in l:
            journal.append(time.strftime('%H:%M:%S  ') + re.sub(r'^([IWE]) \(\d+\) ', r'\1 ', l)[:150])
def lier(): return DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
try: dl = lier()
except (DevLinkError, OSError) as e: sys.exit(f"Le P4 ne répond pas à DevLink : {e}\nSi l'écran est allumé et DevLink activé, débranche son alimentation 10 secondes, puis recommence.")
derniere, info = '', {}
def bt(commande):
    global derniere
    derniere = commande
    return dl.request(BT, commande.encode(), timeout=30).decode('utf-8', 'replace')
CAUSES = {1: 'mise sous tension', 3: 'redémarrage demandé', 4: 'plantage', 5: 'blocage', 6: 'blocage', 7: 'blocage', 9: 'tension trop basse'}
def enquete(e):
    """Le P4 ne répond plus : redémarré, bloqué, ou seule la liaison est coupée ?"""
    global dl
    with verrou: avant = len(releves)
    depart = time.time(); i = None
    print(f'--- Enquête (à copier en entier)\nPlus de réponse à « {derniere} » : {e}', flush=True)
    dl.close()
    while time.time() < depart + float(os.getenv('PG_RETOUR', '60')) and i is None:
        try: dl = lier(); i = dl.json(INFO)
        except (DevLinkError, OSError, ValueError): time.sleep(2)
    with verrou: images = len(releves) - avant
    if i is None: c = "le P4 ne répond plus du tout" if not images else "le jeu continue, mais le Bluetooth du launcher est bloqué"
    elif i.get('uptime_ms', 0) < info.get('uptime_ms', 0): c = f"le P4 a REDÉMARRÉ (cause {i.get('reset_reason')} : {CAUSES.get(i.get('reset_reason'), 'autre')})"
    else: c = "le P4 n'a pas redémarré : seule la liaison de test s'est coupée"
    if i is not None:
        try:
            print('État :', bt('status').replace('\n', ' ')[:1000])
            d = json.loads(dl.request(CRASH, timeout=10), strict=False).get('coredump')
            if d: print(f"Dernier plantage enregistré : tâche {d['task']}, " + ', '.join(f'{k} {d[k]:#x}' for k in ('pc', 'ra', 'mcause', 'mtval')) + '\n  pile :',
                        ' '.join(f'{x:x}' for x in d['stack'] if 0x40000000 <= x < 0x41000000 or 0x4ff00000 <= x < 0x4ffc0000)[:900])
        except (DevLinkError, OSError, ValueError, KeyError, TypeError) as x: print('Suite illisible :', x)
    print('Journal :', *(journal or ['vide']), sep='\n  ')
    print(f'launcher {info.get("launcher", "?")} • relevés du jeu depuis : {images}\nCONCLUSION : {c}.')
def radio():
    r = bt('radio')
    if r.startswith('{'): return json.loads(r)
    sys.exit(f"L'écran {ip} est un {info.get('board_name') or info.get('board', '?')} avec le launcher {info.get('launcher', '?')} : ce firmware n'a pas le test radio, installe la version bt5." if r.startswith('commands') else
             "Le launcher n'utilise pas la clé Bluetooth : branche-la et connecte l'enceinte." if r.startswith('no Bluetooth') else r)

def attendre(n, limite):
    """n relevés complets, après avoir jeté celui qui était en cours"""
    with verrou: debut = len(releves)
    fin = time.time() + limite; ping = time.time() + 5     # le P4 coupe au bout de 30 s de silence
    while time.time() < fin:
        if time.time() > ping: ping = time.time() + 5; dl.request(PING)
        with verrou: neufs = releves[debut + 1:]
        if len(neufs) >= n: return neufs[:n]
        time.sleep(.1)
    with verrou: return releves[debut + 1:]

REGLAGES = [('Tel quel', None), ('Enceinte liée, son coupé', 'mute 1'), ('Son 212 kbit/s', 'bitpool 32'),
            ('Son 146 kbit/s', 'bitpool 20'), ('Canal Wi-Fi non évité', 'span 0'), ('Écart de 20 MHz au Wi-Fi', 'span 20'),
            ('Paquets radio rapides', 'mbit 3'), ('Paquets radio moyens', 'mbit 2'), ('Wi-Fi du P4 à 8 dBm', 'wifi 8')]
if sys.argv[2:] == ['court']: REGLAGES = REGLAGES[:2]
try:
    info = dl.json(INFO); e = e0 = json.loads(bt('status'), strict=False)
    dire(f"{info.get('board_name', '?')} • launcher {info.get('launcher', '?')} • allumé depuis {info.get('uptime_ms', 0) // 1000} s • {e['dongle'] or 'aucune clé'} • enceinte {e['speaker']['name'] or 'aucune'} ({e['speaker']['state']}) {e['speaker']['error']}")
    if e.get('losses'): dire(f"la clé a déjà décroché {e['losses']} fois depuis l'allumage ({e['last_loss']})")
    if not e['dongle']: sys.exit("Aucune clé Bluetooth reconnue : branche-la, puis recommence.")
    if e['speaker']['state'] != 'playing':
        sys.exit("Le son ne sort pas encore sur l'enceinte (elle doit être « playing ») : connecte-la, lance un jeu avec le son, puis recommence.")
    r = radio()
except DevLinkError as e: enquete(e); sys.exit(1)
dire(f"Launcher {info.get('launcher', '?')} • clé {r['dongle']} • Wi-Fi canal {r['wifi_channel']}")
if not r['link']: sys.exit("L'enceinte Bluetooth n'est pas connectée : connecte-la, puis recommence.")
if not r['playing']: sys.exit("Le son ne sort pas sur l'enceinte Bluetooth : relance le son, puis recommence.")
if not attendre(1, 25): sys.exit("Aucune image envoyée : lance un jeu, reste dans la partie, puis recommence.")
dire(f'Essai de {len(REGLAGES)} réglages, deux fois : environ {len(REGLAGES) * 2 * (MESURES + 1) * 5 // 60 + 1} minutes. Joue normalement, sans quitter le jeu.')

def etat(r):
    role = {1: 'P4 maître', 0: 'enceinte maître'}.get(r.get('master'), 'rôle inconnu')
    if 'channels' in r:
        carte = f"{r['channels']} canaux sur 79, dont {r['in_wifi']} dans le Wi-Fi, saut adaptatif {'actif' if r['afh'] else 'INACTIF'}"
    else: carte = f"carte des canaux illisible ({r.get('afh_error')})"
    return f"{carte} • {role} • puissance {r.get('tx_dbm', '?')} dBm (max {r.get('tx_max_dbm', '?')}) • carte acceptée : {'oui' if r['map_status'] == 0 else r['map_status']}"

resultats, etats, refuses = {}, {}, set()
def passage(nom, commande):
    if commande and bt('tune ' + commande) != 'ok': refuses.add(nom); return
    time.sleep(1.5)
    a = radio(); t = attendre(MESURES, 5 * (MESURES + 3)); b = radio()
    if len(t) < MESURES: raise RuntimeError("Les images se sont arrêtées : le jeu a été quitté ou la liaison s'est coupée.")
    s = max(1, b['ms'] - a['ms'])
    son = (b['bytes'] - a['bytes']) * 8 / s
    resultats.setdefault(nom, []).append((*[sum(x) / len(t) for x in zip(*t)], son, b['held_avg_us'] / 1000, b['held_max_us'] / 1000,
                                          max(x[2] for x in t)))
    etats[nom] = etat(b)
    i, k, rec = resultats[nom][-1][:3]
    dire(f'{nom} : {i:.1f} images/s, réception {rec:.1f} ms')
code = 0
try:
    for ordre in (REGLAGES, REGLAGES[::-1]):
        for nom, commande in ordre:
            bt('tune off')
            passage(nom, commande)
except (DevLinkError, RuntimeError, OSError, ValueError, KeyError) as e:
    print('ARRÊT :', e); code = 1
    if isinstance(e, DevLinkError): enquete(e)
except KeyboardInterrupt:
    print('ARRÊT demandé'); code = 1
finally:
    try:
        print('Réglages remis comme avant :', bt('tune off'))
        x = json.loads(bt('status'), strict=False)
        if 'losses' in x: print(f"Décrochages de la clé pendant le test : {x['losses'] - e0['losses']}" + (f" ({x['last_loss']})" if x['losses'] > e0['losses'] else ''))
    except (DevLinkError, OSError, ValueError, KeyError): print("Réglages non remis : redémarre le P4, ils ne sont pas enregistrés.")

if resultats:
    print('--- Résultat (à copier en entier)')
    print(f"{info.get('launcher', '?')} • {r['dongle']} • canal {r['wifi_channel']} • qualité son {r['bitpool_min']}-{r['bitpool_max']} • paquet {r['mtu']} • {r['rate']} Hz")
    print(f"{'réglage':<26}{'img/s':>6}{'Kio':>6}{'récep.':>8}{'max':>7}{'débit':>7}{'son':>6}{'délai':>7}{'max':>6}")
    for nom, _ in REGLAGES:
        if nom in refuses: print(f'{nom:<26} refusé')
        if nom not in resultats: continue
        l = resultats[nom]; i, k, rec, son, d, dm, pire = (sum(x) / len(l) for x in zip(*l))
        print(f'{nom:<26}{i:>6.1f}{k:>6.0f}{rec:>8.1f}{pire:>7.1f}{k * 8.192 / max(rec, .1):>7.1f}{son:>6.0f}{d:>7.1f}{dm:>6.0f}   ({len(l)} passage{"s" * (len(l) > 1)})')
    print('récep. = ms pour recevoir une image, débit = Mbit/s pendant la réception, son = kbit/s, délai = ms par paquet de son')
    for nom in ('Tel quel', 'Canal Wi-Fi non évité', 'Écart de 20 MHz au Wi-Fi'):
        if nom in etats: print(f'{nom} : {etats[nom]}')
dl.close()
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
# Ctrl+C : le test s'arrête et remet les réglages, ce script attend qu'il ait fini
trap : INT
exec 3< <(exec docker logs -f --since 1s PortallRetro 2>&1); suivi=$!
docker run --rm -i --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" ${2:+"$2"} <&3 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
kill "$suivi" 2>/dev/null
exit $code
