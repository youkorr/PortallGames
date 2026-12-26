#!/bin/bash
# PortallOS • essai sur la Waveshare 7B. Installe notre launcher à côté de celui de Gil, par la carte SD, comme une mise à jour : Wi-Fi,
# réglages et jeux restent. Puis suit l'essai (clé Bluetooth, enceinte, partie, « Essai du son ») et donne le résultat à copier.
# Rien n'est effacé, ni sur Tower ni sur la carte. Les outils restent dans /tmp/portallos-outils, que le prochain lancement réutilise et que
# le redémarrage de Tower vide. La même commande sert à relire le résultat, ou à remettre PortallOS après un retour au launcher de Gil.
# bash PortallOS-essai.sh ADRESSE_IP_DU_P4
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=${PG_DOSSIER:-/tmp/portallos-outils}; mkdir -p "$W" || exit 1
prendre() {     # fichier, adresse, empreinte
  echo "$3  $W/$1" | sha256sum -c --status 2>/dev/null && return
  curl -fsSL -o "$W/$1" "$2" && echo "$3  $W/$1" | sha256sum -c --status || { echo "$1 : introuvable ou différent, rien n'est lancé."; exit 1; }
}
prendre papp_dev.py https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb
prendre launcher.bin https://raw.githubusercontent.com/youkorr/PortallGames/9fbaf8c10ea2fc0a8aa6635c214ed487798a2849/downloads/PortallOS-0.1.3-waveshare7b.bin bc4252142b6e64b908d069bdf6171a913aa1602b620334b4a3aba28bdb5a8362
cat > "$W/essai.py" <<'PY'
# Lancé par PortallOS-essai.sh dans l'image de PortallRetro. Entrée : le journal de PortallRetro.
import http.client, json, os, re, socket, struct, sys, threading, time, urllib.request
from papp_dev import DevLink, DevLinkError, CRASH, GET, INFO, REBOOT

ip = sys.argv[1]
ICI = os.path.dirname(os.path.abspath(__file__))
VITE = float(os.getenv('PG_VITE', '1'))     # essais à blanc seulement
PANNES = DevLinkError, OSError, ValueError
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

# ── Le serveur : ce qu'il mesure pendant une partie ──
releves, verrou, suite = [], threading.Lock(), [None]
phase = ['', 0.]                # « avec » ou « sans » pendant l'essai du son, et depuis quand
def lire():
    for ligne in sys.stdin:
        m = re.match(r'En jeu • ([\d.]+) ACK/s • Q(\d+) • ([\d.]+) Kio', ligne)
        if m: suite[0] = float(m[1]), int(m[2]), float(m[3]); continue
        m = re.match(r'P4 • réception ([\d.]+)', ligne)
        if m and suite[0]:
            ici = time.time()
            with verrou: releves.append((ici, *suite[0], float(m[1]), phase[0] if ici - phase[1] > 6 * VITE else ''))
            suite[0] = None
threading.Thread(target=lire, daemon=True).start()
def en_jeu():
    with verrou: return bool(releves) and time.time() - releves[-1][0] < 15

# ── PortallOS : ses deux pages ──
ouvre = urllib.request.build_opener(urllib.request.ProxyHandler({}))
def page(nom):
    try:
        with ouvre.open(f'http://{ip}:{os.getenv("PG_WEB", "80")}/{nom}', timeout=8) as r: return r.read().decode('utf-8', 'replace')
    except (OSError, ValueError, http.client.HTTPException): return ''
def etat():
    t = page('etat')
    return t if t.startswith('PortallOS ') else ''

# ── Le launcher de Gil : DevLink ──
dl, info = None, {}
def lier():
    global dl, info
    if dl: dl.close()
    dl = DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'))
    info = dl.json(INFO)
def sur_carte(nom):
    try: d = dl.request(GET, struct.pack('<II', 0, 112) + f'/sd/update/{nom}'.encode() + b'\0', timeout=20)[4:]
    except PANNES: return ''
    return d[48:80].split(b'\0')[0].decode('ascii', 'replace')
def plantage():
    """Le dernier plantage gardé dans la mémoire de l'écran, quel que soit le launcher qui l'a eu"""
    try: d = json.loads(dl.request(CRASH, timeout=10), strict=False).get('coredump')
    except PANNES: return '?'
    if not d: return ''
    return f"tâche {d.get('task')}, " + ', '.join(f'{k} {d.get(k, 0):#x}' for k in ('pc', 'ra', 'mcause', 'mtval')) + '\n  pile : ' + \
        ' '.join(f'{x:x}' for x in d.get('stack', []) if 0x48000000 <= x < 0x48160000 or 0x4ff00000 <= x < 0x4ff20000)[:900]
def installer():
    """Rend l'état de PortallOS une fois qu'il tourne"""
    with open(ICI + '/launcher.bin', 'rb') as f: donnees = f.read()
    version, projet = (donnees[a:a + 32].split(b'\0')[0].decode() for a in (48, 80))
    try: lier()
    except PANNES as e:
        sys.exit("PIN refusé par l'écran : relis-le dans les réglages DevLink du launcher, puis relance la même commande. Rien n'est envoyé." if 'PIN' in str(e) else
                 f"L'écran {ip} ne répond pas : {e}\nIl doit être allumé, sur l'accueil du launcher de Gil, avec DevLink activé. Rien n'est envoyé.")
    if projet != 'launcher_' + info.get('board', '?'):
        sys.exit(f"PortallOS 0.1 est fait pour la Waveshare 7B, et cet écran est « {info.get('board_name') or info.get('board', '?')} ». Rien n'est envoyé.")
    if not info.get('sd'): sys.exit("Le launcher ne voit pas de carte SD : l'installation passe par elle. Rien n'est envoyé.")
    dire(f"Launcher de Gil {info.get('launcher', '?')} sur l'écran. J'installe {version} à côté de lui.")
    fin, dit = time.time() + 600 * VITE, False
    while info.get('app_state') != 'idle':
        if not dit: dit = True; dire(">>> Une application est ouverte : reviens à l'accueil du launcher. J'attends.")
        if time.time() > fin: sys.exit("L'application est toujours ouverte : rien n'est envoyé. Relance la commande depuis l'accueil du launcher.")
        time.sleep(3 * VITE)
        try: lier()
        except PANNES: pass
    avant = plantage()
    dire(f'Envoi sur la carte SD ({len(donnees) / 1e6:.1f} Mo)…')
    try: dl.put(ICI + '/launcher.bin', '/sd/update/launcher.bin')
    except PANNES as e: sys.exit(f"\nEnvoi arrêté : {e}\nLe launcher n'a pas changé. Relance la même commande.")
    try: dl.request(REBOOT)
    except PANNES: pass
    dire(f"L'écran redémarre.\n>>> SUR L'ÉCRAN, à la question « Install launcher {version} from the SD card? », touche « Install ». N'éteins rien ensuite. J'attends.")
    fin, muet, dit, revenu = time.time() + 600 * VITE, time.time(), False, 0
    while time.time() < fin:
        time.sleep(4 * VITE)
        e = etat()
        if e: return e
        try: lier(); muet = time.time()
        except PANNES:
            revenu = 0
            if not dit and time.time() - muet > 90 * VITE:
                dit = True
                dire(">>> Plus de réponse par le Wi-Fi. Si l'écran montre PortallOS avec « Pas de Wi-Fi », touche « Launcher de Gil » ; s'il reste noir ou figé, coupe son courant 10 secondes. Le launcher de Gil revient, et je le verrai.")
            continue
        revenu = 0 if sur_carte('launcher.bin') else revenu + 1       # le launcher renomme le fichier une fois installé
        if revenu >= 3:
            apres = plantage()
            sys.exit(f"--- Résultat (à copier en entier)\nPortallOS a été installé, mais l'écran est revenu au launcher de Gil {info.get('launcher', '?')}.\n" +
                     (f"Plantage de PortallOS : {apres}" if apres and apres != avant else "Aucun plantage enregistré : il a été quitté, ou coupé avant « Garder ».") +
                     "\nPour le remettre, relance la même commande.")
    sys.exit("PortallOS ne répond pas encore. La question « Install » revient à chaque démarrage de l'écran tant que le fichier est sur la carte.\nTouche « Install », puis relance la même commande.")

# ── L'essai : la prochaine chose à faire, d'après ce que l'écran dit de lui-même ──
FAIT = r'avec ([\d.]+) Mbit/s, ([\d.]+) images/s, coeurs (\d+) et (\d+) %\s+sans ([\d.]+) Mbit/s, ([\d.]+) images/s, coeurs (\d+) et (\d+) %'
CLES = {
    'absente': "Branche ta clé Bluetooth dans la prise USB de l'écran : TP-Link, CSR ou Atom Lite.",
    'en': "La clé démarre : quelques secondes.",
    'autre': "Ce n'est pas la clé du démarrage : l'écran redémarre tout seul pour s'en servir. S'il ne le fait pas, touche la carte de l'enceinte, puis « Redémarrer l'écran ».",
    'bloquee': "Le Bluetooth n'a pas fini de démarrer. Clé branchée, touche la carte de l'enceinte, puis « Redémarrer l'écran ». Si cela recommence, essaie une autre clé.",
    'muette': "La clé est branchée mais ne dit rien. Retire-la, compte jusqu'à trois et remets-la.",
    'sans': "Cette carte ESP32 n'a pas le programme de clé Bluetooth, en version 2 ou plus récente.",
    'coupee': "L'écran a planté trois fois de suite et a démarré sans Bluetooth. Touche la carte de l'enceinte, puis « Redémarrer l'écran ».",
}
def suite_de(e):
    if '(pas encore garde)' in e: return "Si l'image est belle et que le toucher répond, touche « Garder PortallOS ». Sinon « Launcher de Gil »."
    m = re.search(r'Bluetooth : cle (\w+)', e)
    if not m or m[1] != 'prete': return CLES.get(m and m[1], CLES['absente'])
    if not re.search(r'enceinte \d : connectee', e): return "Touche la carte de l'enceinte, mets ton enceinte en mode association, puis touche « Associer un appareil ». La manette s'associe avec le même bouton."
    m = re.search(r'essai du son : en cours, etape (\d) sur (\d)', e)
    if m: return f"Essai du son, étape {m[1]} sur {m[2]} ({'avec le son' if phase[0] == 'avec' else 'son coupé exprès'}) : continue à jouer."
    if re.search(FAIT, e): return None
    if 'jeu : ouvert' not in e or not en_jeu(): return "Touche PortallRetro et lance un jeu qui a du son."
    return "Dans le jeu, pose quatre doigts sur l'écran (ou bouton central de la manette) : une barre s'ouvre. Choisis « Essai du son » et continue à jouer, une minute et demie."
def suivre(e):
    m = re.search(r'essai du son : en cours, etape (\d)', e)
    p = '' if not m else 'avec' if int(m[1]) % 2 else 'sans'
    if p != phase[0]: phase[:] = p, time.time()
def tower():
    """Ce que le serveur a mesuré pendant l'essai, avec puis sans le son"""
    for p in ('avec', 'sans'):
        with verrou: r = [x[1:5] for x in releves if x[5] == p]
        if r: yield "Tower, {} le son : {:.1f} images/s • qualité {:.0f} • {:.0f} Kio par image • réception {:.0f} ms ({} relevés)".format(p, *(sum(c) / len(r) for c in zip(*r)), len(r))
def conclure(e):
    m = re.search(FAIT, e)
    if not m: return "l'essai du son n'est pas terminé."
    a, ia, a0, a1, s, is_, *_ = map(float, m.groups())
    perte = 100 * (1 - a / s) if s else 0
    chiffres = f"avec le son {a:.1f} Mbit/s et {ia:.0f} images/s, sans {s:.1f} et {is_:.0f}"
    if perte < 20: return f"sur PortallOS, le son Bluetooth ne freine presque pas le Wi-Fi ({chiffres})."
    if max(a0, a1) >= 92: return f"le son fait perdre {perte:.0f} % du débit ({chiffres}), et un cœur du P4 est plein : c'est le travail du launcher, à alléger."
    return f"le son fait perdre {perte:.0f} % du débit ({chiffres}), alors que le processeur a de la marge ({a0:.0f} et {a1:.0f} %) : ce n'est pas lui. Reste un réglage du Wi-Fi, ou la radio, car la clé et le Wi-Fi sont sur la même bande."
def resultat(e, muet):
    j = [re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', '**', re.sub(r'\x1b\[[0-9;]*m', '', l))[:170] for l in page('journal').splitlines()]
    j = [l for l in j if re.match(r'[WE] \(', l) or re.search(r'usb_bluetooth|a2dp|carte|reseau|portallos', l)][-30:]
    print('\n--- Résultat (à copier en entier)', *([muet, 'Son dernier état :'] if muet else []), e.strip(), *tower(), *(['Journal :', *j] if j else []), sep='\n')
    print('CONCLUSION :', conclure(e), flush=True)

def chez_gil():
    """L'écran est-il revenu au launcher de Gil ? Ce qu'il sait du dernier plantage, si le PIN est connu"""
    try: socket.create_connection((ip, int(os.getenv('PG_PORT', '3234'))), 5).close()
    except OSError: return ''
    try: lier(); p = plantage()
    except PANNES: p = ''
    return "L'écran est revenu au launcher de Gil." + (f"\nDernier plantage enregistré : {p}" if p else '')

e = etat()
if e: dire('PortallOS est déjà sur l\'écran.')
else: e = installer(); dire('✔ PortallOS tourne sur l\'écran.')
if dl: dl.close()
dit, fin, vu, muet, dernier = '', time.time() + 2700 * VITE, time.time(), '', e
code = 1
try:
    while time.time() < fin:
        if e:
            suivre(e)
            vu, muet, dernier, x = time.time(), '', e, suite_de(e)
            if x is None: code = 0; break
            if x != dit: dit = x; dire('>>> ' + x)
        elif time.time() - vu > 40 * VITE:
            muet = chez_gil()
            if muet: break
            if dit != 'muet': dit = 'muet'; dire(">>> L'écran ne répond plus. S'il est éteint ou figé, coupe son courant 10 secondes et rallume-le. J'attends 5 minutes.")
            if time.time() - vu > 340 * VITE: muet = "L'écran ne répond plus."; break
        time.sleep(5 * VITE)
        e = etat()
except KeyboardInterrupt: print('\nArrêt demandé.')
resultat(e or dernier, muet)
if not muet: print("Pour revenir au launcher de Gil : Réglages, « Revenir au launcher de Gil ». Si l'écran a été flashé par USB, il n'y est plus : reflashe son fichier complet.")
sys.exit(code)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W/papp_dev.py" "$W/launcher.bin" "$W/essai.py"
# Le PIN ne sert qu'à l'installation : PortallOS n'en a pas
if [[ $(curl -fs -m 8 --noproxy '*' "http://$ip${PG_WEB:+:$PG_WEB}/etat") != PortallOS* ]]; then
  read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo
fi
export PAPP_DEVLINK_TOKEN
# Ctrl+C : le suivi s'arrête et donne ce qu'il sait, ce script l'attend
trap : INT
exec 3< <(exec docker logs -f --since 1s PortallRetro 2>&1); suivi=$!
docker run --rm -i --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" <&3 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
kill "$suivi" 2>/dev/null
exit $code
