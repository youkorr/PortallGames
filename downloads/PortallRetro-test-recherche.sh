#!/bin/bash
# PortallRetro • pourquoi la recherche Bluetooth d'un P4 ne trouve rien. Mesure la liaison série de l'Atom (launcher bt4) et cherche, à deux vitesses. Rien n'est enregistré.
# bash PortallRetro-test-recherche.sh ADRESSE_IP_DU_P4
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-recherche.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-recherche.sh dans le conteneur : échos et recherche Bluetooth à deux vitesses, avec les compteurs des deux côtés.
import json, os, re, sys, time
from papp_dev import DevLink, DevLinkError, BT, INFO

ip = sys.argv[1]
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)
relances = []
def sur_log(app, texte):
    for t in re.sub(r'\x1b\[[0-9;]*m', '', texte).splitlines():
        t = re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', '**', t.strip())
        if not re.search(r'lx_bt|USB device|\bBT_|HCI|ENUM|USBH|HUB|HCD', t): continue
        dire(re.sub(r'^([VDIWE]) \(\d+\) ', r'\1 ', t)[:150])
        if re.search(r'restarted by itself|transfer error| gone$', t): relances.append(t)

try: dl = DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
except (DevLinkError, OSError) as e: sys.exit(f'Le P4 ne répond pas à DevLink : {e}')
def bt(commande): return dl.request(BT, commande.encode(), timeout=15).decode('utf-8', 'replace')
def etat(): return json.loads(bt('status'), strict=False)
VITESSES = [750000, 500000]
c, essais, trouves, cle, info = '', [], {}, '', {}
def lien(n):
    r = bt(f'link {n}')
    if not r.startswith('{'): raise ValueError(r)
    return json.loads(r)
def pertes(a, b):
    """octets partis de l'Atom et jamais arrivés, sens inverse, et paquets abîmés, entre deux relevés"""
    d = lambda k: (b[k] - a[k]) % 2**32
    vers_p4 = d('dongle_tx') - d('rx'); vers_atom = d('tx') - d('dongle_rx')
    return max(0, vers_p4), max(0, vers_atom), d('skipped') + d('cut') + d('dongle_dropped') + d('dongle_errors') + d('dongle_overflow')
def chercher():
    a = etat(); r = bt('scan')
    if r != 'scanning': raise ValueError(r)
    fin = time.time() + 50; l = 'scanning'
    while time.time() < fin and l == 'scanning': time.sleep(1); l = bt('results')
    b = etat()
    if l == 'scanning': raise ValueError('la recherche ne se termine pas')
    l = json.loads(l, strict=False)
    for x in l: trouves[x['addr']] = x
    return l, b['serial_rx'] - a['serial_rx'], b['speaker']['error'] or b.get('pads_error', '')
try:
    info = dl.json(INFO); e = etat(); cle = e['dongle']
    dire(f"{info.get('board_name') or info.get('board', '?')} • launcher {info.get('launcher', '?')} • clé : {cle or 'aucune'} • enceinte enregistrée : {e['speaker']['name'] or 'aucune'} ({e['speaker']['state']})")
    if int((re.search(r'\bbt(\d+)', info.get('launcher', '')) or [0, 0])[1]) < 4: sys.exit('CONCLUSION : il faut le launcher bt4 pour ce test.')
    if not cle: sys.exit('CONCLUSION : aucune clé Bluetooth reconnue. Redémarre le P4 avec la clé branchée.')
    if 'serial_baud' not in e: sys.exit("CONCLUSION : ce test est pour l'Atom, pas pour une clé USB Bluetooth.")
    if e['scanning'] or e['running']: sys.exit("CONCLUSION : le Bluetooth travaille déjà. Redémarre le P4, reste sur l'accueil sans ouvrir la page Bluetooth, puis recommence.")
    print("\n>>> METS L'ENCEINTE EN APPAIRAGE (voyant qui clignote vite), à moins d'un mètre, et éteins le Bluetooth du téléphone.", flush=True)
    time.sleep(float(os.getenv('PG_ATTENTE', '15')))
    for v in VITESSES:
        r = bt(f'baud {v}')
        if r != 'ok': raise ValueError(f'vitesse {v} : {r}')
        r = bt('hold on')
        if r != 'ok': essais.append((v, None, r)); dire(f'{v} : {r}'); break
        try:
            zero = lien(0); a = lien(150); x = pertes(zero, a)
            dire(f"Vitesse {a['baud']} : {a['echoes']} allers-retours, {a['bad']} ratés, octets perdus {x[0]} vers le P4 et {x[1]} vers l'Atom ({a['ms']} ms)")
            l, recu, erreur = chercher(); b = lien(0); y = pertes(a, b)
            dire(f"Recherche : {len(l)} appareil(s), {recu} octets reçus, {y[0]} perdus vers le P4, {y[1]} vers l'Atom, {y[2]} paquets abîmés" + (f' • {erreur}' if erreur else ''))
            essais.append((v, (a['bad'], x, len(l), recu, y, erreur), ''))
        finally: bt('hold off')
        time.sleep(1)
except (DevLinkError, OSError, ValueError, KeyError) as x: c = f"test interrompu ({x})"
finally:
    propre = lambda q: q[1] and not q[1][0] and not sum(q[1][1]) and not sum(q[1][4])
    bon = next((q[0] for q in essais if propre(q)), 0)
    try: bt(f'baud {bon or 750000}')
    except (DevLinkError, OSError): pass
    dl.close()
print('--- Résultat (à copier en entier)')
print(f"{info.get('launcher', '?')} • {cle or 'clé disparue'} • relances : {len(relances)}")
for v, q, r in essais: print(f"  {v} : " + (f"échos ratés {q[0]} sur 150, perdus {q[1]} • recherche : {q[2]} appareil(s), {q[3]} octets, perdus {q[4]}" + (f' • {q[5]}' if q[5] else '') if q else r))
for x in trouves.values(): print(f"  {x['name'] or 'sans nom'} • {x['rssi']} dBm • {'enceinte ou casque' if x['audio'] else 'manette ou clavier' if x['hid'] else 'autre'}")
enceinte = any(x['audio'] for x in trouves.values())
if c: pass
elif relances: c = "l'Atom redémarre ou perd la liaison pendant le test : alimentation, ou octets perdus"
elif not bon: c = "des octets se perdent aux deux vitesses entre l'Atom et le P4"
elif bon != VITESSES[0]: c = f'des octets se perdent à {VITESSES[0]}, pas à {bon}'
else: c = f'aucun octet perdu à {bon}'
print('CONCLUSION :', c + ('. Enceinte trouvée : fais Scan sur l\'écran et choisis-la, sans redémarrer.' if enceinte else ". Enceinte non trouvée."))
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
docker run --rm --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
exit $code
