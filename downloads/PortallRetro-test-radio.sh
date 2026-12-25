#!/bin/bash
# PortallRetro • test radio (Waveshare 7B) : qu'est-ce qui fait baisser le Wi-Fi quand le son part sur l'enceinte Bluetooth, et quel
# réglage le rend. Met d'abord le launcher de test bt9 par la carte SD s'il n'y est pas (à accepter sur l'écran ; Wi-Fi et réglages
# gardés), attend une partie avec le son, puis mesure : 4 minutes, et 7 de plus si le son freine encore. Le launcher bt9 fait tourner son
# programme en PSRAM au lieu de la flash, et donne la charge de ses deux cœurs. Rien n'est enregistré dans le
# P4 : le meilleur réglage reste en place jusqu'à son prochain redémarrage. Les outils restent dans /tmp/pg-radio-outils, que le
# prochain lancement réutilise et que le redémarrage de Tower vide.
# bash PortallRetro-test-radio.sh ADRESSE_IP_DU_P4 [court]      court : 4 minutes seulement
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] && [[ ${2:-} =~ ^(court)?$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [court]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=${PG_DOSSIER:-/tmp/pg-radio-outils}; mkdir -p "$W" || exit 1
depot=https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher
prendre() {     # fichier, adresse, empreinte
  echo "$3  $W/$1" | sha256sum -c --status 2>/dev/null && return
  curl -fsSL -o "$W/$1" "$2" && echo "$3  $W/$1" | sha256sum -c --status || { echo "$1 : introuvable ou différent, rien n'est lancé."; exit 1; }
}
prendre papp_dev.py "$depot/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py" ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb
prendre launcher.bin "$depot/74e0e32a8785ad05be323bcc83df8c484b2831f7/USB33/launcher_waveshare_p4_7b_052_rx6_yuv5_bt9_sd.bin" c8483ab5dac2f761f8468fed086b29af7c95d6b6c45b5721cb3eab953bbaa4bf
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-radio.sh dans l'image de PortallRetro. Entrée : le journal de PortallRetro.
# Met au besoin le launcher de test, attend une partie avec le son Bluetooth, puis change un réglage du P4 à la fois et mesure.
import collections, json, os, re, socket, struct, sys, threading, time
from papp_dev import DevLink, DevLinkError, BT, CRASH, GET, INFO, PING, REBOOT

ip, court = sys.argv[1], sys.argv[2:] == ['court']
ICI = os.path.dirname(os.path.abspath(__file__))
VITE = float(os.getenv('PG_VITE', '1'))     # essais à blanc seulement
MESURES = 3                     # relevés de 5 secondes gardés à chaque passage, après un relevé jeté
IMAGES = [int(x) for x in os.getenv('PG_PORTS', '5010-5019').split('-')]       # ports de l'application sur le P4
PANNES = DevLinkError, OSError, ValueError
class Arret(RuntimeError): pass
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

releves, verrou, suite = [], threading.Lock(), [None]
def lire():
    for ligne in sys.stdin:
        m = re.match(r'En jeu • ([\d.]+) ACK/s • Q\d+ • ([\d.]+) Kio', ligne)
        if m:
            lent = re.search(r'cycle_P95_ms=([\d.]+)', ligne)
            suite[0] = float(m[1]), float(m[2]), float(lent[1]) if lent else 0.; continue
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

dl, info, derniere = None, {}, ''
def lier():
    global dl, info
    if dl: dl.close()
    dl = DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
    info = dl.json(INFO)
def bt(commande):
    global derniere
    derniere = commande
    return dl.request(BT, commande.encode(), timeout=30 * max(VITE, .3)).decode('utf-8', 'replace')
def etat(): return json.loads(bt('status'), strict=False)
def radio():
    r = bt('radio')
    if r.startswith('{'): return json.loads(r)
    raise Arret(f"Le launcher {info.get('launcher', '?')} n'a pas le test radio." if r.startswith('commands') else
                "Le launcher n'utilise plus la clé Bluetooth : elle s'est débranchée, ou l'enceinte n'est pas connectée." if r.startswith('no Bluetooth') else r)

def lien():
    """Ce que le noyau de Tower sait de la connexion des images : (ports, paquets renvoyés, aller-retour en ms). None si illisible."""
    try:
        with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, 4) as s:         # inet_diag, sans droits particuliers
            s.settimeout(1)
            corps = struct.pack('=BBBBI', socket.AF_INET, socket.IPPROTO_TCP, 2, 0, 2) + bytes(48)
            s.send(struct.pack('=IHHII', 16 + len(corps), 20, 0x301, 1, 0) + corps)
            but, trouve = socket.inet_aton(ip), None
            while True:
                d = s.recv(65536); o = 0
                while o + 16 <= len(d):
                    n, t = struct.unpack_from('=IH', d, o)
                    if t in (2, 3) or n < 16: return trouve
                    m = d[o + 16:o + n]; ports = struct.unpack('>HH', m[4:8]); a = 72
                    while m[24:28] == but and IMAGES[0] <= ports[1] <= IMAGES[1] and a + 4 <= len(m):
                        l, k = struct.unpack_from('=HH', m, a)
                        if l < 4: break
                        if k == 2 and l >= 108: trouve = ports, struct.unpack_from('=I', m, a + 104)[0], struct.unpack_from('=I', m, a + 72)[0] / 1000
                        a += l + 3 & ~3
                    o += n + 3 & ~3
    except (OSError, struct.error): return None
def charge(a, b):
    """Part du temps où chaque cœur du P4 travaille, puis où chaque tâche tourne, en % d'un cœur"""
    if 'idle' not in a or 'idle' not in b: return None
    d = max(1, b['cpu_us'] - a['cpu_us'] & 0xffffffff)
    def part(x, y): return 100 * (y - x & 0xffffffff) / d
    taches = {n: part(a['tasks'][n], v) for n, v in b['tasks'].items() if n in a['tasks']}
    return [min(100., max(0., 100 - part(x, y))) for x, y in zip(a['idle'], b['idle'])], {n: v for n, v in taches.items() if v < 105}

CAUSES = {1: 'mise sous tension', 3: 'redémarrage demandé', 4: 'plantage', 5: 'blocage', 6: 'blocage', 7: 'blocage', 9: 'tension trop basse'}
def enquete(e):
    """Le P4 ne répond plus : redémarré, bloqué, ou seule la liaison est coupée ?"""
    with verrou: avant = len(releves)
    allume, fin, vu = info.get('uptime_ms', 0), time.time() + float(os.getenv('PG_RETOUR', '60')), False
    print(f'--- Enquête (à copier en entier)\nPlus de réponse à « {derniere} » : {e}', flush=True)
    while time.time() < fin and not vu:
        try: lier(); vu = True
        except PANNES: time.sleep(2)
    with verrou: images = len(releves) - avant
    if not vu: c = "le P4 ne répond plus du tout" if not images else "le jeu continue, mais le Bluetooth du launcher est bloqué"
    elif info.get('uptime_ms', 0) < allume: c = f"le P4 a REDÉMARRÉ (cause {info.get('reset_reason')} : {CAUSES.get(info.get('reset_reason'), 'autre')})"
    else: c = "le P4 n'a pas redémarré : seule la liaison de test s'est coupée"
    if vu:
        try:
            print('État :', bt('status').replace('\n', ' ')[:1000])
            d = json.loads(dl.request(CRASH, timeout=10), strict=False).get('coredump')
            if d: print(f"Dernier plantage enregistré : tâche {d['task']}, " + ', '.join(f'{k} {d[k]:#x}' for k in ('pc', 'ra', 'mcause', 'mtval')) + '\n  pile :',
                        ' '.join(f'{x:x}' for x in d['stack'] if 0x40000000 <= x < 0x41000000 or 0x48000000 <= x < 0x48240000 or 0x4ff00000 <= x < 0x4ffc0000)[:900])
        except (*PANNES, KeyError, TypeError) as x: print('Suite illisible :', x)
    print('Journal :', *(journal or ['vide']), sep='\n  ')
    print(f'launcher {info.get("launcher", "?")} • relevés du jeu depuis : {images}\nCONCLUSION : {c}.')

# ── Le launcher de test, par la carte SD : comme une mise à jour, le Wi-Fi et les réglages restent ──
def sur_carte(nom):
    try: d = dl.request(GET, struct.pack('<II', 0, 112) + f'/sd/update/{nom}'.encode() + b'\0', timeout=20)[4:]
    except PANNES: return ''
    return d[48:80].split(b'\0')[0].decode('ascii', 'replace')
def installer():
    with open(ICI + '/launcher.bin', 'rb') as f: donnees = f.read()
    version, projet = (donnees[a:a + 32].split(b'\0')[0].decode() for a in (48, 80))
    if info.get('launcher') == version: return
    if projet != 'launcher_' + info.get('board', '?'):
        sys.exit(f"Ce test est fait pour la Waveshare 7B, et cet écran est « {info.get('board_name') or info.get('board', '?')} ». Rien n'est envoyé.")
    if not info.get('sd'): sys.exit("Le launcher ne voit pas de carte SD : l'installation passe par elle. Rien n'est envoyé.")
    dire(f"Launcher actuel : {info.get('launcher', '?')}. J'installe celui du test : {version}. Le Wi-Fi et tes réglages restent.")
    fin, dit = time.time() + 600 * VITE, False
    while info.get('app_state') != 'idle':
        if not dit: dit = True; dire(">>> Une application est ouverte : reviens à l'accueil du launcher. J'attends.")
        if time.time() > fin: sys.exit("L'application est toujours ouverte : rien n'est envoyé. Relance la commande depuis l'accueil du launcher.")
        time.sleep(3 * VITE)
        try: lier()
        except PANNES: pass
    dire(f'Envoi sur la carte SD ({len(donnees) / 1e6:.1f} Mo)…')
    try: dl.put(ICI + '/launcher.bin', '/sd/update/launcher.bin')
    except PANNES as e: sys.exit(f"\nEnvoi arrêté : {e}\nLe launcher n'a pas changé. Relance la même commande.")
    try: dl.request(REBOOT)
    except PANNES: pass
    dire(f"Le P4 redémarre.\n>>> SUR L'ÉCRAN, à la question « Install launcher {version} from the SD card? », touche « Install ». N'éteins rien ensuite. J'attends.")
    fin, vu, revenu = time.time() + 600 * VITE, '', 0
    while time.time() < fin:
        time.sleep(5 * VITE)
        try: lier(); vu = info.get('launcher', '')
        except PANNES: revenu = 0; continue
        if vu == version: dire(f'✔ Launcher {version} installé.'); return
        revenu = 0 if sur_carte('launcher.bin') else revenu + 1       # le launcher renomme le fichier une fois installé
        if revenu >= 3: sys.exit(f"✘ Le launcher {version} a été installé, mais le P4 est revenu tout seul au {vu} : le nouveau n'a pas démarré. Dis-le-moi.")
    sys.exit(f"Pas encore installé (vu : {vu or 'aucune réponse'}). Le fichier attend sur la carte SD : la question revient à chaque démarrage.\nTouche « Install », puis relance la même commande.")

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
def partie():
    """Attend l'enceinte, le son et les images. Rend l'état du Bluetooth."""
    dit, fin, perdu = '', time.time() + 900 * VITE, 0
    while time.time() < fin:
        try:
            e = etat(); perdu = 0; s = e['speaker']['state']
            if not e['dongle']: manque = "branche l'Atom"
            elif s in ('off', 'no dongle', 'connecting', 'retry'): manque = "allume l'enceinte, connecte-la dans les réglages Bluetooth du launcher si elle ne revient pas seule, puis lance un jeu avec le son"
            elif s != 'playing' or not attendre(1, 15): manque = 'lance PortallRetro et un jeu avec le son, puis joue'
            else: return e
        except (*PANNES, KeyError):
            perdu += 1; manque = dit
            if perdu > 20: raise
            time.sleep(2 * VITE)
            try: lier()
            except PANNES: pass
        if manque != dit: dit = manque; dire(f'>>> {manque[0].upper()}{manque[1:]}. J\'attends, le test démarre tout seul.')
        time.sleep(2 * VITE)
    raise Arret("Toujours pas de partie avec le son sur l'enceinte : relance la commande quand tu y es.")

TEL, VEILLE, GARDE, COUPE, TOUT = 'Tel quel', 'Veille du Wi-Fi remise', 'Données gardées', 'Son coupé', 'Tout ensemble'
RAPIDES, MOYENS, SPAN0, SPAN24, SON212, SON146 = 'Paquets radio rapides', 'Paquets radio moyens', 'Canal Wi-Fi non évité', 'Écart de 24 MHz au Wi-Fi', 'Son 212 kbit/s', 'Son 146 kbit/s'
REGLAGES = {TEL: (), VEILLE: ('sleep 1',), GARDE: ('keep 1',), COUPE: ('mute 1',), RAPIDES: ('mbit 3',), MOYENS: ('mbit 2',), SPAN0: ('span 0',), SPAN24: ('span 24',),
            SON212: ('bitpool 32',), SON146: ('bitpool 20',), 'Wi-Fi du P4 à 8 dBm': ('wifi 8',), TOUT: ('mbit 3', 'span 24', 'bitpool 32')}
BASE, AUTRES = list(REGLAGES)[:4], [] if court else list(REGLAGES)[4:]
try:
    try: lier()
    except PANNES as e: sys.exit(f"Le P4 ne répond pas à DevLink : {e}\nVérifie le PIN et que DevLink est activé. Si l'écran est allumé, débranche son alimentation 10 secondes, puis recommence.")
    installer()
    e = e0 = partie()
    r = r0 = radio()
except Arret as e: sys.exit(str(e))
except PANNES as e: enquete(e); sys.exit(1)
if not r['link'] or not r['playing']: sys.exit("Le son ne sort plus sur l'enceinte Bluetooth : relance-le, puis recommence.")
distance = os.getenv('PG_DISTANCE', '')
distance = (f'Atom à {distance} cm' if distance else 'distance non donnée') + (f", {r['tx_dbm']} dBm" if 'tx_dbm' in r else '')
puce = f"puce Wi-Fi {r.get('c6_fw') or '?'}, envoi {'groupé' if r.get('tx_aggr') else 'paquet par paquet'}" if 'tx_aggr' in r else 'puce Wi-Fi ?'
dire(f"{info.get('board_name', '?')} • launcher {info.get('launcher', '?')} • {puce} • canal {r['wifi_channel']} • {r['dongle']} • {distance} • enceinte {e['speaker']['name']}")
if e.get('losses'): dire(f"La clé a déjà décroché {e['losses']} fois depuis l'allumage ({e['last_loss']}).")
dire('Début : 4 minutes' + (". Si le son freine encore le Wi-Fi, les réglages radio suivent : 7 minutes de plus" if AUTRES else '') + '. Joue normalement, sans quitter le jeu.')

def decrire(r):
    role = {1: 'P4 maître', 0: 'enceinte maître'}.get(r.get('master'), 'rôle inconnu')
    if 'channels' in r:
        carte = f"{r['channels']} canaux sur 79, dont {r['in_wifi']} dans le Wi-Fi, saut adaptatif {'actif' if r['afh'] else 'INACTIF'}"
    else: carte = f"carte des canaux illisible ({r.get('afh_error')})"
    return f"{carte} • {role} • puissance {r.get('tx_dbm', '?')} dBm (max {r.get('tx_max_dbm', '?')}) • signal {r.get('rssi', '?')} • carte acceptée : {'oui' if r['map_status'] == 0 else r['map_status']}"

resultats, etats, refuses, charges, liens = {}, {}, set(), {}, {}
def regler(commandes):
    bt('tune off')
    return all([bt('tune ' + c) == 'ok' for c in commandes])
def passage(nom):
    if nom in refuses: return
    if not regler(REGLAGES[nom]): refuses.add(nom); return
    fin = time.time() + 15 * VITE
    while nom != COUPE and not radio()['playing'] and time.time() < fin: time.sleep(.5 * VITE)     # le son reprend
    time.sleep(1.5 * VITE)
    a, la = radio(), lien(); t = attendre(MESURES, 5 * (MESURES + 3)); b, lb = radio(), lien()
    if len(t) < MESURES: raise Arret("Les images se sont arrêtées : le jeu a été quitté ou la liaison s'est coupée.")
    if nom != COUPE and not (a['playing'] and b['playing']): raise Arret(f"Le son s'est arrêté sur l'enceinte pendant « {nom} ».")
    s = max(1, b['ms'] - a['ms'])
    son, jetees = (b['bytes'] - a['bytes']) * 8 / s, (b.get('tx_dropped_frames', 0) - a.get('tx_dropped_frames', 0)) * 60000 / s
    i, k, lent, rec = [sum(x) / len(t) for x in zip(*t)]
    resultats.setdefault(nom, []).append((i, k, rec, k * 8.192 / max(rec, .1), lent, son, jetees))
    etats[nom] = b
    if charge(a, b): charges.setdefault(nom, []).append(charge(a, b))
    if la and lb and la[0] == lb[0]: liens.setdefault(nom, []).append(((lb[1] - la[1]) * 60000 / s, (la[2] + lb[2]) / 2))
    dire(f'{nom} : {i:.1f} images/s, {resultats[nom][-1][3]:.1f} Mbit/s')

def debits(nom): return [p[3] for p in resultats.get(nom, ())]
def lents(nom): return [p[4] for p in resultats.get(nom, ())]
def moyen(nom): return sum(debits(nom)) / len(debits(nom))
def mieux(a, b, seuil=1.2):
    """a donne nettement plus de débit que b, à chaque passage"""
    x, y = debits(a), debits(b)
    return min(len(x), len(y)) > 1 and moyen(a) > seuil * moyen(b) and min(x) > max(y)
def calme(a, b):
    """a donne nettement moins d'à-coups que b, à chaque passage"""
    x, y = lents(a), lents(b)
    return min(len(x), len(y)) > 1 and min(x) > 0 and sum(y) / len(y) > 1.25 * sum(x) / len(x) and max(x) < min(y)
def coeurs(nom): return [sum(x) / len(x) for x in zip(*(c for c, _ in charges.get(nom, ())))]
def taches(nom):
    """Les tâches qui prennent le plus, en % d'un cœur"""
    l = charges.get(nom, ())
    t = {n: sum(x.get(n, 0) for _, x in l) / len(l) for n in {n for _, x in l for n in x}}
    return ', '.join(f'{n} {v:.0f}' for n, v in sorted(t.items(), key=lambda x: -x[1])[:8] if v >= 1)
def renvois(nom): return sum(x for x, _ in liens[nom]) / len(liens[nom])
def effet(a, b):
    """Ce que change a par rapport à b"""
    d = f'{moyen(b):.0f} → {moyen(a):.0f} Mbit/s'
    if mieux(a, b): return f'AIDE, {d}'
    if mieux(b, a): return f'GÊNE, {d}'
    if calme(a, b): return f"AIDE contre les à-coups ({sum(lents(b)) / len(lents(b)):.0f} → {sum(lents(a)) / len(lents(a)):.0f} ms), débit pareil ({d})"
    return f'ne change rien de net ({d})'
def conclure():
    if min(len(debits(TEL)), len(debits(COUPE))) < 2: return ['test incomplet, pas de conclusion.']
    c = []
    if len(debits(VEILLE)) > 1: c.append(f'Couper la veille du Wi-Fi : {effet(TEL, VEILLE)}.')
    if len(debits(GARDE)) > 1:
        j = sum(p[6] for p in resultats[TEL]) / len(resultats[TEL])
        c.append(f"Garder les données au lieu de les jeter : {effet(GARDE, TEL)}. L'écran en jetait {j:.0f} par minute.")
    avec, sans = moyen(TEL), moyen(COUPE)
    if not mieux(COUPE, TEL):
        return c + [f"Le son Bluetooth ne freine pas le Wi-Fi : {avec:.0f} Mbit/s avec, {sans:.0f} sans." + (' Mais le débit est faible même son coupé : la cause est ailleurs.' if sans < 20 else '')]
    debut = f"Le son Bluetooth fait passer le débit de {sans:.0f} à {avec:.0f} Mbit/s"
    x, y = coeurs(TEL), coeurs(COUPE)
    if x and y:
        c.append(f"Avec le son, les deux cœurs du P4 travaillent à {x[0]:.0f} et {x[1]:.0f} % ({y[0]:.0f} et {y[1]:.0f} % sans) : " +
                 ("il reste de la marge, le P4 n'est pas saturé." if max(x) < 93 else "un cœur est saturé, avec ou sans le son." if max(y) >= 93 else
                  "le son SATURE un cœur, le launcher en fait trop."))
    if TEL in liens and COUPE in liens:
        v, w = renvois(TEL), renvois(COUPE)
        c.append(f"Paquets que Tower a dû renvoyer : {v:.0f} par minute avec le son, {w:.0f} sans" + (" : des paquets se PERDENT à cause du son." if v > 2 * w + 20 else '.'))
    if code or not AUTRES: return c + [debut + '.']
    if any(mieux(a, b) or mieux(b, a) for a, b in ((RAPIDES, MOYENS), (SPAN24, SPAN0), (TOUT, SON212), (TEL, SPAN0))):
        return c + [debut + ". À son égal, changer seulement la façon d'émettre change le débit : c'est la RADIO du Bluetooth qui gêne le Wi-Fi."]
    if mieux(SON146, TEL) or mieux(SON212, TEL):
        return c + [debut + ". Envoyer moins de son aide, mais changer la façon d'émettre n'a rien changé : radio ou travail du P4, pas encore départagé."]
    return c + [debut + ". Aucun réglage radio ne le rend : cause pas encore départagée."]

code, garde = 0, None
try:
    for nom in BASE + BASE[::-1]: passage(nom)
    if AUTRES and mieux(COUPE, TEL):
        dire('Le son freine encore le Wi-Fi : réglages radio, environ 7 minutes.')
        for nom in (*AUTRES, TEL, *AUTRES[::-1]): passage(nom)
except (Arret, *PANNES, KeyError) as e:
    print('ARRÊT :', e); code = 1
    if isinstance(e, DevLinkError): enquete(e)
except KeyboardInterrupt:
    print('ARRÊT demandé'); code = 1
finally:
    try:
        if not code:
            choix = [n for n in REGLAGES if n not in (TEL, COUPE) and mieux(n, TEL, 1.15)]
            if choix:
                garde = max(choix, key=moyen)
                if not regler(REGLAGES[garde]): garde = None
        if not garde: print('Réglages remis comme avant :', bt('tune off'))
        x = etat()
        if 'losses' in x: print(f"Décrochages de la clé pendant le test : {x['losses'] - e0['losses']}" + (f" ({x['last_loss']})" if x['losses'] > e0['losses'] else ''))
    except (*PANNES, KeyError): print("Réglages non remis : redémarre le P4, ils ne sont pas enregistrés.")

if resultats:
    print('--- Résultat (à copier en entier)')
    print(f"{info.get('launcher', '?')} • {puce} • {r0['dongle']} • {distance} • canal {r0['wifi_channel']} • qualité son {r0['bitpool_min']}-{r0['bitpool_max']} • paquet {r0['mtu']} • {r0['rate']} Hz")
    print(f"{'réglage':<26}{'img/s':>6}{'Kio':>6}{'récep.':>8}{'Mbit/s':>8}{'(passages)':>21}{'lentes':>8}{'son':>6}{'jetées':>8}")
    for nom in REGLAGES:
        if nom in refuses: print(f'{nom:<26} refusé')
        if nom not in resultats: continue
        i, k, rec, d, lent, son, jetees = (sum(x) / len(x) for x in zip(*resultats[nom]))
        print(f"{nom:<26}{i:>6.1f}{k:>6.0f}{rec:>8.1f}{d:>8.1f}{' / '.join(f'{x:.1f}' for x in debits(nom)):>21}{lent:>8.0f}{son:>6.0f}{jetees:>8.0f}")
    print("récep. = ms pour recevoir une image • lentes = ms entre deux images pour les 5 % les plus lentes • son = kbit/s • jetées = trames jetées par l'écran, par minute")
    if charges or liens:
        print(f"{'P4 et liaison':<26}{'cœur 0':>8}{'cœur 1':>8}{'renvois':>9}{'A/R':>7}")
        for nom in REGLAGES:
            if nom not in charges and nom not in liens: continue
            x = coeurs(nom) or [None] * 2; y = [renvois(nom), sum(m for _, m in liens[nom]) / len(liens[nom])] if nom in liens else [None] * 2
            print(f"{nom:<26}" + ''.join('-'.rjust(l) if v is None else f'{v:.0f}{u}'.rjust(l) for v, l, u in zip((*x, *y), (8, 8, 9, 7), (' %', ' %', '', ''))))
        print("cœur = temps où il travaille • renvois = paquets renvoyés par Tower, par minute • A/R = aller-retour en ms")
        for nom in (TEL, COUPE):
            if nom in charges: print(f"Tâches, {nom.lower()} (% d'un cœur) : {taches(nom)}")
    for nom in (TEL, SPAN0, SPAN24):
        if nom in etats: print(f'{nom} : {decrire(etats[nom])}')
    z = etats.get(TEL, {})
    if z.get('tx_waits'): print(f"Envoi vers la puce Wi-Fi depuis l'allumage : {z['tx_frames']} trames, {z['tx_waits']} attentes ({z['tx_wait_ms'] / z['tx_waits']:.0f} ms en moyenne, {z['tx_wait_max_ms']} au plus), {z['tx_dropped_frames']} jetées")
    for c in conclure(): print('CONCLUSION :', c)
    if garde: print(f"Le meilleur réglage, « {garde} » ({moyen(garde):.0f} Mbit/s), reste en place jusqu'au prochain redémarrage du P4.")
dl.close()
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/papp_dev.py" "$W/launcher.bin" "$W/essai.py"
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
exit $code
