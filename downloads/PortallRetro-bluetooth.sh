#!/bin/bash
# PortallRetro • Bluetooth du P4 avec l'Atom Lite, étape par étape.
# bash PortallRetro-bluetooth.sh ADRESSE_IP_DU_P4         met le launcher à jour s'il le faut (réglages et Wi-Fi gardés), connecte l'enceinte et la manette, mesure un jeu
# bash PortallRetro-bluetooth.sh ADRESSE_IP_DU_P4 suivi   1 minute de surveillance seulement
ip=${1:-} mode=${2:-guide}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ ]] && [[ $mode =~ ^(guide|suivi)$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [suivi]"; exit 1; }
image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
W=$(mktemp -d /tmp/pg-bluetooth.XXXXXX) || exit 1
depot=https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher
prendre() {     # fichier, adresse, empreinte
  curl -fsSL -o "$W/$1" "$2" && echo "$3  $W/$1" | sha256sum -c --status || { echo "$1 : introuvable ou différent, rien n'est lancé."; exit 1; }
}
prendre papp_dev.py "$depot/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py" ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb
[[ $mode == guide ]] && prendre launcher.bin "$depot/cd2290fbbf74ba0f7a11fd96930c3e895da579e4/USB30/launcher_waveshare_p4_7b_052_rx6_yuv5_bt7_sd.bin" e2e65e5ba67c2c502529098d98a39caab83c80786cbccec746384b281e3bd364
cat > "$W/bluetooth.py" <<'PY'
# Lancé par PortallRetro-bluetooth.sh dans l'image de PortallRetro. « journal » : ce qu'écrit PortallRetro pendant ce temps.
import collections, json, os, re, struct, sys, threading, time
from papp_dev import DevLink, DevLinkError, BT, CRASH, GET, INFO, PING, REBOOT

ip, mode = sys.argv[1:3]
ICI = os.path.dirname(os.path.abspath(__file__))
def reglage(nom, defaut): return float(os.getenv(nom, defaut))
DUREE, PAUSE, ATTENTE, TENIR = reglage('PG_DUREE', 60), reglage('PG_PAUSE', 5), reglage('PG_ATTENTE', 300), reglage('PG_TENIR', 8)
VIE, LIMITE = reglage('PG_VIE', 5), reglage('PG_LIMITE', 50)
class Arret(Exception): pass
def dire(texte): print(time.strftime('%H:%M:%S'), '', texte, flush=True)

journal, raisons, etapes = collections.deque(maxlen=60), [], []
def sur_log(app, texte):
    for l in re.sub(r'\x1b\[[0-9;]*m', '', texte).splitlines():
        l = re.sub(r'(?:[0-9A-Fa-f]{2}[:-]?){5}[0-9A-Fa-f]{2}\b', '**', l.strip())
        if re.match(r'[WE] \(|I \(\d+\) lx_bt', l) and 'no matching command' not in l:
            journal.append(time.strftime('%H:%M:%S  ') + re.sub(r'^([IWE]) \(\d+\) ', r'\1 ', l)[:150])
            m = re.search(r'disc complete: hdl \S+ rsn 0x([0-9a-f]+)', l)
            if m: raisons.append(int(m[1], 16))

dl, info = None, {}
def lier():
    global dl, info
    if dl: dl.close()
    dl = DevLink(host=ip, tcp_port=int(os.getenv('PG_PORT', '3234')), token=os.environ.get('PAPP_DEVLINK_TOKEN'), on_log=sur_log)
    info = dl.json(INFO)
def bt(commande):
    cause = ''
    for essai in (1, 2, 3):
        try: return dl.request(BT, commande.encode(), timeout=15).decode('utf-8', 'replace')
        except (DevLinkError, OSError) as e:
            cause = cause or f'le P4 a cessé de répondre à « {commande.split()[0]} » ({e})'
            if essai == 3: raise Arret(cause)
            time.sleep(min(PAUSE, 2))
            try: lier()
            except (DevLinkError, OSError, ValueError): pass
def etat():
    try: return json.loads(bt('status'), strict=False)
    except ValueError: raise Arret("réponse incomprise du P4 (« status »)")
def demander(texte):
    """Attend une ligne au clavier ; le P4 coupe la liaison après 30 secondes de silence, d'où les signes de vie."""
    stop = threading.Event()
    def vivre():
        while not stop.wait(VIE):
            try: dl.request(PING, timeout=3)
            except (DevLinkError, OSError): return
    t = threading.Thread(target=vivre, daemon=True); t.start()
    try: r = input(texte).strip().lower()
    except EOFError: r = 'n'
    finally: stop.set(); t.join(4)
    return r

# ── Mise à jour du launcher par la carte SD ──
def sur_carte(nom):
    try: d = dl.request(GET, struct.pack('<II', 0, 112) + f'/sd/update/{nom}'.encode() + b'\0', timeout=20)[4:]
    except (DevLinkError, OSError): return ''
    return d[48:80].split(b'\0')[0].decode('ascii', 'replace')
def plantage():
    try: c = dl.json(CRASH, timeout=10)
    except (DevLinkError, OSError, ValueError): return '?'
    d = c.get('coredump') or {}
    return f"redémarrage {c.get('reset_reason')}" + (f", tâche {d.get('task')}, pc {d.get('pc', 0):#x}, cause {d.get('mcause')}" if d else ', aucun plantage enregistré')
def maj():
    with open(ICI + '/launcher.bin', 'rb') as f: donnees = f.read()
    version, projet = (donnees[a:a + 32].split(b'\0')[0].decode() for a in (48, 80))
    ancienne = info.get('launcher')
    if ancienne == version: dire(f'✔ Le launcher {version} est déjà installé.'); return True
    if projet != 'launcher_' + info.get('board', '?'): sys.exit(f"Ce launcher est fait pour un autre écran ({projet}) : rien n'est envoyé.")
    print(f'\n=== Mise à jour du launcher ===\nCarte SD : en attente {sur_carte("launcher.bin") or "rien"} • déjà installé {sur_carte("launcher.done") or "rien"} • {plantage()}')
    while info.get('app_state') != 'idle':
        if demander("Une application est ouverte sur le P4. Reviens à l'accueil du launcher, puis appuie sur Entrée (N pour arrêter) : ").startswith('n'): return False
        try: lier()
        except (DevLinkError, OSError, ValueError) as e: raise Arret(f'le P4 a cessé de répondre ({e})')
    if not info.get('sd'): sys.exit("Le launcher ne voit pas de carte SD : la mise à jour passe par elle. Rien n'est envoyé.")
    dire(f'Envoi du launcher {version} ({len(donnees) / 1e6:.1f} Mo) sur la carte SD…')
    try: dl.put(ICI + '/launcher.bin', '/sd/update/launcher.bin')
    except (DevLinkError, OSError) as e: sys.exit(f"\nEnvoi arrêté : {e}\nLe launcher actuel n'a pas changé. Recommence la commande.")
    try: dl.request(REBOOT)
    except (DevLinkError, OSError): pass
    print(f"\n>>> Le P4 redémarre. SUR L'ÉCRAN, à la question « Install launcher {version} from the SD card? », touche « Install ».\n"
          ">>> N'éteins rien pendant l'installation. J'attends, 5 minutes au plus.", flush=True)
    fin, vu, revenu = time.time() + ATTENTE, '', 0
    while time.time() < fin:
        time.sleep(PAUSE)
        try: lier(); vu = info.get('launcher', '')
        except (DevLinkError, OSError, ValueError): revenu = 0; continue
        if vu == version: dire(f'✔ Launcher {version} installé, réglages gardés.'); etapes.append('launcher mis à jour'); return True
        revenu = 0 if sur_carte('launcher.bin') else revenu + 1       # le launcher renomme le fichier une fois installé
        if revenu >= 3:
            print(f"✘ Le launcher {version} a été installé, mais l'écran est revenu tout seul au {vu} : le nouveau n'a pas démarré.\nÀ copier : {plantage()}")
            return False
    print(f"Pas encore installé (vu : {vu or 'aucune réponse'}). Le fichier attend sur la carte SD : la question revient à chaque démarrage du P4.\n"
          "Touche « Install », puis relance la même commande.")
    return False

# ── Enceinte et manette ──
ENCEINTE = {'off': 'éteinte dans le launcher', 'no dongle': 'attend la clé', 'connecting': 'connexion…', 'connected': 'connectée, sans son',
            'playing': 'connectée, le son passe', 'retry': 'pas connectée'}
SENS = (('refused the key', "elle a refusé une ancienne clé"), ('did not pair', "elle a refusé l'appairage : est-elle encore en mode appairage ?"),
        ('did not encrypt', "la liaison chiffrée a échoué"), ('signal was lost', "le signal radio s'est perdu : rapproche-la de l'Atom"),
        ('could not be called', "la clé n'a pas pu l'appeler"), ('would not connect', "elle a répondu, mais n'a pas ouvert la connexion"),
        ('hung up', 'elle a raccroché'), ('link was closed', "elle a répondu, puis la liaison s'est fermée"),
        ('speaker not found', "elle n'a pas répondu à l'appel : est-elle allumée, en mode appairage, tout près ?"), ('in pairing mode', "elle n'a pas répondu : est-elle en mode appairage ?"),
        ('dongle was lost', "la clé Bluetooth a décroché pendant l'appairage"), ('not find', "la clé Bluetooth ne répond pas"))
def sens(erreur): return next((f'{fr} [{erreur}]' for en, fr in SENS if en in erreur), erreur)
def connue(e, manette):
    if manette: return next((p['name'] or 'manette' for p in e['pads'] if p['connected']), '')
    return e['speaker']['name'] if e['speaker']['state'] in ('connected', 'playing') else ''
def chercher(manette):
    for _ in range(10):                 # juste après un démarrage, la clé met quelques secondes à être vue
        r = bt('scan')
        if r == 'scanning': break
        time.sleep(min(PAUSE, 2))
    if r != 'scanning': print(f"Le launcher ne voit pas la clé Bluetooth ({r}) : débranche l'Atom, rebranche-le, attends 10 secondes."); return []
    dire('Je cherche, 15 à 30 secondes…')
    fin = time.time() + 60
    while r == 'scanning' and time.time() < fin:
        time.sleep(1); r = bt('results')
    try: tous = json.loads(r, strict=False)
    except ValueError: tous = []
    l = sorted((a for a in tous if a['hid' if manette else 'audio']), key=lambda a: -a['rssi'])
    dire(f"{len(tous)} appareil{'s' * (len(tous) > 1)} en vue, dont {len(l)} {'manette' if manette else 'enceinte'}{'s' * (len(l) > 1)}.")
    if not l:
        e = etat()['speaker']['error']
        if e: print(' ', sens(e))
    return l
def nom(a): return a['name'] or 'sans nom ' + a['addr'][-5:]
def connecter(a, manette):
    t0 = time.time(); r = bt('pair ' + a['addr'])
    if 'picked' not in r and 'pairing' not in r: dire(f'✘ Le launcher a refusé : {r}'); return False
    dire(f'Appairage de {nom(a)}…')
    vu, tenu, cause, quand = '', 0, '', 0
    while time.time() - t0 < LIMITE:
        time.sleep(.5); e = etat()
        if manette:
            p = next((p for p in e['pads'] if p['addr'] == a['addr']), None)
            ok, erreur = bool(p and p['connected']), e['pads_error']
            texte, attend = 'connectée' if ok else 'appairage en cours…' if e['pairing'] else 'pas connectée', e['pairing']
        else:
            s = e['speaker']; ok, erreur = s['state'] in ('connected', 'playing'), s['error']
            texte, attend = ENCEINTE.get(s['state'], s['state']), s['state'] == 'connecting'
        cause = erreur or cause
        if attend or ok: erreur = ''                # celle de l'appel d'avant
        if texte + erreur != vu: vu = texte + erreur; dire(f"  {texte}" + (f" : {sens(erreur)}" if erreur else ''))
        if ok:
            if not tenu: tenu = time.time(); quand = tenu - t0
            if time.time() - tenu >= TENIR: dire(f'✔ {nom(a)} : connectée en {quand:.0f} s, et elle tient.'); return True
        else:
            if tenu: dire("  elle s'est coupée"); tenu = 0; cause = cause or "coupée juste après la connexion"
            # le launcher rappelle seul une enceinte muette ; ce qui est refusé doit être choisi de nouveau
            if not attend and time.time() - t0 > 3 and (manette or (erreur and 'not found' not in erreur)): break
    dire(f"✘ {nom(a)} ne s'est pas connectée : {sens(cause) or 'pas de réponse'}")
    etapes.append(f"échec {nom(a)} ({cause or 'pas de réponse'})")
    return False
def etape(titre, manette):
    print(f'\n=== {titre} ===')
    deja = connue(etat(), manette)
    if deja: dire(f'✔ {deja} est déjà connectée.'); etapes.append(f'{deja} déjà connectée'); return
    quoi, essais = 'la manette' if manette else "l'enceinte", 0
    while True:
        if demander(f"{'Mets' if not essais else 'Remets'} {quoi} en appairage (son voyant clignote vite), puis appuie sur Entrée. N puis Entrée pour passer : ").startswith('n'):
            etapes.append(f'{quoi} : {"abandon" if essais else "passée"}'); return
        essais += 1
        l = chercher(manette)
        if len(l) > 1:
            for i, a in enumerate(l, 1): print(f"  {i}. {nom(a)}  ({a['rssi']} dBm)")
            r = demander('Numéro à connecter (Entrée = chercher de nouveau) : ')
            l = [l[int(r) - 1]] if r.isdigit() and 0 < int(r) <= len(l) else []
        if l and connecter(l[0], manette): etapes.append(f'{nom(l[0])} connectée'); return

# ── Surveillance, avec ou sans jeu ──
releves, partie = [], [None]
def lire():
    with open(ICI + '/journal', encoding='utf-8', errors='replace') as f:
        ligne = ''
        while True:
            ligne += f.readline()
            if not ligne.endswith('\n'): time.sleep(.2); continue
            m = re.match(r'En jeu • ([\d.]+) ACK/s • Q\d+ • ([\d.]+) Kio', ligne)
            if m: partie[0] = float(m[1]), float(m[2])
            else:
                m = re.match(r'P4 • réception ([\d.]+)', ligne)
                if m and partie[0]: releves.append((*partie[0], float(m[1]))); partie[0] = None
            ligne = ''
def manettes(e):
    l = [f"{p['name'] or 'manette'} {'connectée' if p['connected'] else 'pas connectée'}" for p in e['pads']]
    if e['pairing']: l.append('appairage en cours…')
    return ', '.join(l) or 'aucune'
def suivi(duree):
    vu, premier, dernier, temps, coupures, essais, erreurs, arret = {}, None, None, collections.Counter(), [], 0, [], ''
    releves.clear(); raisons.clear()
    dire(f'Je surveille pendant {duree:.0f} secondes. Ctrl+C pour finir avant.')
    debut = avant = time.time(); fin = debut + duree
    try:
        while time.time() < fin:
            e = etat(); premier, dernier, maintenant = premier or e, e, time.time()
            if e['pairing'] or e.get('scanning'): fin = min(max(fin, maintenant + 20), debut + 3 * duree)    # pas au milieu d'un appairage
            s = e['speaker']
            temps[s['state']] += maintenant - avant; avant = maintenant
            ici = {'clé': e['dongle'] or 'aucune', 'enceinte': f"{s['name'] or 'aucune'}, {ENCEINTE.get(s['state'], s['state'])}" + (f" : {sens(s['error'])}" if s['error'] and s['state'] == 'retry' else ''),
                   'manettes': manettes(e) + (f" : {sens(e['pads_error'])}" if e['pads_error'] else '')}
            if vu and e.get('losses', 0) > vu['pertes']: dire(f"✘ LA CLÉ A DÉCROCHÉ : {e['last_loss']}")
            if vu and vu['état'] in ('connected', 'playing') and s['state'] not in ('connected', 'playing'): coupures.append(e.get('losses', 0) > vu['pertes'])
            if e['pairing'] and not vu.get('appairage'): essais += 1
            if e['pads_error'] and e['pads_error'] not in erreurs: erreurs.append(e['pads_error'])
            for k, v in ici.items():
                if vu.get(k) != v: dire(f'{k} : {v}')
            vu = dict(ici, pertes=e.get('losses', 0), état=s['state'], appairage=e['pairing'])
            time.sleep(.5)
    except KeyboardInterrupt: print('Arrêt demandé')
    except (Arret, KeyError) as x: arret = f'{x} après {time.time() - debut:.0f} secondes'
    if not premier: print('CONCLUSION :', arret or 'rien mesuré'); return
    n = dernier.get('losses', 0) - premier.get('losses', 0)
    trous = dernier.get('serial_gaps', 0) - (premier.get('serial_gaps', 0) if not n else 0)
    s = dernier['speaker']; bon = temps['playing'] + temps['connected']; radio = coupures.count(False)
    print('--- Résultat (à copier en entier)')
    if etapes: print('étapes :', ' • '.join(etapes))
    print(f"{info.get('launcher', '?')} • clé {dernier['dongle'] or 'aucune'} • ligne numérotée {'oui' if dernier.get('serial_numbered') else 'non'} • octets reçus {dernier.get('serial_rx', '?')}"
          f" • pertes rattrapées {trous}, trames abîmées {dernier.get('serial_damaged', '?')} • décrochages {n}, {dernier.get('losses', 0)} depuis l'allumage ({dernier.get('last_loss') or 'aucun'})")
    print(f"enceinte {s['name'] or 'aucune'} : {temps['playing']:.0f} s avec le son, {temps['connected']:.0f} s sans, sur {time.time() - debut:.0f} • coupures {len(coupures)}, dont {radio} sans que la clé décroche"
          f" • raisons radio {' '.join(f'{r:#04x}' for r in raisons) or 'aucune'} • {s['error'] or 'pas d’erreur'}")
    print(f"manettes : {manettes(dernier)} • appairages {essais} • {'; '.join(erreurs) or 'pas d’erreur'}")
    try:
        r = json.loads(bt('radio'))
        print(f"radio : puissance {r.get('tx_dbm', '?')} dBm • signal {r.get('rssi', '?')} • {r.get('channels', '?')} canaux • Wi-Fi canal {r.get('wifi_channel', '?')}")
    except (Arret, ValueError): pass
    if len(releves) > 2:
        i, k, m = (sum(x) / len(releves[1:]) for x in zip(*releves[1:]))
        print(f'jeu : {i:.1f} images/s • {k:.0f} Kio par image • réception {m:.1f} ms • {k * 8.192 / max(m, .1):.1f} Mbit/s ({len(releves) - 1} relevés)')
    else: print('jeu : aucune image mesurée')
    if n or coupures or erreurs or arret or not bon or any('échec' in x for x in etapes): print('Journal :', *(journal or ['vide']), sep='\n  ')
    cause = dernier.get('last_loss', '')
    if arret: c = arret + '.'
    elif 'serial_numbered' not in dernier and 'ESP32' in dernier['dongle']: c = "ce launcher est trop ancien : relance la même commande sans « suivi » à la fin."
    elif not dernier['dongle'] and not n: c = "aucune clé Bluetooth reconnue. Débranche l'Atom, rebranche-le, puis recommence."
    elif 'ESP32' in dernier['dongle'] and not dernier.get('serial_numbered') and dernier['running']: c = "l'Atom n'a pas encore le programme 1.1.0 : flashe-le, puis recommence."
    elif n: c = f"la clé a décroché {n} fois. " + ("Son alimentation est trop faible." if 'supply' in cause else "Son alimentation a été coupée un instant." if 'power was cut' in cause else
              "Elle s'est débranchée, ou l'USB l'a coupée." if cause == 'unplugged' else "Son programme a planté." if 'crashed' in cause else "Sa liaison ne donnait plus rien.")
    else:
        c = f"la clé tient ({f'{trous} perte' + 's' * (trous > 1) + ' sur sa ligne, rattrapée' + 's' * (trous > 1) if trous else 'aucune perte sur sa ligne'})."
        if radio: c += f" L'enceinte s'est coupée {radio} fois quand même : " + ("signal radio trop faible, appuie une fois sur le bouton de l'Atom." if 8 in raisons else "la coupure est entre l'enceinte et la clé.")
        elif bon: c += f" Le son tient : {bon:.0f} secondes, aucune coupure."
        elif s['name'] and s['on']: c += f" L'enceinte ne s'est pas connectée ({s['error'] or ENCEINTE.get(s['state'], s['state'])})."
        if any(p['connected'] for p in dernier['pads']): c += ' La manette est connectée.'
        elif essais or any('échec' in x for x in etapes) and erreurs: c += f" La manette ne s'est pas connectée ({erreurs[-1] if erreurs else 'pas de message'})."
    print('CONCLUSION :', c)

def guide():
    if not maj(): return 1
    etape('1. Enceinte', False)
    etape('2. Manette', True)
    print('\n=== 3. Mesure ===')
    jeu = not demander("Lance un jeu sur l'écran, avec du son. Quand il tourne, appuie sur Entrée. N puis Entrée pour finir sans jeu : ").startswith('n')
    suivi(DUREE if jeu else min(DUREE, 10))
    return 0

try: lier()
except (DevLinkError, OSError, ValueError) as e:
    sys.exit(f"Le P4 ne répond pas à DevLink : {e}\nSi l'écran est allumé et DevLink activé, débranche son alimentation 10 secondes, puis recommence.")
dire(f"{info.get('board_name', '?')} • launcher {info.get('launcher', '?')}")
threading.Thread(target=lire, daemon=True).start()
code = 0
try: code = guide() if mode == 'guide' else suivi(DUREE)
except Arret as x:
    print(f"\nCONCLUSION : {x}.", *(['étapes : ' + ' • '.join(etapes)] if etapes else []), 'Journal :', *(journal or ['vide']), sep='\n  '); code = 1
except KeyboardInterrupt: print('\nArrêt demandé.', ' • '.join(etapes)); code = 1
dl.close()
sys.exit(code or 0)
PY
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
# l'utilisateur du conteneur n'est pas root : il doit pouvoir lire ce dossier
: > "$W/journal"; chmod 755 "$W"; chmod 644 "$W"/*
docker logs -f --since 1s PortallRetro >> "$W/journal" 2>&1 & suivi=$!
# Ctrl+C : la surveillance s'arrête et donne son résultat, ce script l'attend
trap : INT
clavier=-i; [ -t 0 ] && [ -t 1 ] && clavier=-it
docker run --rm $clavier --network host -e PAPP_DEVLINK_TOKEN -e PYTHONUTF8=1 -v "$W:/w:ro" --entrypoint python3 "$image" -B -u /w/bluetooth.py "$ip" "$mode" 2>&1
code=$?
unset PAPP_DEVLINK_TOKEN
kill "$suivi" 2>/dev/null
rm -f "$W/papp_dev.py" "$W/bluetooth.py" "$W/launcher.bin" "$W/journal"; rmdir "$W"
exit $code
