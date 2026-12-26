#!/bin/bash
# PortallOS • mesure du débit Wi-Fi de l'écran, sans et avec le son Bluetooth, sans jeu. Quatre minutes environ.
# Il faut PortallOS 0.1.2 ou plus récent, sur son accueil, « Mesures pendant le jeu » activé dans ses réglages, et l'enceinte connectée.
# L'écran redémarre deux fois tout seul, pour essayer l'ancien réglage du Wi-Fi puis reprendre le bon. Rien n'est gardé ni effacé, ni sur Tower
# ni sur l'écran. L'outil reste dans /tmp/portallos-outils, que le redémarrage de Tower vide.
# bash PortallOS-debit.sh ADRESSE_IP_DE_L_ECRAN
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DE_L_ECRAN"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=${PG_DOSSIER:-/tmp/portallos-outils}; mkdir -p "$W" || exit 1
cat > "$W/debit.py" <<'PY'
# Lancé par PortallOS-debit.sh dans l'image de PortallRetro.
import http.client, os, re, select, socket, struct, sys, time, urllib.request

ip, PORT = sys.argv[1], int(os.getenv('PG_BANC', '5030'))
VITE = float(os.getenv('PG_VITE', '1'))     # essais à blanc seulement
DUREE = max(1000, int(8000 * VITE))         # ms par mesure, après une première seconde qui ne compte pas
BLOC = os.urandom(65536)
class Rate(Exception): pass
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)
def fr(x, n=1): return f'{x:.{n}f}'.replace('.', ',')

# ── Ce que l'écran répond : une ligne par connexion ──
def ouvre(tampon=0):
    s = socket.socket()
    try:
        if tampon: s.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, tampon * 1024)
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
def recois(tampon):
    """Tower envoie sans s'arrêter ; l'écran compte ce qui arrive"""
    s = ouvre(tampon)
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

# ── Les essais : réglage du C6 (tampons fixes, tampons prêtés, fenêtre), nom, ce qui change, Kio en route au plus ──
BON, ANCIEN = (16, 64, 32), (16, 64, 64)
SANS, AVEC = 'sans le son', 'avec le son'
def essais(garde):
    """garde : 1 si l'écran fait déjà attendre ce que le C6 n'a pas la place de prendre, 0 s'il le jette"""
    return [
    (BON, SANS, ['son 0'], 0), (BON, AVEC, [], 0),
    (BON, 'son loin du canal du Wi-Fi', ['air 0 0 11'], 0),
    (BON, 'son loin du canal, et allégé', ['air 35 0 11'], 0),
    (BON, "Wi-Fi de l'écran moins fort", ['air 0 0 0', 'dbm 11'], 0),
    (BON, 'envois jetés' if garde else 'envois gardés', ['dbm 20', f'garde {1 - garde}'], 0),
    (BON, '64 Kio en route au plus', [f'garde {garde}'], 64),
    (BON, AVEC, [], 0), (BON, SANS, ['son 0'], 0),
    (ANCIEN, SANS, ['son 0'], 0), (ANCIEN, AVEC, [], 0), (ANCIEN, AVEC, [], 0), (ANCIEN, SANS, ['son 0'], 0),
]
faits = []                      # (réglage, nom, mesures)
def regler(voulu):
    """Le C6 prend ses tampons au démarrage du Wi-Fi : l'écran redémarre"""
    if etat().get('reception') == ','.join(map(str, voulu)): return
    dire(f"L'écran redémarre pour essayer la fenêtre {voulu[2]}{', celle des versions 0.1.0 et 0.1.1' if voulu == ANCIEN else ''}. Ne touche à rien.")
    demande('wifi %d %d %d' % voulu)
    time.sleep(3 * VITE)
    attendre("l'écran n'a pas pris ce réglage", lambda e: e['reception'] == ','.join(map(str, voulu)), 90, "L'écran ne répond pas encore. S'il est figé, coupe son courant 10 secondes.", 45)
def enceinte(): attendre("l'enceinte ne revient pas", lambda e: e['enceinte'] == '1', 120, "J'attends l'enceinte : allume-la, ou touche-la dans « Enceinte et manettes ».")
def essayer(reglage, nom, commandes, tampon):
    regler(reglage)
    if nom != SANS: enceinte(); demande('son 1')           # tout de suite prêt s'il joue déjà
    for c in commandes: demande(c)
    time.sleep(1.5 * VITE)
    avant = etat()
    m = recois(tampon)
    apres = etat()
    m['jetes'] = int(apres.get('jetes', 0)) - int(avant.get('jetes', 0))
    if tampon == 0 and nom in (SANS, AVEC) and not any(f[:2] == (reglage, nom) for f in faits): m['montant'] = envoie()
    m['coupe'] = nom != SANS and m['son'] < 90
    return m

# ── Le résultat ──
def moyenne(reglage, nom):
    d = [m['debit'] for r, n, m in faits if (r, n) == (reglage, nom) and not m['coupe']]
    return sum(d) / len(d) if d else 0
def perte(reglage):
    s = moyenne(reglage, SANS)
    return 100 * (1 - moyenne(reglage, AVEC) / s) if s and moyenne(reglage, AVEC) else None
def tableau():
    yield 'Fenêtre  Essai                           Mbit/s  renvoyés  silence  trajet   cœurs %   interne   jetés  vers Tower'
    for r, n, m in faits:
        yield f"{r[2]:>5}    {n:<30}{fr(m['debit']):>7}{fr(m['renvoyes'], 2):>8} %{m['silence']:>6} ms{m['rtt']:>5.0f} ms{m['coeurs']:>11}{m['interne']:>6} Kio{m['jetes']:>7}" + \
              (f"{fr(m['montant']):>9}" if 'montant' in m else '') + ('   (le son s\'est interrompu)' if m['coupe'] else '')
def conclure():
    b, a = perte(BON), perte(ANCIEN)
    if b is None: return "pas assez de mesures pour conclure."
    s, v = moyenne(BON, SANS), moyenne(BON, AVEC)
    chiffres = f"fenêtre 32 : {fr(s)} Mbit/s sans le son, {fr(v)} avec, soit {max(b, 0):.0f} % de perte"
    if a is not None: chiffres += f" ; fenêtre 64 : {fr(moyenne(ANCIEN, SANS))} et {fr(moyenne(ANCIEN, AVEC))}, soit {max(a, 0):.0f} %"
    autres = sorted(((m['debit'], n) for r, n, m in faits if r == BON and n not in (SANS, AVEC) and not m['coupe']), reverse=True)
    remede = f" Le meilleur des autres essais : « {autres[0][1]} », {fr(autres[0][0])} Mbit/s." if autres and autres[0][0] > 1.12 * v else " Aucun des autres essais ne fait mieux." if autres else ''
    ecart = a - b if a is not None else 0
    if b < 20:
        if a is None: return f"avec le nouveau réglage, le son ne freine presque plus le Wi-Fi ({chiffres}). L'ancien n'a pas été mesuré."
        if a >= 20 and ecart >= 10: return f"c'était bien le réglage du sdkconfig ({chiffres})."
        return f"le son ne freine presque pas le Wi-Fi ici, ni avec l'ancien réglage ni avec le nouveau ({chiffres}). La perte dans les jeux vient d'autre chose."
    if ecart >= 10: return f"le réglage du sdkconfig y était pour une partie, mais pas pour tout ({chiffres})." + remede
    return ("l'ancien réglage n'a pas été mesuré" if a is None else "le réglage du sdkconfig n'explique pas la perte") + f" ({chiffres})." + remede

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
    e = attendre("aucune enceinte connectée", lambda e: e['enceinte'] == '1', 180, "Connecte ton enceinte à l'écran (« Enceinte et manettes »). J'attends.", 0)
    dire("C'est parti pour quatre minutes environ. Ne touche pas à l'écran. L'enceinte reste muette : elle reçoit du silence, qui prend autant de place que de la musique.")
    for reglage, nom, commandes, tampon in essais(int(e.get('garde', 0))):
        for fois in range(2):
            try:
                m = essayer(reglage, nom, commandes, tampon)
                if fois or not m['coupe']: break
                dire(f"{nom} : le son s'est interrompu. Je recommence.")
            except (OSError, Rate, KeyError, ValueError) as x:
                if fois: raise Rate(f'{nom} : {x}')
                dire(f'{nom} : {x}. Je recommence.')
            time.sleep(5 * VITE)
        faits.append((reglage, nom, m))
        dire(f"Fenêtre {reglage[2]} • {nom} : {fr(m['debit'])} Mbit/s")
    code = 0
except KeyboardInterrupt: fin = 'Arrêt demandé.'
except Rate as x: fin = f'Arrêt : {x}.'
finally:
    try: demande('fin')
    except (OSError, Rate): pass
try:
    with open('/proc/sys/net/ipv4/tcp_congestion_control') as f, open('/proc/sys/net/ipv4/tcp_available_congestion_control') as g: tcp = f'{f.read().strip()} (possibles : {g.read().strip()})'
except OSError: tcp = '?'
print('\n--- Résultat (à copier en entier)', f"PortallOS {e['version']}, canal {e['canal']}, {e['dbm']} dBm, clé {e['cle']}, Tower en {tcp}" if e else '', *tableau(), *([fin] if fin else []), sep='\n')
print('CONCLUSION :', conclure(), flush=True)
print("L'écran a repris ses réglages (ou les reprend tout seul dans une minute).")
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/debit.py"
# Ctrl+C : la mesure s'arrête et donne ce qu'elle sait, ce script l'attend
trap : INT
docker run --rm -i --network host -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/debit.py "$ip" </dev/null 2>&1
