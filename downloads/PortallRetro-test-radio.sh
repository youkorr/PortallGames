#!/bin/bash
# PortallRetro • test radio : quel réglage Bluetooth rend le débit Wi-Fi à un P4 (launcher de test bt7), pendant une partie avec
# le son sur l'enceinte Bluetooth. D'abord avec et sans le son (2 minutes) ; s'il reste un écart, les autres réglages. Rien n'est
# enregistré dans le P4 : s'il y a un meilleur réglage il reste en place jusqu'au prochain redémarrage du P4, sinon tout est remis.
# bash PortallRetro-test-radio.sh ADRESSE_IP_DU_P4 [court]      court : seulement avec et sans le son, 2 minutes
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] && [[ ${2:-} =~ ^(court)?$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [court]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-radio.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-radio.sh dans le conteneur, pendant une partie. Entrée : le journal de PortallRetro.
# Change un réglage Bluetooth du P4 à la fois et mesure. Rien n'est enregistré : redémarrer le P4 efface tout.
import collections, json, os, re, sys, threading, time
from papp_dev import DevLink, DevLinkError, BT, CRASH, INFO, PING

ip = sys.argv[1]
VITE = float(os.getenv('PG_VITE', '1'))     # essais à blanc seulement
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
    return dl.request(BT, commande.encode(), timeout=30 * VITE).decode('utf-8', 'replace')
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
class Arret(RuntimeError): pass
def radio():
    r = bt('radio')
    if r.startswith('{'): return json.loads(r)
    raise Arret(f"L'écran {ip} est un {info.get('board_name') or info.get('board', '?')} avec le launcher {info.get('launcher', '?')} : ce firmware n'a pas le test radio, installe la version bt7." if r.startswith('commands') else
                "Le launcher n'utilise plus la clé Bluetooth : elle s'est débranchée, ou l'enceinte n'est pas connectée." if r.startswith('no Bluetooth') else r)

def attendre(n, limite):
    """n relevés complets, après avoir jeté celui qui était en cours"""
    with verrou: debut = len(releves)
    fin = time.time() + limite * VITE; ping = time.time() + 5     # le P4 coupe au bout de 30 s de silence
    while time.time() < fin:
        if time.time() > ping: ping = time.time() + 5; dl.request(PING)
        with verrou: neufs = releves[debut + 1:]
        if len(neufs) >= n: return neufs[:n]
        time.sleep(.1)
    with verrou: return releves[debut + 1:]

TEL, COUPE, TOUT = 'Tel quel', "Enceinte liée, son coupé", 'Tout ensemble'
REGLAGES = [(TEL, ()), (COUPE, ('mute 1',)), ('Paquets radio rapides', ('mbit 3',)), ('Paquets radio moyens', ('mbit 2',)),
            ('Canal Wi-Fi non évité', ('span 0',)), ('Écart de 24 MHz au Wi-Fi', ('span 24',)), ('Son 212 kbit/s', ('bitpool 32',)),
            ('Son 146 kbit/s', ('bitpool 20',)), ('Wi-Fi du P4 à 8 dBm', ('wifi 8',)), (TOUT, ('mbit 3', 'span 24', 'bitpool 32'))]
AUTRES = [] if sys.argv[2:] == ['court'] else REGLAGES[2:]
try:
    info = dl.json(INFO); e = e0 = json.loads(bt('status'), strict=False)
    dire(f"{info.get('board_name', '?')} • launcher {info.get('launcher', '?')} • allumé depuis {info.get('uptime_ms', 0) // 1000} s • {e['dongle'] or 'aucune clé'} • enceinte {e['speaker']['name'] or 'aucune'} ({e['speaker']['state']}) {e['speaker']['error']}")
    if e.get('losses'): dire(f"la clé a déjà décroché {e['losses']} fois depuis l'allumage ({e['last_loss']})")
    if not e['dongle']: sys.exit("Aucune clé Bluetooth reconnue : branche-la, puis recommence.")
    if e['speaker']['state'] != 'playing':
        sys.exit("Le son ne sort pas encore sur l'enceinte (elle doit être « playing ») : connecte-la, lance un jeu avec le son, puis recommence.")
    r = r0 = radio()
except Arret as e: sys.exit(str(e))
except DevLinkError as e: enquete(e); sys.exit(1)
distance = os.getenv('PG_DISTANCE', '')
distance = f'Atom à {distance} cm' if distance else 'distance non donnée'
distance += f", {r['tx_dbm']} dBm" if 'tx_dbm' in r else ''
dire(f"Launcher {info.get('launcher', '?')} • clé {r['dongle']} • Wi-Fi canal {r['wifi_channel']} • {distance}")
if not r['link']: sys.exit("L'enceinte Bluetooth n'est pas connectée : connecte-la, puis recommence.")
if not r['playing']: sys.exit("Le son ne sort pas sur l'enceinte Bluetooth : relance le son, puis recommence.")
if not attendre(1, 25): sys.exit("Aucune image envoyée : lance un jeu, reste dans la partie, puis recommence.")
dire('Avec et sans le son, deux fois : 2 minutes' + (". S'il reste un écart, les autres réglages suivent : 7 minutes de plus" if AUTRES else '') + '. Joue normalement, sans quitter le jeu.')

def etat(r):
    role = {1: 'P4 maître', 0: 'enceinte maître'}.get(r.get('master'), 'rôle inconnu')
    if 'channels' in r:
        carte = f"{r['channels']} canaux sur 79, dont {r['in_wifi']} dans le Wi-Fi, saut adaptatif {'actif' if r['afh'] else 'INACTIF'}"
    else: carte = f"carte des canaux illisible ({r.get('afh_error')})"
    return f"{carte} • {role} • puissance {r.get('tx_dbm', '?')} dBm (max {r.get('tx_max_dbm', '?')}) • signal {r.get('rssi', '?')} • carte acceptée : {'oui' if r['map_status'] == 0 else r['map_status']}"

resultats, etats, refuses = {}, {}, set()
def regler(commandes):
    bt('tune off')
    return all([bt('tune ' + c) == 'ok' for c in commandes])
def passage(nom, commandes):
    if not regler(commandes): refuses.add(nom); return
    fin = time.time() + 15 * VITE
    while nom != COUPE and not radio()['playing'] and time.time() < fin: time.sleep(.5 * VITE)     # le son reprend
    time.sleep(1.5 * VITE)
    a = radio(); t = attendre(MESURES, 5 * (MESURES + 3)); b = radio()
    if len(t) < MESURES: raise Arret("Les images se sont arrêtées : le jeu a été quitté ou la liaison s'est coupée.")
    if nom != COUPE and not (a['playing'] and b['playing']): raise Arret(f"Le son s'est arrêté sur l'enceinte pendant « {nom} ».")
    s = max(1, b['ms'] - a['ms'])
    son = (b['bytes'] - a['bytes']) * 8 / s
    i, k, rec = [sum(x) / len(t) for x in zip(*t)]
    resultats.setdefault(nom, []).append((i, k, rec, k * 8.192 / max(rec, .1), son, b['held_avg_us'] / 1000))
    etats[nom] = etat(b)
    dire(f'{nom} : {i:.1f} images/s, {resultats[nom][-1][3]:.1f} Mbit/s')

def debits(nom): return [p[3] for p in resultats.get(nom, ())]
def moyen(nom): return sum(debits(nom)) / len(debits(nom))
def mieux(a, b, seuil=1.2):
    """a donne nettement plus de débit que b, à chaque passage"""
    x, y = debits(a), debits(b)
    return min(len(x), len(y)) > 1 and moyen(a) > seuil * moyen(b) and min(x) > max(y)
def conclure():
    if min(len(debits(TEL)), len(debits(COUPE))) < 2: return 'test incomplet, pas de conclusion.'
    avec, sans = moyen(TEL), moyen(COUPE)
    if not mieux(COUPE, TEL):
        return f"le son Bluetooth ne freine pas le Wi-Fi : {avec:.0f} Mbit/s avec le son, {sans:.0f} sans." + (' Mais le débit est faible même son coupé : la cause est ailleurs.' if sans < 20 else '')
    debut = f"le son Bluetooth fait passer le débit de {sans:.0f} à {avec:.0f} Mbit/s"
    if code or not AUTRES: return debut + '.'
    radio_seule = [('Paquets radio rapides', 'Paquets radio moyens'), ('Écart de 24 MHz au Wi-Fi', 'Canal Wi-Fi non évité'), (TOUT, 'Son 212 kbit/s'), (TEL, 'Canal Wi-Fi non évité')]
    if any(mieux(a, b) or mieux(b, a) for a, b in radio_seule):
        return debut + ". À son égal, changer seulement la façon d'émettre change le débit : c'est la RADIO du Bluetooth qui gêne le Wi-Fi."
    if mieux('Son 146 kbit/s', TEL) or mieux('Son 212 kbit/s', TEL):
        return debut + ". Envoyer moins de son aide, mais changer la façon d'émettre n'a rien changé : radio ou travail du P4, pas encore départagé."
    return debut + ". Aucun autre réglage ne le rend : cause pas encore départagée."

code, garde = 0, None
try:
    tel, coupe = REGLAGES[:2]
    for nom, commandes in (tel, coupe, coupe, tel): passage(nom, commandes)
    if AUTRES and mieux(COUPE, TEL):
        dire("Le son freine le Wi-Fi : essai des autres réglages, environ 7 minutes.")
        for nom, commandes in (*AUTRES, tel, *AUTRES[::-1]): passage(nom, commandes)
except (DevLinkError, Arret, OSError, ValueError, KeyError) as e:
    print('ARRÊT :', e); code = 1
    if isinstance(e, DevLinkError): enquete(e)
except KeyboardInterrupt:
    print('ARRÊT demandé'); code = 1
finally:
    try:
        if not code:
            choix = [n for n, _ in REGLAGES if n not in (TEL, COUPE) and mieux(n, TEL, 1.15)]
            if choix:
                garde = max(choix, key=moyen)
                if not regler(dict(REGLAGES)[garde]): garde = None
        if not garde: print('Réglages remis comme avant :', bt('tune off'))
        x = json.loads(bt('status'), strict=False)
        if 'losses' in x: print(f"Décrochages de la clé pendant le test : {x['losses'] - e0['losses']}" + (f" ({x['last_loss']})" if x['losses'] > e0['losses'] else ''))
    except (DevLinkError, OSError, ValueError, KeyError): print("Réglages non remis : redémarre le P4, ils ne sont pas enregistrés.")

if resultats:
    print('--- Résultat (à copier en entier)')
    print(f"{info.get('launcher', '?')} • {r0['dongle']} • {distance} • canal {r0['wifi_channel']} • qualité son {r0['bitpool_min']}-{r0['bitpool_max']} • paquet {r0['mtu']} • {r0['rate']} Hz")
    print(f"{'réglage':<26}{'img/s':>6}{'Kio':>6}{'récep.':>8}{'Mbit/s':>8}{'(passages)':>21}{'son':>6}{'délai':>7}")
    for nom, _ in REGLAGES:
        if nom in refuses: print(f'{nom:<26} refusé')
        if nom not in resultats: continue
        i, k, rec, d, son, delai = (sum(x) / len(x) for x in zip(*resultats[nom]))
        print(f"{nom:<26}{i:>6.1f}{k:>6.0f}{rec:>8.1f}{d:>8.1f}{' / '.join(f'{x:.1f}' for x in debits(nom)):>21}{son:>6.0f}{delai:>7.1f}")
    print('récep. = ms pour recevoir une image, son = kbit/s envoyés, délai = ms par paquet de son')
    for nom in (TEL, 'Canal Wi-Fi non évité', 'Écart de 24 MHz au Wi-Fi'):
        if nom in etats: print(f'{nom} : {etats[nom]}')
    print('CONCLUSION :', conclure())
    if garde: print(f"Le meilleur réglage, « {garde} » ({moyen(garde):.0f} Mbit/s), reste en place jusqu'au prochain redémarrage du P4.")
dl.close()
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rp "Distance entre l'Atom (ou la clé) et l'écran, en cm, à peu près : " PG_DISTANCE
[[ $PG_DISTANCE =~ ^[0-9]{1,4}$ ]] || PG_DISTANCE=
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN PG_DISTANCE
# Ctrl+C : le test s'arrête et remet les réglages, ce script attend qu'il ait fini
trap : INT
exec 3< <(exec docker logs -f --since 1s PortallRetro 2>&1); suivi=$!
docker run --rm -i --network host -e PAPP_DEVLINK_TOKEN -e PG_DISTANCE -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" ${2:+"$2"} <&3 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
kill "$suivi" 2>/dev/null
rm -f "$W/papp_dev.py" "$W/essai.py"; rmdir "$W"
exit $code
