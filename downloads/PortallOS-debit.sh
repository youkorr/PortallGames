#!/bin/bash
# PortallOS • le son Bluetooth freine-t-il le Wi-Fi de l'écran, et par quoi : le programme et l'USB, ou la radio de la clé ? Sans jeu, trois minutes environ.
# L'écran fabrique le son et fait travailler l'USB comme d'habitude, une fois avec la radio de la clé, une fois sans : la différence est ce que coûte la
# radio. Si c'est elle, l'écran essaie ensuite de la rendre plus discrète, et propose de garder ce qui aide.
# Il faut PortallOS 0.1.4 ou plus récent, sur son accueil, « Mesures pendant le jeu » activé dans ses réglages, et l'enceinte connectée.
# Rien n'est gardé ni effacé, ni sur Tower ni sur l'écran, sauf le réglage que tu choisis de garder. L'outil reste dans /tmp/portallos-outils, que le
# redémarrage de Tower vide.
# bash PortallOS-debit.sh ADRESSE_IP_DE_L_ECRAN            mesure
# bash PortallOS-debit.sh ADRESSE_IP_DE_L_ECRAN normal     remet la clé comme elle était, sans rien mesurer
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ && ${2:-normal} = normal ]] || { echo "bash $0 ADRESSE_IP_DE_L_ECRAN [normal]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=${PG_DOSSIER:-/tmp/portallos-outils}; mkdir -p "$W" || exit 1
cat > "$W/debit.py" <<'PY'
# Lancé par PortallOS-debit.sh dans l'image de PortallRetro.
import http.client, os, re, select, socket, struct, sys, time, urllib.request

ip, NORMAL, PORT = sys.argv[1], sys.argv[2:] == ['normal'], int(os.getenv('PG_BANC', '5030'))
VITE = float(os.getenv('PG_VITE', '1'))     # essais à blanc seulement
DUREE = max(1000, int(7000 * VITE))         # ms par mesure, après une première seconde qui ne compte pas
BLOC = os.urandom(65536)
class Rate(Exception): pass
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)
def fr(x, n=1): return f'{x:.{n}f}'.replace('.', ',')

# ── Ce que l'écran répond : une ligne par connexion ──
def ouvre():
    s = socket.socket()
    try:
        s.settimeout(6); s.connect((ip, PORT))
        return s
    except OSError: s.close(); raise
def demande(ligne, delai=30):
    with ouvre() as s:
        s.settimeout(delai); s.sendall(ligne.encode() + b'\n')
        r = b''
        while b'\n' not in r:
            x = s.recv(1000)
            if not x: raise OSError('coupé')
            r += x
    r = r.decode('utf-8', 'replace').strip()
    if not r.startswith('ok'): raise Rate(r.removeprefix('non : '))
    return dict(m.split('=', 1) for m in r.split()[1:])
def etat():
    try: return demande('etat', 5)
    except (OSError, Rate, ValueError): return {}
def page():
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(f'http://{ip}/etat', timeout=8) as r: return r.read().decode('utf-8', 'replace')
    except (OSError, ValueError, http.client.HTTPException): return ''
def attendre(quoi, test, delai, rappel, apres=20):
    """L'état de l'écran, une fois que test(état) est vrai"""
    debut, dit = time.time(), False
    while time.time() - debut < delai * max(VITE, .5):
        e = etat()
        if e and test(e): return e
        if not dit and time.time() - debut > apres * VITE: dit = True; dire('>>> ' + rappel)
        time.sleep(2 * VITE)
    raise Rate(quoi)

# ── Une mesure ──
def recois():
    """Tower envoie sans s'arrêter ; l'écran compte ce qui arrive"""
    s = ouvre()
    try:
        s.sendall(f'recois {DUREE}\n'.encode()); s.setblocking(False)
        r, fin = b'', time.time() + DUREE / 1000 + 12
        while b'\n' not in r:
            if time.time() > fin: raise Rate("l'écran n'a pas fini de compter")
            lire, ecrire, _ = select.select([s], [s], [], 1)
            if lire:
                x = s.recv(1000)
                if not x: raise OSError('coupé')
                r += x
            elif ecrire:
                try: s.send(BLOC)
                except BlockingIOError: pass
        i = s.getsockopt(socket.IPPROTO_TCP, socket.TCP_INFO, 256)
    finally:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0)); s.close()      # ce qui restait à envoyer est oublié
    r = r.decode('utf-8', 'replace').strip()
    if not r.startswith('ok'): raise Rate(r.removeprefix('non : '))
    d = dict(m.split('=', 1) for m in r.split()[1:])
    envoyes, renvoyes = (struct.unpack_from('=I', i, a)[0] if len(i) >= a + 4 else 0 for a in (156, 100))
    return {'debit': int(d['octets']) * 8 / int(d['ms']) / 1000, 'renvoyes': 100 * renvoyes / envoyes if envoyes else 0, 'rtt': struct.unpack_from('=I', i, 68)[0] / 1000,
            'usb': int(d['usb']) * 8 / int(d['ms']), 'radio': int(d['radio']) * 8 / int(d['ms']),      # kbit/s donnés à la clé, et ceux qu'elle émet
            'silence': int(d['silence']), 'interne': int(d['interne']), 'coeurs': d['coeurs'].replace(',', ' et '), 'son': int(d['son'])}
def envoie():
    """L'autre sens : Mbit/s reçus par Tower"""
    with ouvre() as s:
        s.sendall(f'envoie {max(1000, DUREE // 2) + 1000}\n'.encode()); s.settimeout(8)
        debut = octets = 0
        while x := s.recv(262144):
            t = time.time()
            debut = debut or t
            if t - debut > 1: octets += len(x)
        return octets * 8e-6 / (t - debut - 1) if debut and t - debut > 1.2 else 0

# ── Les essais : ce qui est mesuré, et ce qui est demandé à l'écran pour cela ──
SANS, AVEC, MUET, FABRIQUE = 'sans le son', 'avec le son', 'tout sauf la radio', 'son fabriqué seul'
FAIBLE, LOIN, LEGER, TOUT = 'clé moins forte', 'loin du canal', 'loin, allégé', 'les trois'
DBM, NORMAUX = -20, '0 0 0 0'
# bitpool (35 : 229 kbit/s au lieu de 328), Mbit/s, MHz d'écart autour du canal du Wi-Fi, dBm de la clé ; 0 : comme d'habitude
AIR = {FAIBLE: f'0 0 0 {DBM}', LOIN: '0 0 11 0', LEGER: '35 0 11 0', TOUT: f'35 0 11 {DBM}'}
DIT = {FAIBLE: 'la clé émet moins fort', LOIN: 'la clé évite le canal du Wi-Fi', LEGER: 'la clé évite le canal du Wi-Fi et le son est allégé',
       TOUT: 'la clé émet moins fort, évite le canal du Wi-Fi, et le son est allégé'}
faits, liens = [], []           # (essai, mesures) ; ce que la clé dit de sa radio
def enceinte(delai=180):
    """Même sans le son, elle doit être là : l'appeler occupe la radio de la clé"""
    if etat().get('enceinte') == '1': return
    attendre("l'enceinte n'est pas revenue", lambda e: e['enceinte'] == '1', delai, "J'attends l'enceinte : allume-la, ou touche-la dans « Enceinte et manettes ». Si rien ne vient, coupe le courant de l'écran 10 secondes.")
    time.sleep(5 * VITE)
def lien():
    """dBm et canaux, None pour ce que la clé ne dit pas"""
    d = {k: None if v == '999' else int(v) for k, v in demande('lien').items()}
    liens.append(d)
    return d
def encore_faible(d): return d['depart'] is not None and d['depart'] <= DBM + 3
def rappelle():
    """L'enceinte raccrochée puis revenue, quitte à demander de l'aide"""
    try: demande('rappelle')
    except Rate: enceinte()
    time.sleep(4 * VITE)
def regle(commande):
    """La force d'une clé vaut pour la liaison suivante : si celle-ci n'a pas suivi, l'enceinte est raccrochée puis rappelée"""
    demande('air ' + commande)
    time.sleep(1.5 * VITE)
    force, l = int(commande.split()[3]), lien()
    if l['maxi'] is None: return                           # elle ne se laisse pas régler
    p = l['puissance']
    if p is None or (p > force + 3 if force else p < min(l['depart'], 0) - 3): rappelle(); l = lien()
    if force: dire(f"La clé émet maintenant à {l['puissance']} dBm." if l['puissance'] is not None else f"La clé a accepté {l['maxi']} dBm au plus.")
def essayer(nom):
    enceinte()
    demande('muet 0' if nom not in (MUET, FABRIQUE) else 'muet 1' if nom == MUET else 'muet 2')
    demande('son 0' if nom == SANS else 'son 1')           # tout de suite prêt s'il joue déjà
    time.sleep(1.5 * VITE)
    m = recois()
    if nom in (SANS, AVEC) and not any(f[0] == nom for f in faits): m['montant'] = envoie()
    son = max([x['radio'] for n, x in faits if n == AVEC], default=0)
    m['faux'] = 'le son jouait encore' if nom == SANS and m['son'] > 10 else 'le son s’est interrompu' if nom != SANS and m['son'] < 90 else \
                'la radio n’était pas muette' if nom in (MUET, FABRIQUE) and m['radio'] > 20 else 'l’USB travaillait moins' if nom == MUET and m['usb'] < .5 * son else ''
    return m
def serie(*noms):
    for nom in noms:
        for fois in range(2):
            try:
                m = essayer(nom)
                if fois or not m['faux']: break
                dire(f"{nom} : {m['faux']}. Je recommence.")
            except (OSError, Rate, KeyError, ValueError) as x:
                if fois: raise Rate(f'{nom} : {x}')
                dire(f'{nom} : {x}. Je recommence.')
            time.sleep(5 * VITE)
        faits.append((nom, m))
        dire(f"{nom} : {fr(m['debit'])} Mbit/s   (USB {m['usb']:.0f} kbit/s, radio de la clé {m['radio']:.0f})")

# ── Le résultat ──
def debits(nom): return [m['debit'] for n, m in faits if n == nom and not m['faux']]
def moyenne(nom):
    d = debits(nom)
    return sum(d) / len(d) if d else 0
def freine(): return moyenne(AVEC) < .88 * moyenne(SANS)
def usb(nom):
    u = [m['usb'] for n, m in faits if n == nom and not m['faux']]
    return sum(u) / len(u) if u else 0
def travail(): return min(1, usb(MUET) / max(usb(AVEC), 1))
def part(nom):
    """De la perte due au son, ce qui reste quand la radio se tait : 0, elle est seule en cause ; 1, elle n'y est pour rien"""
    s, a = moyenne(SANS), moyenne(AVEC)
    if not moyenne(nom): return None
    return min(1, max(0, (s - moyenne(nom)) / (s - a) / (travail() if nom == MUET else 1)))     # un USB qui travaille à moitié ne montre que la moitié de sa part
def remede():
    """Ce qui bat à chaque fois le meilleur de « avec le son », le plus simple d'abord quand deux se valent"""
    bons = [n for n in AIR if debits(n) and min(debits(n)) > 1.1 * max(debits(AVEC), default=0)]
    mieux = max(map(moyenne, bons), default=0)
    return next((n for n in bons if moyenne(n) > .95 * mieux), None)
def tableau():
    yield 'Essai               Mbit/s  USB vers la clé  émis par la clé  renvoyés  silence  trajet   cœurs %   interne  vers Tower'
    for n, m in faits:
        yield f"{n:<20}{fr(m['debit']):>6}{m['usb']:>10.0f} kbit/s{m['radio']:>10.0f} kbit/s{fr(m['renvoyes'], 2):>8} %{m['silence']:>6} ms{m['rtt']:>5.0f} ms{m['coeurs']:>11}{m['interne']:>6} Kio" + \
              (f"{fr(m['montant']):>9}" if 'montant' in m else '') + (f"   ({m['faux']})" if m['faux'] else '')
    for d in liens: yield 'La clé dit : ' + ', '.join(f'{nom} {"?" if d.get(k) is None else d[k]}{unite}' for k, nom, unite in (
        ('puissance', 'elle émet à', ' dBm'), ('maxi', 'au plus', ' dBm'), ('canaux', 'sur', ' canaux'), ('qualite', 'qualité', ' sur 255'), ('rssi', 'écart de réception', ' dB')))
def conclure():
    s, a = moyenne(SANS), moyenne(AVEC)
    if not (s and a): return 'pas assez de mesures pour conclure.'
    dit = [f"{fr(s)} Mbit/s sans le son, {fr(a)} avec."]
    if not freine(): return ' '.join(dit + ['Avec cette clé, le son ne freine presque pas le Wi-Fi.'])
    p = part(MUET)
    if p is None: return ' '.join(dit + ["L'essai sans la radio n'a pas pu se faire."])
    dit.append(f"Avec tout le travail du son et de l'USB{'' if travail() > .9 else f' ({100 * travail():.0f} % de ses octets)'}, mais la radio de la clé muette : {fr(moyenne(MUET))}.")
    if p < .25: dit.append("L'USB et le programme ne sont donc pas en cause : c'est l'émission radio de la clé qui freine le Wi-Fi.")
    else:
        dit.append("Le programme de l'écran est donc en cause" + (', pas la radio.' if p > .75 else f' pour {100 * p:.0f} % de la perte, la radio pour le reste.'))
        q = part(FABRIQUE)
        if q is not None: dit.append(f"Sans faire travailler l'USB, {fr(moyenne(FABRIQUE))} : " + ("c'est donc le travail de l'USB." if q < p / 2 else "fabriquer le son suffit à freiner, l'USB n'y est pour presque rien."))
    if any(debits(n) for n in AIR):
        r = remede()
        dit.append(f"Remède trouvé : {DIT[r]}. Avec le son, le Wi-Fi passe alors de {fr(a)} à {fr(moyenne(r))}." if r else "Aucun des réglages essayés sur cette clé n'aide vraiment.")
    return ' '.join(dit)

e = etat()
if not e:
    p = page()
    if not p.startswith('PortallOS '): sys.exit(f"L'écran {ip} ne répond pas comme PortallOS : vérifie qu'il est allumé, sur PortallOS et relié au Wi-Fi. Rien n'est lancé.")
    if 'jeu : ouvert' in p: sys.exit("PortallRetro est ouvert sur l'écran : quitte-le (quatre doigts, puis « Quitter »), puis relance la même commande.")
    sys.exit("Sur l'écran, ouvre « Réglages » et active « Mesures pendant le jeu », puis relance la même commande.")
if 'choix' not in e: sys.exit(f"Cet écran a PortallOS {e.get('version')} : la mesure demande la version 0.1.4. Rien n'est lancé.")
if NORMAL:
    demande('choisi ' + NORMAUX); time.sleep(VITE)
    d = lien()
    if encore_faible(d): print("C'est noté. La clé garde sa force réduite tant qu'elle a du courant : débranche-la de l'écran, puis remets-la.")
    else:
        try: demande('rappelle')                 # sa force vaut pour la liaison suivante
        except (OSError, Rate): pass
        print('La clé Bluetooth est à nouveau réglée comme au début.')
    sys.exit(0)
dire(f"PortallOS {e['version']} répond : Wi-Fi sur le canal {e['canal']}, {e['dbm']} dBm ; clé {e['cle']}.")
code, fin = 1, ''
try:
    dire("Trois minutes, sans toucher à l'écran. L'enceinte reste muette : elle reçoit du silence, qui prend autant de place que de la musique.")
    enceinte()
    if e['choix'] != '0,0,0,0': regle(NORMAUX)
    if encore_faible(lien()): raise Rate("la clé émet encore moins fort que d'habitude. Débranche-la de l'écran, remets-la, attends l'enceinte, puis relance la même commande")
    dire("D'abord : est-ce le programme et l'USB, ou la radio de la clé ?")
    serie(SANS, AVEC, MUET, AVEC, MUET, SANS)
    if freine() and (part(MUET) or 0) >= .25: serie(FABRIQUE, FABRIQUE)
    if freine() and (part(MUET) or 0) <= .75:
        forte = liens[-1]['maxi'] is not None
        dire('Ensuite : une radio plus discrète.' + ('' if forte else ' Cette clé ne laisse pas régler sa force : j’essaie le reste.'))
        for _ in range(2):
            for nom in (FAIBLE, TOUT) if forte else (LOIN, LEGER):
                regle(AIR[nom]); serie(nom)
        regle(NORMAUX); serie(AVEC)
    code = 0
except KeyboardInterrupt: fin = 'Arrêt demandé.'
except (Rate, OSError) as x: fin = f'Arrêt : {x}.'
finally:
    try: demande('fin')
    except (OSError, Rate): pass
print('\n--- Résultat (à copier en entier)', f"PortallOS {e['version']}, canal {e['canal']}, {e['dbm']} dBm, clé {e['cle']}, réglage gardé {e['choix']}", *tableau(), *([fin] if fin else []), sep='\n')
print('CONCLUSION :', conclure(), flush=True)
r = remede() if not code else None
if r:
    print(f'\n>>> Garder ce réglage sur l\'écran ({DIT[r]}) ? Tape 1 et Entrée pour le garder, 0 et Entrée pour ne rien changer.', flush=True)
    for ligne in sys.stdin:                      # une ligne vide, comme un copier-coller en laisse une, ne compte pas
        if ligne.strip() == '0': break
        if ligne.strip() == '1':
            try:
                demande('choisi ' + AIR[r]); demande('rappelle')
                print("C'est gardé, même après un redémarrage. Lance un jeu et écoute : si le son coupe, la même commande suivie du mot normal remet tout comme avant.", flush=True)
                sys.exit(0)
            except (OSError, Rate) as x: sys.exit(f"L'écran n'a pas répondu : {x}.")
print("L'écran a repris ses réglages (ou les reprend tout seul dans une minute).")
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/debit.py"
# Ctrl+C : la mesure s'arrête et donne ce qu'elle sait, ce script l'attend
trap : INT
docker run --rm -i --network host -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/debit.py "$ip" ${2:+normal} 2>&1
