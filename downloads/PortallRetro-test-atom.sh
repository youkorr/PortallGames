#!/bin/bash
# PortallRetro • pourquoi un P4 ne reconnaît pas l'ESP32 (Atom Lite) utilisé comme clé Bluetooth. Lecture seule.
# bash PortallRetro-test-atom.sh ADRESSE_IP_DU_P4
ip=${1:-}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-atom.XXXXXX) || exit 1
curl -fsSL -o "$W/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
cat > "$W/essai.py" <<'PY'
# Lancé par PortallRetro-test-atom.sh dans le conteneur : écoute le journal du P4 pendant qu'on rebranche l'Atom.
import os, re, sys, time
from papp_dev import DevLink, DevLinkError, BT, INFO, PING

ip, DUREE = sys.argv[1], float(os.getenv('PG_DUREE', '45'))
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)
vus, reconnu, refuse, erreur, octets = [], '', '', '', None
def sur_log(app, texte):
    global reconnu, refuse, erreur, octets
    for t in re.sub(r'\x1b\[[0-9;]*m', '', texte).splitlines():
        t = re.sub(r'(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}', '**', t.strip())
        if not re.search(r'lx_bt_usb|USB device|ENUM|USBH|HUB|HCD', t): continue
        t = re.sub(r'^([VDIWE]) \(\d+\) ', r'\1 ', t)[:150]
        dire(t)
        m = re.search(r'USB device \d+: ([0-9A-F]{4}:[0-9A-F]{4}) class (\w\w)', t)
        if m and m[2] != '09': vus.append(m[1])
        if 'Bluetooth controller' in t: reconnu = t
        if 'not the ESP32 Bluetooth dongle' in t: refuse = t
        m = re.search(r'\((\d+) bytes while it started, (\d+) after', t)
        if m: octets = int(m[1]), int(m[2])
        if re.match('E ', t): erreur = t

def lier(): return DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
try: dl = lier()
except (DevLinkError, OSError) as e: sys.exit(f'Le P4 ne répond pas à DevLink : {e}')
info = dl.json(INFO); version = info.get('launcher', '?')
dire(f"{info.get('board_name') or info.get('board', '?')} • launcher {version}")
cle = dl.json(BT)['dongle']
dire('Clé Bluetooth reconnue en ce moment : ' + (cle or 'aucune'))
if int((re.search(r'\bbt(\d+)', version) or [0, 0])[1]) < 3:
    sys.exit("CONCLUSION : il faut le launcher bt3 (le bt2 n'attendait pas assez l'Atom Lite, les autres ne le connaissent pas). Flashe-le d'abord.")
print(f'>>> DÉBRANCHE l\'Atom, attends 3 secondes, REBRANCHE-le. J\'écoute pendant {DUREE:.0f} secondes.', flush=True)
fin = time.time() + DUREE; fini = None; ping = 0
while time.time() < (min(fin, fini) if fini else fin):
    if (reconnu or refuse) and not fini: fini = time.time() + 6
    # Le P4 n'envoie son journal que si on lui parle (10 s), et coupe au bout de 30 s de silence
    if time.time() > ping:
        ping = time.time() + 2
        try: dl.request(PING, timeout=4)
        except (DevLinkError, OSError): break
    time.sleep(.1)
coupe = not dl.alive; depart = time.time(); redemarre = False
try: cle = dl.json(BT)['dongle']
except (DevLinkError, OSError, ValueError): coupe = True
if coupe:
    dire('Le P4 ne répond plus : j\'attends son retour (60 secondes au maximum).'); cle = ''
    while time.time() < depart + float(os.getenv('PG_RETOUR', '60')):
        dl.close()
        try:
            dl = lier(); i = dl.json(INFO); cle = dl.json(BT)['dongle']; coupe = False
            redemarre = i.get('uptime_ms', 1e12) < info.get('uptime_ms', 0) + 1000
            dire(f"De retour, allumé depuis {i.get('uptime_ms', 0) / 1000:.0f} s, cause du dernier démarrage : {i.get('reset_reason', '?')}")
            if redemarre: time.sleep(4); cle = dl.json(BT)['dongle']
            break
        except (DevLinkError, OSError, ValueError): time.sleep(2)
dl.close()

FTDI, AUTRES = ('0403:6001', '0403:6015'), ('1A86:7523', '1A86:5523', '1A86:55D4', '10C4:EA60')
der = next((v for v in reversed(vus) if v in FTDI + AUTRES), vus[-1] if vus else '')
print('--- Résultat (à copier en entier)')
print(f"{info.get('board_name', '?')} • {version} • appareils USB vus : {', '.join(vus) or 'aucun'} • clé : {cle or 'aucune'}")
if coupe: c = "le P4 ne répond plus depuis le rebranchement : regarde s'il affiche encore l'accueil"
elif redemarre: c = f"le P4 a REDÉMARRÉ quand tu as rebranché l'Atom (cause {i.get('reset_reason', '?')})" + (", et l'Atom est reconnu depuis" if cle else '')
elif cle and (reconnu or vus): c = "l'Atom est reconnu, même après l'avoir rebranché"
elif cle: c = "l'Atom est reconnu ; je ne t'ai pas vu le rebrancher"
elif not vus: c = "le P4 n'a rien vu se brancher : câble qui ne fait que la charge, mauvaise prise USB, ou Atom non alimenté" + (f' ({erreur})' if erreur else '')
elif der in FTDI and octets and not any(octets): c = "le convertisseur USB est le bon, mais l'Atom n'envoie rien du tout : flash non réussi, ou l'Atom ne redémarre pas"
elif der in FTDI and octets: c = f"l'Atom démarre et parle, mais pas comme prévu ({octets[0]} puis {octets[1]} octets) : ce n'est pas le programme à 750000"
elif der in FTDI: c = "le convertisseur USB est le bon, mais l'Atom ne répond pas"
elif der in AUTRES: c = f"cet Atom a un autre convertisseur ({der}) : il lui faut le programme de Gil à 921600, pas celui à 750000"
else: c = f"convertisseur USB inconnu du launcher ({der}) : il faut l'ajouter"
print('CONCLUSION :', c)
PY
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
chmod 755 "$W"; chmod 644 "$W"/*.py
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
docker run --rm --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/essai.py "$ip" 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
exit $code
