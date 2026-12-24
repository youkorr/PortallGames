#!/bin/bash
# PortallRetro • pourquoi la recherche Bluetooth d'un P4 ne trouve rien. Lance deux recherches, ne change aucun réglage.
# bash PortallRetro-test-recherche.sh ADRESSE_IP_DU_P4
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-recherche.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-recherche.sh dans le conteneur : deux recherches Bluetooth, avec le journal et les compteurs du P4.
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
c, essais, trouves, cle, erreur, marche = '', [], {}, '', '', False
try:
    info = dl.json(INFO); e = etat(); cle = e['dongle']
    dire(f"{info.get('board_name') or info.get('board', '?')} • launcher {info.get('launcher', '?')} • clé : {cle or 'aucune'} • enceinte enregistrée : {e['speaker']['name'] or 'aucune'} ({e['speaker']['state']})")
    if not cle: sys.exit('CONCLUSION : aucune clé Bluetooth reconnue. Redémarre le P4 avec la clé branchée.')
    if e['speaker']['state'] in ('connected', 'playing'): sys.exit("CONCLUSION : l'enceinte est déjà connectée, il n'y a rien à chercher.")
    print("\n>>> METS L'ENCEINTE EN APPAIRAGE (voyant qui clignote vite), à moins d'un mètre, et éteins le Bluetooth du téléphone.", flush=True)
    time.sleep(float(os.getenv('PG_ATTENTE', '15')))
    for n in 1, 2:
        a = etat(); dire(f'Recherche {n} sur 2…')
        r = bt('scan')
        if r != 'scanning': erreur = r; break
        fin = time.time() + 40; l = 'scanning'; pret = None
        while time.time() < fin and l == 'scanning':
            time.sleep(1); b = etat()
            if b['classic'] and pret is None: marche = True; pret = b.get('serial_rx', 0)     # après, tout vient de la radio
            l = bt('results')
        b = etat(); cle = b['dongle'] or cle
        erreur = b['speaker']['error'] or b.get('pads_error', '')
        l = [] if l == 'scanning' else json.loads(l, strict=False)
        for x in l: trouves[x['addr']] = x
        fini = b.get('serial_rx', 0); pret = fini if pret is None else pret; debut = pret - a.get('serial_rx', 0); recu = fini - pret; perdu = b.get('serial_skipped', 0) - a.get('serial_skipped', 0)
        essais.append((len(l), debut, recu, perdu))
        dire(f"{len(l)} appareil(s), {debut} octets au démarrage puis {recu} pendant la recherche, {perdu} abîmés" + (f' • message : {erreur}' if erreur else ''))
except (DevLinkError, OSError, ValueError, KeyError) as x: c = f"liaison avec le P4 perdue pendant la recherche ({x}) : regarde s'il a redémarré"
finally: dl.close()
print('--- Résultat (à copier en entier)')
print(f"{info.get('launcher', '?')} • {cle or 'clé disparue'} • Bluetooth démarré : {'oui' if marche else 'NON'} • recherches (appareils, octets au démarrage, octets captés, abîmés) : {essais} • relances : {len(relances)}")
for x in trouves.values(): print(f"  {x['name'] or 'sans nom'} • {x['rssi']} dBm • {'enceinte ou casque' if x['audio'] else 'manette ou clavier' if x['hid'] else 'autre'}")
recu, perdu = sum(x[2] for x in essais), sum(x[3] for x in essais)
if c: pass
elif relances: c = "l'Atom redémarre ou perd la liaison pendant la recherche : alimentation trop faible, ou octets perdus"
elif any(x['audio'] for x in trouves.values()): c = "la recherche marche et l'enceinte est trouvée : refais Scan sur l'écran et choisis-la"
elif not marche: c = f"le Bluetooth ne démarre pas sur l'Atom ({erreur or 'sans message'})"
elif perdu > 0: c = "des octets arrivent abîmés entre l'Atom et le P4 : il faut une vitesse plus basse"
elif trouves: c = "la recherche marche, mais l'enceinte n'est pas visible : elle n'est pas en appairage, ou reste connectée au téléphone"
elif erreur: c = f'la recherche est refusée ({erreur})'
elif recu > 1000: c = "l'Atom capte bien des appareils autour de lui, mais l'enceinte n'est pas visible : elle n'est pas en appairage, ou reste connectée au téléphone"
else: c = f"l'Atom obéit, mais ne capte presque rien ({recu} octets) : radio ou programme de l'Atom à revoir"
print('CONCLUSION :', c)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
docker run --rm --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
exit $code
