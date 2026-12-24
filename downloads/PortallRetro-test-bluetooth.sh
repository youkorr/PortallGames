#!/bin/bash
# PortallRetro • test du Bluetooth d'un P4 : la clé USB, la manette, ses boutons. Lecture seule : rien n'est modifié.
# bash PortallRetro-test-bluetooth.sh ADRESSE_IP_DU_P4 [secondes]
ip=${1:-}; duree=${2:-120}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ && $duree =~ ^[0-9]+$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [secondes]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-bluetooth.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-bluetooth.sh dans le conteneur : lit l'état Bluetooth du P4, ne change rien.
import json, os, re, sys, time
from papp_dev import DevLink, DevLinkError, BT, INPUT, INFO, INPUT_STATE, buttons_names

ip, duree = sys.argv[1], int(sys.argv[2])
debut = time.time()
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

journal = []
def sur_log(app, texte):
    texte = re.sub(r'\x1b\[[0-9;]*m', '', texte).strip()
    if re.search(r'lx_bt|ENUM|HUB|USBH', texte) and re.match(r'[WE] ', texte):
        journal.append(re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', '**', re.sub(r'^([WE]) \(\d+\) ', r'\1 ', texte))[:110])

def ouvrir():
    return DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)

try: dl = ouvrir()
except DevLinkError as e: sys.exit(f'Le P4 ne répond pas à DevLink : {e}')
info = dl.json(INFO)
en_marche = info.get('uptime_ms', 0)
dire(f"P4 : {info.get('launcher', '?')}, allumé depuis {en_marche // 1000} s, dernier démarrage : code {info.get('reset_reason', '?')}")
dire(f'Test de {duree} secondes : appaire la manette si besoin, puis appuie sur ses boutons sans arrêt.')

vu = dict(cle=None, pads=None, lien=None, erreur='', boutons=set())
n = dict(perdues=0, manette=0, rapports=0, blocs=0, trou=0, coupures=0, redemarre=0, lent=0.)
enceinte, muette, bougee, etat_a, dernier = '', 0, False, 0., None
while time.time() - debut < duree:
    try:
        if dl is None:
            dl = ouvrir()
            if dl.json(INFO).get('uptime_ms', 0) < (time.time() - debut) * 1000:
                n['redemarre'] += 1; dire('Le P4 a REDÉMARRÉ')
            else: dire('Liaison revenue')
            vu['cle'] = None
        if time.time() - etat_a >= 1:
            etat_a = t = time.time()
            s = dl.json(BT); n['lent'] = max(n['lent'], time.time() - t)
            cle = s['dongle']
            if cle != vu['cle']:
                if cle: dire(f'Clé vue : {cle}')
                elif vu['cle']: n['perdues'] += 1; dire('Clé DISPARUE')
                else: dire('Aucune clé vue')
                vu['cle'] = cle
            n['cle'] = n.get('cle', 0) + bool(cle)
            if s['speaker']['name'] and not enceinte:
                enceinte = f"{s['speaker']['name']} ({'activée' if s['speaker']['on'] else 'arrêtée'})"
                dire('Enceinte enregistrée : ' + enceinte)
            noms = [p['name'] or 'sans nom' for p in s['pads']]
            if noms != vu['pads']:
                dire('Manettes enregistrées : ' + (', '.join(noms) or 'aucune')); vu['pads'] = noms
            if s['pads_error'] != vu['erreur']:
                vu['erreur'] = s['pads_error']
                if vu['erreur']: dire('Message du launcher : ' + vu['erreur'])
            pad = next((p for p in s['pads'] if p['connected']), None)
            if bool(pad) != bool(vu['lien']):
                if pad: n['manette'] += 1; dire('Manette connectée : ' + (pad['name'] or 'sans nom'))
                elif vu['lien']: dire('Manette DÉCONNECTÉE')
            vu['lien'] = pad
            if pad:
                r = pad.get('reports', 0)
                if not r: muette += 1
                elif not n['rapports']: dire('Ses données arrivent au P4')
                n['rapports'] += r; n['blocs'] += pad.get('stalls_in_use', 0)
                if pad.get('stalls_in_use'): n['trou'] = max(n['trou'], pad['gap_max_ms'])
        p = vu['lien']
        if p and p.get('player'):
            g = dl.json(INPUT, bytes([INPUT_STATE]))['players'][p['player'] - 1]
            if g['connected']:
                noms = set(buttons_names(g['buttons']).split()) - {'-'}
                if noms - vu['boutons']: dire('Bouton reçu : ' + ' '.join(sorted(noms - vu['boutons'])))
                vu['boutons'] |= noms
                axes = [g['lx'], g['ly'], g['rx'], g['ry']]
                if dernier and not bougee and max(abs(a - b) for a, b in zip(axes, dernier)) > 8000:
                    bougee = True; dire('Stick reçu')
                dernier = dernier or axes
        time.sleep(.06)
    except (DevLinkError, OSError, ValueError, KeyError) as e:
        if dl is not None:
            if dl.alive: time.sleep(.5); continue
            n['coupures'] += 1; dire('Liaison avec le P4 coupée'); dl.close(); dl = None; vu['lien'] = None
        time.sleep(1)
if dl: dl.close()

print('--- Résultat')
print(f"clé perdue : {n['perdues']} • connexions de la manette : {n['manette']} • données reçues : {n['rapports']} • "
      f"boutons différents : {len(vu['boutons'])} • stick : {'oui' if bougee else 'non'}")
print(f"trous de plus de 0,1 s en jouant : {n['blocs']}, le plus long {n['trou']} ms • liaison coupée : {n['coupures']} • "
      f"P4 redémarré : {n['redemarre']} • réponse la plus lente : {n['lent'] * 1000:.0f} ms")
for l in list(dict.fromkeys(journal))[:12]: print('  launcher :', l)
if n['redemarre']: c = 'le P4 a redémarré pendant le test'
elif n['perdues']: c = 'la clé disparaît de la prise USB : courant ou contact'
elif not n.get('cle'): c = "le launcher ne voit pas la clé"
elif not vu['pads'] and not n['manette']: c = "la clé marche, mais aucune manette n'est appairée"
elif not n['manette']: c = 'la clé marche, la manette est enregistrée mais ne se connecte pas'
elif not n['rapports']: c = "la manette se connecte, mais aucune donnée n'arrive"
elif not vu['boutons'] and not bougee: c = "les données arrivent, mais aucun bouton n'est reconnu"
elif n['manette'] > 1: c = 'la manette marche, mais elle se déconnecte'
elif n['blocs'] > duree // 10: c = 'la manette marche, mais avec des trous'
else: c = 'le Bluetooth marche'
print('CONCLUSION :', c)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
docker run --rm --network host -e PAPP_DEVLINK_TOKEN -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" "$duree" 2>&1
unset PAPP_DEVLINK_TOKEN
