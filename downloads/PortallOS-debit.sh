#!/bin/bash
# PortallOS • le son Bluetooth freine-t-il le Wi-Fi de l'écran, et est-ce la faute de la radio de la clé ? Sans jeu, trois minutes environ.
# La même clé envoie le même son, d'abord branchée contre l'écran, puis au bout d'une rallonge USB : le programme de l'écran fait le même
# travail, seule la distance change. Sans rallonge, la première moitié suffit à mesurer la perte.
# Il faut PortallOS 0.1.2 ou plus récent, sur son accueil, « Mesures pendant le jeu » activé dans ses réglages, et l'enceinte connectée.
# Rien n'est gardé ni effacé, ni sur Tower ni sur l'écran. L'outil reste dans /tmp/portallos-outils, que le redémarrage de Tower vide.
# bash PortallOS-debit.sh ADRESSE_IP_DE_L_ECRAN
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DE_L_ECRAN"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=${PG_DOSSIER:-/tmp/portallos-outils}; mkdir -p "$W" || exit 1
cat > "$W/debit.py" <<'PY'
# Lancé par PortallOS-debit.sh dans l'image de PortallRetro.
import http.client, os, re, select, socket, struct, sys, threading, time, urllib.request

ip, PORT = sys.argv[1], int(os.getenv('PG_BANC', '5030'))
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
def demande(ligne, delai=20):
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
SANS, AVEC, LEGER = 'sans le son', 'avec le son', 'son allégé'
CONTRE, LOIN = "contre l'écran", 'au bout de la rallonge'
# Allégé : 229 kbit/s au lieu de 328, donc moins à émettre pour la même musique.
ESSAIS = {CONTRE: [(SANS, 'son 0'), (AVEC, 'air 0 0 0'), (AVEC, 'air 0 0 0'), (LEGER, 'air 35 0 0'), (LEGER, 'air 35 0 0'), (SANS, 'son 0')],
          LOIN: [(AVEC, 'air 0 0 0'), (AVEC, 'air 0 0 0'), (SANS, 'son 0')]}
faits = []                      # (où est la clé, essai, mesures)
def enceinte(delai=180):
    """Même sans le son, elle doit être là : l'appeler occupe la radio de la clé"""
    if etat().get('enceinte') == '1': return
    attendre("l'enceinte n'est pas revenue", lambda e: e['enceinte'] == '1', delai, "J'attends l'enceinte : allume-la, ou touche-la dans « Enceinte et manettes ». Si rien ne vient, coupe le courant de l'écran 10 secondes.")
    time.sleep(5 * VITE)
def essayer(ou, nom, commande):
    enceinte()
    if nom != SANS: demande('son 1')           # tout de suite prêt s'il joue déjà
    demande(commande)
    time.sleep(1.5 * VITE)
    m = recois()
    if nom != LEGER and not any(f[:2] == (ou, nom) for f in faits): m['montant'] = envoie()
    m['faux'] = m['son'] > 10 if nom == SANS else m['son'] < 90
    return m
def serie(ou):
    for nom, commande in ESSAIS[ou]:
        for fois in range(2):
            try:
                m = essayer(ou, nom, commande)
                if fois or not m['faux']: break
                dire(f"{nom} : le son {'jouait encore' if nom == SANS else 's’est interrompu'}. Je recommence.")
            except (OSError, Rate, KeyError, ValueError) as x:
                if fois: raise Rate(f'{nom} : {x}')
                dire(f'{nom} : {x}. Je recommence.')
            time.sleep(5 * VITE)
        faits.append((ou, nom, m))
        dire(f"Clé {ou} • {nom} : {fr(m['debit'])} Mbit/s")
def rallonge():
    """La clé est-elle maintenant au bout d'une rallonge ? L'écran doit l'avoir vue partir. Une ligne vide, comme un copier-coller en laisse une, ne compte pas"""
    partie, assez = threading.Event(), threading.Event()
    def guette():
        while not assez.wait(VITE):
            if etat().get('prete') != '1': partie.set()
    threading.Thread(target=guette, daemon=True).start()
    try:
        dire(">>> Branche maintenant la clé au bout de ta rallonge USB, le plus loin possible de l'écran. Puis tape 1 et Entrée. (Pas de rallonge : tape 0 et Entrée.)")
        for ligne in sys.stdin:
            if ligne.strip() == '0': return False
            if ligne.strip() == '1':
                if partie.is_set(): return True
                dire(">>> L'écran n'a pas vu la clé se débrancher. Mets-la au bout de la rallonge, puis tape 1 et Entrée. (Pas de rallonge : 0 et Entrée.)")
        return False
    finally: assez.set()

# ── Le résultat ──
def debits(ou, nom): return [m['debit'] for o, n, m in faits if (o, n) == (ou, nom) and not m['faux']]
def moyenne(ou, nom):
    d = debits(ou, nom)
    return sum(d) / len(d) if d else 0
def tableau():
    yield 'Clé                     Essai          Mbit/s  renvoyés  silence  trajet   cœurs %   interne  vers Tower'
    for o, n, m in faits:
        yield f"{o:<24}{n:<13}{fr(m['debit']):>7}{fr(m['renvoyes'], 2):>8} %{m['silence']:>6} ms{m['rtt']:>5.0f} ms{m['coeurs']:>11}{m['interne']:>6} Kio" + \
              (f"{fr(m['montant']):>9}" if 'montant' in m else '') + (f"   (le son {'jouait encore' if n == SANS else 's’est interrompu'})" if m['faux'] else '')
def conclure():
    s, a, l = moyenne(CONTRE, SANS), moyenne(CONTRE, AVEC), moyenne(CONTRE, LEGER)
    if not (s and a): return 'pas assez de mesures pour conclure.'
    def perte(sans, avec): return f'{max(0, 100 * (1 - avec / sans)):.0f} % de perte'
    dit = [f"clé contre l'écran, {fr(s)} Mbit/s sans le son et {fr(a)} avec : {perte(s, a)}."]
    if l > 1.08 * a: dit.append(f'Un son allégé laisse passer {fr(l)}.')
    loin = debits(LOIN, AVEC)
    if not loin: return ' '.join(dit + ["L'essai avec la clé au bout d'une rallonge n'a pas été fait."])
    b = moyenne(LOIN, AVEC)
    dit.append(f"Au bout de la rallonge, {fr(b)} avec le son : {perte(moyenne(LOIN, SANS) or s, b)}.")
    if a > .88 * s: dit.append('Avec cette clé, le son ne freine presque pas le Wi-Fi.')
    elif min(loin) > max(debits(CONTRE, AVEC)) and b > 1.12 * a: dit.append("Même programme et même son : c'est donc la radio de la clé qui gêne le Wi-Fi, et l'éloigner est un remède.")
    else: dit.append("L'éloigner n'y change presque rien : la rallonge est trop courte, ou la cause n'est pas la radio de la clé.")
    return ' '.join(dit)

e = etat()
if not e:
    p = page()
    if not p.startswith('PortallOS '): sys.exit(f"L'écran {ip} ne répond pas comme PortallOS : vérifie qu'il est allumé, sur PortallOS et relié au Wi-Fi. Rien n'est lancé.")
    if tuple(map(int, re.findall(r'\d+', p.split(',')[0])[:3])) < (0, 1, 2): sys.exit(f"Cet écran a {p.split(',')[0]} : la mesure demande la version 0.1.2. Rien n'est lancé.")
    if 'jeu : ouvert' in p: sys.exit("PortallRetro est ouvert sur l'écran : quitte-le (quatre doigts, puis « Quitter »), puis relance la même commande.")
    sys.exit("Sur l'écran, ouvre « Réglages » et active « Mesures pendant le jeu », puis relance la même commande.")
dire(f"PortallOS {e['version']} répond : Wi-Fi sur le canal {e['canal']}, {e['dbm']} dBm ; clé {e['cle']}.")
code, fin = 1, ''
try:
    dire("D'abord, la clé branchée directement sur l'écran : une minute, sans toucher à l'écran. L'enceinte reste muette : elle reçoit du silence, qui prend autant de place que de la musique.")
    serie(CONTRE)
    if rallonge():
        dire("J'attends que l'enceinte revienne, puis je mesure pendant une demi-minute.")
        time.sleep(3 * VITE)
        serie(LOIN)
    code = 0
except KeyboardInterrupt: fin = 'Arrêt demandé.'
except Rate as x: fin = f'Arrêt : {x}.'
finally:
    try: demande('fin')
    except (OSError, Rate): pass
print('\n--- Résultat (à copier en entier)', f"PortallOS {e['version']}, canal {e['canal']}, {e['dbm']} dBm, clé {e['cle']}", *tableau(), *([fin] if fin else []), sep='\n')
print('CONCLUSION :', conclure(), flush=True)
print("L'écran a repris ses réglages (ou les reprend tout seul dans une minute).")
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/debit.py"
# Ctrl+C : la mesure s'arrête et donne ce qu'elle sait, ce script l'attend
trap : INT
docker run --rm -i --network host -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/debit.py "$ip" 2>&1
