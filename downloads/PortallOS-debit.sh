#!/bin/bash
# PortallOS • le son Bluetooth freine-t-il le Wi-Fi de l'écran, et par quoi : la bande qu'ils partagent, ou le programme ? Sans jeu, quatre à cinq minutes.
# Le même son est envoyé de plusieurs façons : le programme fait le même travail, seule la radio de la clé change.
# Il faut PortallOS 0.1.2 ou plus récent, sur son accueil, « Mesures pendant le jeu » activé dans ses réglages, et l'enceinte connectée.
# À la fin, l'écran redémarre deux fois tout seul, pour essayer l'ancien réglage du Wi-Fi puis reprendre le bon. Rien n'est gardé ni effacé, ni sur
# Tower ni sur l'écran. L'outil reste dans /tmp/portallos-outils, que le redémarrage de Tower vide.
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
DUREE = max(1000, int(7000 * VITE))         # ms par mesure, après une première seconde qui ne compte pas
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
# Les quatre premiers sont le même son, au même poids : seule la radio de la clé change. « Moins vite » (2 Mbit/s au lieu de 3), elle émet moitié
# plus longtemps ; « loin » et « très loin », elle évite 11 puis 25 MHz de chaque côté du canal du Wi-Fi.
VITE3, LENT2, LOIN, TRES = 'son émis plus vite', 'son émis moins vite', 'son loin du canal du Wi-Fi', 'son très loin du canal'
LEGER, PEU = 'son très loin, et allégé', '64 Kio en route au plus'
AIR = {AVEC: '0 0 0', VITE3: '0 3 0', LENT2: '0 2 0', LOIN: '0 0 11', TRES: '0 0 25', LEGER: '35 0 25', PEU: '0 0 0'}
def essai(reglage, nom): return reglage, nom, ['son 0' if nom == SANS else f'air {AIR[nom]}'], 64 if nom == PEU else 0
# Aller puis retour : ce que le voisinage change en route compte autant pour chacun.
ESSAIS = [essai(BON, n) for n in (SANS, AVEC, VITE3, LENT2, LOIN, TRES, LEGER, PEU, TRES, LOIN, LENT2, VITE3, AVEC, SANS)] + \
         [essai(ANCIEN, n) for n in (SANS, AVEC, AVEC, SANS)]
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
def debits(reglage, nom): return [m['debit'] for r, n, m in faits if (r, n) == (reglage, nom) and not m['coupe']]
def moyenne(reglage, nom):
    d = debits(reglage, nom)
    return sum(d) / len(d) if d else 0
def net(haut, bas):
    """« haut » fait-il mieux que « bas » à chaque fois, et d'au moins 12 % ?"""
    h, b = debits(BON, haut), debits(BON, bas)
    return bool(h and b) and min(h) > max(b) and moyenne(BON, haut) > 1.12 * moyenne(BON, bas)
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
    v = moyenne(BON, AVEC)
    chiffres = f"{fr(moyenne(BON, SANS))} Mbit/s sans le son, {fr(v)} avec, soit {max(b, 0):.0f} % de perte."
    vieux = f" Avec l'ancien réglage du sdkconfig : {fr(moyenne(ANCIEN, SANS))} et {fr(moyenne(ANCIEN, AVEC))}, soit {max(a, 0):.0f} %." if a is not None else ''
    if b < 20:
        reglage = a is not None and a >= 20 and a - b >= 10
        return f"{'c’était bien le réglage du sdkconfig' if reglage else 'le son ne freine presque pas le Wi-Fi lui-même'} : {chiffres}{vieux} Ce qui manque encore dans un jeu vient d'ailleurs."
    ailleurs = max((LOIN, TRES), key=lambda n: moyenne(BON, n))
    lent, rapide = sorted((VITE3, LENT2), key=lambda n: moyenne(BON, n))
    if net(ailleurs, AVEC): radio = f"La bande compte : le même son, envoyé loin du canal du Wi-Fi, laisse passer {fr(moyenne(BON, ailleurs))} Mbit/s."
    elif net(rapide, lent): radio = f"La radio compte : à travail égal pour l'écran, {fr(moyenne(BON, rapide))} Mbit/s, mais {fr(moyenne(BON, lent))} quand la clé émet plus longtemps."
    elif all(debits(BON, n) for n in (VITE3, LENT2, LOIN, TRES)): radio = "Changer la radio du son (vitesse, canaux) n'y change presque rien : la cause est plutôt dans le programme de l'écran que dans la bande."
    else: radio = "Les essais de la radio ne sont pas complets."
    mieux = max((VITE3, LENT2, LOIN, TRES, LEGER, PEU), key=lambda n: moyenne(BON, n))
    remede = f" Le mieux : « {mieux} », {fr(moyenne(BON, mieux))} Mbit/s." if moyenne(BON, mieux) > 1.12 * v else ''
    return f"le son freine le Wi-Fi : {chiffres} {radio}{remede}{vieux}"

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
    dire("C'est parti pour quatre à cinq minutes. Ne touche pas à l'écran. L'enceinte reste muette : elle reçoit du silence, qui prend autant de place que de la musique.")
    for reglage, nom, commandes, tampon in ESSAIS:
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
try:
    with open(os.path.join(os.path.dirname(sys.argv[0]), 'partie.txt'), encoding='utf-8') as f: partie = f.read().splitlines()
except OSError: partie = []
print('\n--- Résultat (à copier en entier)', f"PortallOS {e['version']}, canal {e['canal']}, {e['dbm']} dBm, clé {e['cle']}, Tower en {tcp}" if e else '', *tableau(), *([fin] if fin else []), *(['La dernière partie vue de Tower (heure UTC) : images, qualité, poids et arrivée de chacune'] + partie if partie else []), sep='\n')
print('CONCLUSION :', conclure(), flush=True)
print("L'écran a repris ses réglages (ou les reprend tout seul dans une minute).")
sys.exit(code)
PY
# Ce que Tower a noté de la dernière partie, toutes les 5 secondes : sans lui, le débit d'un jeu ne dit pas si c'est le Wi-Fi ou l'image qui a changé.
docker logs -t --since 12h PortallRetro 2>&1 | awk '
  / En jeu • /{ heure = substr($1, 12, 8); images = $5; q = $8; kio = $10 }
  / P4 • réception /{ if (kio > 0 && $5 > 0) printf "  %s  %5.1f images/s  %-4s %6.1f Kio en %5.1f ms, soit %4.1f Mbit/s\n", heure, images, q, kio, $5, kio * 8.192 / $5; kio = 0 }' | tail -40 > "$W/partie.txt"
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/debit.py" "$W/partie.txt"
# Ctrl+C : la mesure s'arrête et donne ce qu'elle sait, ce script l'attend
trap : INT
docker run --rm -i --network host -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/debit.py "$ip" </dev/null 2>&1
