#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 youkorr
"""PortallOS on this PC: main/ unchanged on maquette.cpp, with PortallRetro's real server code and a moving picture
in place of RetroArch.
  maquette.py <work folder>              builds everything, then runs every scenario at once
  maquette.py <work folder> <scenario>   one of them, already built
Needs g++, libjpeg's header and Pillow."""
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

ICI = Path(__file__).resolve().parent
OS = ICI.parent.parent
DEPOT = OS.parent
la = Path(sys.argv[1]).resolve()


# ── Build ─────────────────────────────────────────────────────────────────
def fabrique():
    faux = la / 'faux'
    main = [OS / 'main' / n for n in ('app_main.cpp', 'banc.cpp', 'debit.cpp', 'ecran.cpp', 'essai.cpp', 'etat.cpp', 'image.cpp', 'jpeg.cpp',
                                      'manettes.cpp', 'pad.cpp', 'reglages.cpp', 'retro.cpp', 'son.cpp', 'ui/pages.cpp',
                                      'ui/polices.cpp', 'ui/toile.cpp')]
    dossiers = [OS / 'main', OS / 'components/usb_bluetooth', OS / 'components/esphome/include', DEPOT / 'client']
    # Every other header main/ asks for is ESP-IDF's: here, all of them are faux.h.
    for f in [*main, *(OS / 'main').glob('*.h'), *(OS / 'components/usb_bluetooth').glob('*.h'),
              *(OS / 'components/esphome/include').rglob('*.h')]:
        for nom in re.findall(r'^#include "([^"]+)"', f.read_text(), re.M):
            if not any((d / nom).is_file() for d in [f.parent, *dossiers]):
                (faux / nom).parent.mkdir(parents=True, exist_ok=True)
                (faux / nom).write_text('#pragma once\n#include "%s"\n' % (ICI / 'faux.h'))
    version = (OS / 'version.txt').read_text().split()[0]
    retro = (DEPOT / 'client/retro/version.txt').read_text().split()[0]
    # PILES=1: the stacks as they are, for the "piles" order; the sanitizers make them several times bigger.
    garde = [] if os.getenv('PILES') else ['-fsanitize=address,undefined', '-fno-sanitize-recover=undefined']
    commun = ['g++', '-std=gnu++17', '-O2', '-g', '-Wall', '-Wextra', '-Wno-unused-parameter',
              '-Wno-missing-field-initializers', *garde,
              *[f'-I{d}' for d in dossiers], f'-I{faux}', f'-I{ICI}', f'-DPAPP_APP_VERSION="{retro}"']
    app = ['-Dmain=retro_main', '-DPG_RETRO', '-DPG_ONE', '-DPG_AUTO', '-DPG_PAD']
    a_faire = [([*commun, '-c', f], f.stem) for f in main]
    a_faire += [([*commun, '-c', OS / 'components/usb_bluetooth/hid_descriptor.cpp'], 'hid_descriptor'),
                ([*commun, *app, '-c', DEPOT / 'client/main.cpp'], 'client'),
                ([*commun, '-DMAQUETTE', f'-DVERSION="{version}"', '-c', ICI / 'maquette.cpp'], 'maquette')]
    objets, en_cours, rate = [la / f'{nom}.o' for _, nom in a_faire], [], False
    for commande, nom in a_faire:
        while len(en_cours) >= (os.cpu_count() or 2):
            rate |= en_cours.pop(0).wait() != 0
        en_cours.append(subprocess.Popen([*map(str, commande), '-o', str(la / f'{nom}.o')]))
    rate |= any([p.wait() for p in en_cours])
    if rate:
        sys.exit('compilation ratée')
    subprocess.run(['ld', '-r', '-b', 'binary', '-z', 'noexecstack', '-o', str(la / 'heros.o'), 'heros.jpg'], cwd=OS / 'main/ui', check=True)
    subprocess.run(['g++', *garde, *map(str, objets), str(la / 'heros.o'), '-ljpeg', '-lpthread', '-o', str(la / 'portallos')],
                   check=True)
    subprocess.run([sys.executable, '-B', str(DEPOT / 'console/portallretro/package.py'), '--stage', str(la / 'serveur')],
                   check=True, stdout=subprocess.DEVNULL)


if len(sys.argv) == 2:
    la.mkdir(parents=True, exist_ok=True)
    fabrique()
    noms = ['partie', 'comparaison', 'premier', 'sans_reseau', 'coupures', 'seul', 'doigt', 'cles', 'plantages',
            'banc', 'debit', 'debit_autre', 'debit_usb', 'debit_programme', 'debit_court', 'oublie', 'vitesse', 'internet',
            'serveurs']
    t = time.monotonic()
    courent = [(n, subprocess.Popen([sys.executable, '-B', __file__, str(la), n])) for n in noms]
    rates = [n for n, p in courent if p.wait()]
    print('maquette :', 'tout est bon' if not rates else 'raté : ' + ', '.join(rates), f'({time.monotonic() - t:.0f} s)')
    sys.exit(bool(rates))

# ── The server, as on Tower, without RetroArch ────────────────────────────
sys.path.insert(0, str(la / 'serveur'))
from PIL import Image, ImageChops, ImageDraw  # noqa: E402
import app  # noqa: E402
import salon  # noqa: E402
import speed  # noqa: E402
import transport  # noqa: E402
from covers import Covers  # noqa: E402
from shelf import Shelf  # noqa: E402
from sound import PCM  # noqa: E402


class Son(PCM):
    """The server's own, fed on time in place of RetroArch."""
    def __init__(self):
        super().__init__()
        self.next = 0
        threading.Thread(target=self.nourrit, daemon=True).start()

    def nourrit(self):
        t = time.monotonic()
        while True:
            t += .02
            time.sleep(max(0, t - time.monotonic()))
            self.packets.append(b'\x40\x10' * 1920)


class Jeu:
    """A picture that moves in place of RetroArch, with sound: red at the top left, green at the bottom right."""
    vues = []

    class process:
        pid = 1
        poll = staticmethod(lambda: None)

    def __init__(self, data, size):
        self.size, self.paused, self.audio, self.k, self.sound_enabled = size, False, Son(), 0, True
        self.bruit = Image.effect_noise(size, 40).convert('RGB')

    def start(self, game):
        self.started = time.monotonic()

    def stop(self):
        pass
    close = stop

    def pause(self, on):
        self.paused = on

    def keys(self, *a):
        Jeu.vues.append((time.monotonic(), str(a)))

    def frame(self):
        self.k += 1
        im = self.bruit.copy()
        d = ImageDraw.Draw(im)
        w, h = self.size
        d.rectangle((0, 0, 60, 60), 'red')
        d.rectangle((w - 61, h - 61, w - 1, h - 1), 'lime')
        d.rectangle((self.k * 7 % w, h // 2, self.k * 7 % w + 60, h // 2 + 40), 'yellow')
        return im


salon.SoundRetro = Jeu
salon.select_core = lambda game, *a: (game, '')


def commence(s):
    s.retro.start(s.pending)
    s.game, s.pending, s.shortcuts, s.tracked, s.show_pad = s.pending, None, time.monotonic() + 4, True, False


app.Session.launch = commence
app.DATA = la / f'donnees-{sys.argv[2]}'
app.DATA.mkdir(exist_ok=True)


class Serveur:
    def __init__(self, port, petit):
        livres = Shelf(app.DATA / 'jeux', app.DATA)
        livres.cfg.update(small=petit, audio=True)
        self.fin = []
        self.prise = socket.create_connection(('127.0.0.1', port), 3)

        def court():
            try:
                salon.serve(self.prise, livres, Covers(app.DATA))
            except Exception as e:  # noqa: BLE001
                self.fin.append(repr(e))
        self.fil = threading.Thread(target=court, daemon=True)
        self.fil.start()

    def coupe(self):
        try:
            self.prise.shutdown(2)
        except OSError:
            pass
        self.fil.join(8)
        self.prise.close()


# ── The board ─────────────────────────────────────────────────────────────
ratees = []


def verifie(oui, quoi):
    if not oui:
        ratees.append(quoi)
        print(f'  RATE {sys.argv[2]} : {quoi}', flush=True)


class Carte:
    def __init__(self, *mots, wifi='ssid=Maison\r\npassword=un secret \r\n', garde=False):
        self.d, self.verrou = la / f'carte-{sys.argv[2]}', threading.Lock()
        (self.d / 'sd/config').mkdir(parents=True, exist_ok=True)
        if not garde:
            for f in [*self.d.glob('nvs.*'), *self.d.glob('rtc.bin')]:
                f.unlink()
        (self.d / 'sd/config/wifi.txt').write_bytes(wifi.encode())
        self.journal = open(la / f'{sys.argv[2]}.log', 'a' if garde else 'w')
        self.p = subprocess.Popen([str(la / 'portallos'), str(self.d), *mots], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=self.journal, text=True)

    def dit(self, ordre):
        with self.verrou:                        # a scenario may have a thread of its own for Tower
            self.p.stdin.write(ordre + '\n')
            self.p.stdin.flush()
            return self.p.stdout.readline().strip()

    def photo(self, nom):
        self.dernier = self.dit(f'photo {nom}').split()
        im = Image.open(self.d / f'{nom}.ppm').convert('RGB')
        im.save(la / f'{sys.argv[2]}-{nom}.png')
        return im

    def bouton(self, *noms, tenu=.08):
        for n in noms:
            self.dit('bouton ' + n)
            time.sleep(tenu)
            self.dit('bouton rien')
            time.sleep(.08)

    def touche(self, x, y, tenu=.08):
        self.dit(f'doigts {x} {y}')
        time.sleep(tenu)
        self.dit('doigts')
        time.sleep(.08)

    def attend(self, quoi, test, s):
        fin = time.monotonic() + s
        while time.monotonic() < fin:
            if test():
                return True
            time.sleep(.1)
        verifie(False, f'{quoi} : pas en {s} s')
        return False

    def port(self):
        self.attend('annonce', lambda: self.dit('port') != 'aucun', 8)
        mots = self.dit('port').split()
        verifie(mots[:3] == ['PG1', 'PAD', '12131415'], f'annonce {mots}')
        return int(mots[3])

    def compte(self):
        return list(map(int, self.dit('compte').split()))

    def sert(self, petit, jeu=True):
        s = Serveur(self.port(), petit)
        time.sleep(1.5)
        if jeu:
            self.bouton('a')
            time.sleep(2)
        verifie(not s.fin, f'session : {s.fin}')
        return s

    def cadence(self, secondes=3):
        a, t = self.compte(), time.monotonic()
        time.sleep(secondes)
        b, t = self.compte(), time.monotonic() - t
        return (b[0] - a[0]) / t, (b[1] - a[1]) / t

    def fautes(self, ordre='fautes'):
        verifie(self.dit(ordre) == '0', f'fautes, voir {sys.argv[2]}.log')

    def redemarre(self, s, quoi, x=None, y=None):
        """It restarts within `s` seconds, by itself or by the button at x, y; it says how long it took."""
        self.fautes()
        if x is not None:
            self.dit(f'doigts {x} {y}')
            time.sleep(.08)
            self.p.stdin.write('doigts\n')
            self.p.stdin.flush()
        t = time.monotonic()
        try:
            code = self.p.wait(s)
        except subprocess.TimeoutExpired:
            return verifie(False, f'{quoi} : ne redemarre pas')
        verifie(code == 42 and 'REDEMARRE aucune' in self.p.stdout.read(), f'{quoi} : code {code}')
        return time.monotonic() - t

    def ferme(self):
        if os.getenv('PILES'):
            print('  piles', sys.argv[2], self.dit('piles'), flush=True)
        self.fautes()
        self.p.stdin.close()
        verifie(self.p.wait(10) == 0, f'code {self.p.returncode}')


def pareil(a, b, zone, quoi, seuil=8):
    d = ImageChops.difference(a.crop(zone), b.crop(zone)).convert('L').point(lambda v: 255 if v > seuil else 0)
    verifie(d.getbbox() is None, f'{quoi} : differe en {d.getbbox()}')


def a_l_endroit(im, quoi):
    rouge, vert = im.getpixel((5, 50)), im.getpixel((1015, 560))
    if quoi == 'barre':
        vert = (0, 255, 0)
    verifie(rouge[0] > 170 and rouge[1] < 90 and vert[1] > 170 and vert[0] < 90, f'{quoi} : {rouge} et {vert}')


def accueil(c):
    c.attend('Wi-Fi', lambda: 'connecte' in c.dit('page /etat') and 'pas connecte' not in c.dit('page /etat'), 6)
    time.sleep(.4)
    return c.photo('accueil')


# ── The scenarios ─────────────────────────────────────────────────────────
def partie():
    """Home, a game at panel size, the bar, the line, the server gone, a smaller picture, home again; twice."""
    c = Carte()
    time.sleep(.7)
    c.photo('demarrage')
    verifie(c.dernier == ['YUV', 'lumiere', '80'], f'au demarrage {c.dernier}')
    un = accueil(c)
    avant = c.compte()
    c.bouton('a')
    c.port()
    time.sleep(1)
    attente = c.photo('attente')
    verifie(c.cadence(1.5)[0] < 2, 'l’attente se redessine sans cesse')
    s = c.sert(False)
    im = c.photo('jeu')
    a_l_endroit(im, 'jeu')
    verifie(c.dernier[0] == 'YUV', 'jeu pas en YUV')
    images, _ = c.cadence()
    verifie(images > 20, f'{images:.1f} images/s')
    # The bar, by the pad: the game must not see what is pressed there.
    c.bouton('home')
    time.sleep(.5)
    barre = c.photo('barre')
    a_l_endroit(barre, 'barre')
    verifie(ImageChops.difference(barre.crop((0, 488, 1024, 600)), im.crop((0, 488, 1024, 600))).getbbox() is not None, 'pas de barre')
    Jeu.vues.clear()
    c.bouton('droite', 'droite', 'a')
    time.sleep(1.3)
    vues = {v for _, v in Jeu.vues}
    verifie(len(vues) == 1, f'le jeu voit les touches de la barre : {vues}')
    c.photo('ligne')
    c.bouton('b')
    time.sleep(.3)
    pareil(c.photo('ligne2'), im, (970, 545, 1020, 595), 'le jeu sous la barre', 40)
    Jeu.vues.clear()
    c.bouton('b')
    time.sleep(.2)
    verifie(len({v for _, v in Jeu.vues}) > 1, 'le jeu ne voit plus la manette')
    c.dit('son')
    time.sleep(3)
    son = list(map(int, c.dit('son').split()))
    verifie(son[0] > 500000 and son[1:3] == [0, 0] and 14000 < son[3] < 30000 and son[5] == 17640, f'son {son}')
    # Tower goes away: the app waits again, and the next session is a small one.
    s.coupe()
    time.sleep(1.2)
    encore = c.photo('attente2')
    pareil(encore, attente, (0, 60, 1024, 600), 'attente')
    s = c.sert(True)
    im = c.photo('fluide')
    a_l_endroit(im, 'fluide')
    verifie(c.dernier[0] == 'RGB', 'fluide pas en RGB')
    c.dit('son')
    petites, _ = c.cadence()
    verifie(petites > 20, f'{petites:.1f} images/s en fluide')
    son = list(map(int, c.dit('son').split()))
    verifie(son[1:3] == [0, 0], f'son en fluide {son}')
    # The end, from the bar, by its last button.
    c.bouton('home')
    time.sleep(.3)
    c.photo('barre2')
    c.bouton('droite', 'droite', 'droite', 'droite', 'a')
    c.attend('fin de partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    s.coupe()
    time.sleep(1)
    deux = c.photo('retour')
    verifie(c.dernier[0] == 'YUV', 'pages pas en YUV')
    pareil(deux, un, (660, 88, 1024, 500), 'accueil au retour')
    verifie(c.compte()[2] == 3, f'changements de format : {c.compte()[2]}')      # the start, the small game, home
    apres = c.compte()
    verifie(apres[4:] == avant[4:], f'files et taches : {avant} puis {apres}')
    verifie(apres[3] <= avant[3] + 1, f'memoire : {avant} puis {apres}')
    # Again: the app starts from what the first run left. Out of its waiting screen, by fingers.
    c.bouton('a')
    time.sleep(1)
    c.port()
    c.dit('doigts 200 200 400 200 600 200 800 200')
    time.sleep(.2)
    c.dit('doigts')
    time.sleep(.3)
    c.photo('barre3')
    c.touche(500, 300)                           # beside the bar: closed
    s = c.sert(False)
    a_l_endroit(c.photo('jeu2'), 'jeu2')
    c.dit('doigts 200 200 400 200 600 200 800 200')
    time.sleep(.2)
    c.dit('doigts')
    time.sleep(.3)
    a_l_endroit(c.photo('barre4'), 'barre')
    c.touche(930, 545)
    c.attend('fin de la deuxieme partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    s.coupe()
    time.sleep(.5)
    fin = c.compte()
    verifie(fin[3:] == apres[3:], f'restes : {apres} puis {fin}')
    # Nothing secret in what the house can read.
    journal, etat = c.dit('page /journal'), c.dit('page /etat')
    for mot in ('Maison', 'un secret', '12131415', '12:13:14:15'):
        verifie(mot.lower() not in (journal + etat).lower(), f'« {mot} » se lit')
    verifie(len(journal) > 500, 'journal vide')
    (la / 'etat.txt').write_text(etat.replace('\\n', '\n'))
    c.ferme()
    print(f'  partie : {images:.0f} images/s, {petites:.0f} en fluide, son {son}', flush=True)


def comparaison():
    c = Carte()
    accueil(c)
    c.bouton('a')
    s = c.sert(False)
    c.bouton('home')
    time.sleep(.2)
    c.bouton('droite', 'droite', 'droite', 'a')
    time.sleep(1.2)
    c.photo('etape1')
    silences, debut = 0, time.monotonic()
    while 'essai du son : avec' not in (etat := c.dit('page /etat')) and time.monotonic() - debut < 100:      # 1 s each
        silences += list(map(int, c.dit('son').split()))[3] == 0
        if silences == 3:
            c.photo('etape2')
    duree = time.monotonic() - debut
    c.photo('fini')
    verifie('essai du son : avec' in etat, 'pas de resultat')
    verifie(30 < silences < 42 and duree < 85, f'{silences} s sans son en {duree:.0f} s')
    trouve = re.findall(r'(?:avec|sans) ([\d.]+) Mbit/s, ([\d.]+) images/s', etat)
    verifie(len(trouve) == 2 and all(float(m) > 1 and float(i) > 15 for m, i in trouve), f'mesures {trouve}')
    c.dit('son')
    time.sleep(1)
    verifie(int(c.dit('son').split()[3]) > 0, 'le son ne revient pas')
    # Without the speaker, it says so.
    c.dit('enceinte 0')
    c.bouton('home')
    time.sleep(.2)
    c.bouton('droite', 'droite', 'droite', 'a')
    time.sleep(31)
    c.photo('sans_enceinte')
    c.bouton('home')
    time.sleep(.2)
    c.bouton('gauche', 'a')
    c.attend('fin de partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    s.coupe()
    c.ferme()
    print('  comparaison :', trouve, flush=True)


def premier():
    """Just installed: keep it, then ask for the other launcher."""
    c = Carte('essai')
    accueil(c)
    c.photo('question')
    verifie('pas encore garde' in c.dit('page /etat'), 'provisoire')
    c.touche(366, 427)
    time.sleep(1.2)
    c.photo('garde')
    verifie('pas encore garde' not in c.dit('page /etat'), 'garde')
    # The settings by finger: light by the slider, then the other launcher, asked twice.
    c.touche(826, 430)
    time.sleep(.3)
    c.photo('reglages')
    c.dit('doigts 250 160')
    time.sleep(.1)
    c.dit('doigts 400 160')
    time.sleep(.1)
    c.dit('doigts')
    time.sleep(.3)
    c.photo('lumiere')
    verifie(c.dernier[2] != '80', f'lumiere {c.dernier}')
    lumiere = c.dernier[2]
    time.sleep(2.5)
    verifie((c.d / 'nvs.pos.lumiere').read_text() == lumiere, 'lumiere pas gardee')
    c.touche(760, 465)
    time.sleep(.3)
    c.photo('sur')
    c.fautes()
    c.dit('doigts 760 465')
    time.sleep(.08)
    c.p.stdin.write('doigts\n')
    c.p.stdin.flush()
    mot = c.p.stdout.readline().strip()
    if mot == 'ok':
        mot = c.p.stdout.readline().strip()
    verifie(mot == 'REDEMARRE autre', mot)
    verifie(c.p.wait(10) == 42, 'code')
    # The next start finds the light it left.
    c = Carte(garde=True)
    time.sleep(.8)
    c.photo('ensuite')
    verifie(c.dernier[2] == lumiere, f'lumiere {c.dernier} au lieu de {lumiere}')
    c.ferme()


def seul():
    """No other launcher in the flash: it says so and stays. Opens PortallRetro by itself."""
    c = Carte('seul')
    accueil(c)
    c.touche(826, 430)
    c.touche(300, 348)                           # PortallRetro at the start
    time.sleep(.3)
    c.photo('auto')
    c.touche(760, 465)
    time.sleep(.3)
    c.touche(760, 465)
    time.sleep(.5)
    c.photo('message')
    time.sleep(2.5)
    verifie((c.d / 'nvs.pos.auto').read_text() == '1', 'auto pas garde')
    c.touche(760, 398)
    c.fautes()
    c.dit('doigts 760 398')
    time.sleep(.08)
    c.p.stdin.write('doigts\n')
    c.p.stdin.flush()
    mot = c.p.stdout.readline().strip()
    if mot == 'ok':
        mot = c.p.stdout.readline().strip()
    verifie(mot == 'REDEMARRE aucune', mot)
    c = Carte(garde=True)
    c.port()                                     # by itself
    time.sleep(.5)
    c.photo('ouvert')
    c.ferme()


def sans_reseau():
    c = Carte('sanscarte')
    time.sleep(1.5)
    c.photo('accueil')
    c.bouton('a')
    time.sleep(2)
    c.photo('wifi')
    time.sleep(20)                               # what the app gives the Wi-Fi to come
    c.photo('retour')
    c.ferme()


def coupures():
    """The Wi-Fi, then the pad and the dongle go away in the middle of a game."""
    c = Carte()
    accueil(c)
    c.bouton('a')
    s = c.sert(False)
    c.dit('wifi 0')
    s.coupe()
    time.sleep(1.5)
    c.photo('sans_wifi')
    c.dit('wifi 1')
    s = c.sert(False)
    a_l_endroit(c.photo('jeu'), 'jeu')
    c.dit('manette 0')
    time.sleep(1)
    a_l_endroit(c.photo('sans_manette'), 'jeu')
    c.dit('manette 1')
    c.dit('cle absente')
    time.sleep(1)
    a_l_endroit(c.photo('sans_cle'), 'jeu')
    c.dit('cle prete')
    time.sleep(.6)
    c.bouton('home')
    time.sleep(.3)
    c.bouton('gauche', 'a')
    c.attend('fin de partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    s.coupe()
    verifie('1 coupure' in c.dit('page /etat'), 'coupures')
    c.ferme()


def doigt():
    """Fingers reach the game, three of them held leave it, and many quick openings leave nothing behind."""
    c = Carte()
    accueil(c)
    avant = c.compte()
    for tour in range(4):
        c.touche(300, 400)
        time.sleep(.15 + .25 * tour)
        c.dit('doigts 200 200 400 200 600 200 800 200')
        time.sleep(.1)
        c.dit('doigts')
        time.sleep(.15)
        c.touche(930, 545)
        c.attend(f'fin {tour}', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
        time.sleep(.3)
    apres = c.compte()
    verifie(apres[3:] == avant[3:], f'restes : {avant} puis {apres}')
    c.touche(300, 400)
    s = c.sert(False, jeu=False)
    c.photo('menu')
    c.dit('doigts 512 300')
    time.sleep(.1)
    c.dit('doigts')
    time.sleep(1.5)
    c.photo('touche')
    c.dit('doigts 200 300 400 300 600 300')
    c.attend('trois doigts', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    c.dit('doigts')
    s.coupe()
    time.sleep(.5)
    c.photo('fin')
    c.ferme()


def cles():
    """Another dongle in the socket: the screen restarts for it, once, and never in the middle of a game."""
    c = Carte()
    accueil(c)
    verifie('ESP32 2.0.0, Bluetooth 4.2' in c.dit('page /etat') and '12 trou' in c.dit('page /etat'), 'cle dans /etat')
    c.dit('cle autre')                           # and out again: nothing happens
    time.sleep(2)
    c.photo('annonce')
    c.dit('cle absente')
    time.sleep(6)
    c.dit('cle autre')
    t = c.redemarre(8, 'une autre cle')
    verifie(t and t > 4, f'redemarre en {t} s, sans laisser lire')
    # It did not help: no second time, and the button is there.
    c = Carte('bloquee', garde=True)
    accueil(c)
    c.touche(826, 150)
    time.sleep(7)
    c.photo('bloquee')
    c.redemarre(3, 'le bouton', 266, 461)
    # In a game, it waits for the end of it.
    c = Carte(garde=True)
    accueil(c)
    c.bouton('a')
    s = c.sert(False)
    c.dit('cle autre')
    time.sleep(7)
    a_l_endroit(c.photo('en_jeu'), 'jeu')
    c.dit('doigts 200 200 400 200 600 200 800 200')
    time.sleep(.2)
    c.dit('doigts')
    time.sleep(.3)
    c.touche(930, 545)
    c.attend('fin de partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    s.coupe()
    c.redemarre(8, 'apres la partie')


def plantages():
    """Three crashes in a row and no other launcher: it starts without Bluetooth, until somebody asks for it again."""
    for fois in range(3):
        c = Carte('seul', 'plante', garde=fois > 0)
        accueil(c)
        etat = c.dit('page /etat')
        verifie(('coupee apres trois' in etat) == (fois == 2), f'demarrage {fois + 1} : {etat[:300]}')
        if fois < 2:
            c.ferme()
    c.photo('sans')
    c.touche(300, 400)                           # a game opens all the same
    s = c.sert(False, jeu=False)
    c.photo('jeu')
    c.dit('doigts 200 300 400 300 600 300')
    c.attend('trois doigts', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    c.dit('doigts')
    s.coupe()
    time.sleep(.5)
    c.touche(826, 150)
    time.sleep(.4)
    c.photo('page')
    c.redemarre(3, 'le bouton', 266, 461)
    c = Carte('seul', garde=True)
    accueil(c)
    verifie('cle prete' in c.dit('page /etat'), 'le Bluetooth ne revient pas')
    c.ferme()


# The measuring bench, with Tower's own command.
class Banc:
    def __init__(self, port):
        self.port = port

    def demande(self, ligne):
        with socket.create_connection(('127.0.0.1', self.port), 3) as s:
            s.sendall(ligne.encode() + b'\n')
            return s.recv(1000).decode().strip()

    def ouvert(self):
        try:
            return self.demande('etat').startswith('ok')
        except OSError:
            return False

    def carte(self, *mots, garde=True):
        c = Carte(*mots, str(self.port), garde=garde)
        if not garde:                            # « Mesures pendant le jeu »
            c.ferme()
            (c.d / 'nvs.pos.mesures').write_text('1')
            c = Carte(*mots, str(self.port), garde=True)
        accueil(c)
        return c

    def tower(self, *mots, pendant=None, garde=b'0\n'):
        """Runs the command and answers its one question. The board, what Tower prints"""
        nom = la / sys.argv[2]
        nom.with_suffix('.py').write_text(re.search(r"<<'PY'\n(.*?)\nPY\n", (DEPOT / 'downloads/PortallOS-debit.sh').read_text(), re.S)[1])
        c, debut, dite = self.carte(*mots, garde=False), time.monotonic(), False
        with open(nom.with_suffix('.txt'), 'w') as f:
            p = subprocess.Popen([sys.executable, '-B', '-u', str(nom.with_suffix('.py')), '127.0.0.1'], stdin=subprocess.PIPE, stdout=f,
                                 stderr=subprocess.STDOUT, env={**os.environ, 'PG_VITE': '.1', 'PG_BANC': str(self.port)})
            p.stdin.write(b'\n')                 # what a pasted command leaves behind it
            p.stdin.flush()
            while p.poll() is None and time.monotonic() < debut + 100:
                if not dite and 'Tape 1 et' in nom.with_suffix('.txt').read_text():
                    dite = True
                    p.stdin.write(garde)
                    p.stdin.flush()
                if pendant:
                    pendant(c, time.monotonic() - debut)
                time.sleep(.2)
            verifie(p.poll() is not None, 'la commande de Tower ne finit pas')
            p.poll() is None and p.kill()
        time.sleep(1.5)
        texte = nom.with_suffix('.txt').read_text()
        verifie(c.dit('usuel') == 'oui' and 'fenetre 32 ;' in c.dit('page /etat'), 'pas comme d’habitude apres')
        print(sys.argv[2], ':', texte.split('--- ')[-1], flush=True)
        return c, texte


def banc():
    """It is shut until the measures are on and while a game runs, and takes nothing else than what it knows."""
    b = Banc(5031)
    c = Carte('5031')
    accueil(c)
    verifie(not b.ouvert(), 'il ecoute sans les mesures')
    c.touche(826, 430)
    c.touche(300, 431)
    c.attend('le banc', b.ouvert, 5)
    c.photo('reglages')
    for faux in ('', 'son', 'son 2', 'son 1 1', 'recois 5', 'wifi 1 2 3', 'wifi 16 64 128', 'air 5 0 0', 'air 0 1 0', 'air 0 0 0 40', 'choisi 0 0 0', 'muet 3', 'dbm 40', 'etats', 'x' * 60):
        verifie(b.demande(faux) == 'non : quoi ?', f'« {faux} » : {b.demande(faux)}')
    verifie(c.dit('usuel') == 'oui', 'une demande fausse a change quelque chose')
    verifie('fenetre 32 ;' in c.dit('page /etat'), 'fenetre dans /etat')
    c.dit('enceinte 0')
    verifie(b.demande('son 1').startswith('non : pas d'), 'du son sans enceinte')
    c.dit('enceinte 1')
    for ligne in ('son 1', 'air 35 3 11', 'air 35 3 11 -20', 'muet 1', 'garde 0', 'dbm 11'):
        verifie(b.demande(ligne) == 'ok', ligne)
    verifie(c.dit('usuel') == 'non', 'rien n’a change')
    # A game opens in the middle of a measure.
    with socket.create_connection(('127.0.0.1', 5031), 3) as s:
        s.sendall(b'recois 20000\n' + bytes(2000))
        c.bouton('b')
        time.sleep(.3)
        c.touche(300, 400)
        verifie(s.recv(100).decode().startswith('non : un jeu'), 'la mesure ne s’arrete pas')
    c.attend('le banc se tait', lambda: not b.ouvert(), 5)
    time.sleep(.5)
    verifie(c.dit('usuel') == 'oui', 'le jeu ne trouve pas tout comme d’habitude')
    c.port()
    c.dit('doigts 200 200 400 200 600 200 800 200')
    time.sleep(.2)
    c.dit('doigts')
    time.sleep(.3)
    c.touche(930, 545)
    c.attend('fin de partie', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    c.attend('le banc revient', b.ouvert, 5)
    time.sleep(2.5)
    c.ferme()


def lignes(texte):
    """The measures of the table, in order: sans, avec, tout sauf la radio..."""
    return [n.strip() for n in re.findall(r"^(\S.{19})[ \d,]{6} +\d+ kbit/s +\d+ kbit/s", texte, re.M)]


SANS, AVEC, MUET, SEUL = 'sans le son', 'avec le son', 'tout sauf la radio', 'son fabriqué seul'


def debit():
    """The dongle's radio being to blame, and one that lets itself be told: it is, that is kept, and undone afterwards."""
    b = Banc(5032)
    c, texte = b.tower('radio', 'csr', garde=b'\nquoi\n1\n')
    fin = texte.split('CONCLUSION')[-1]
    verifie(lignes(texte) == [SANS, AVEC, MUET, AVEC, MUET, SANS] + ['clé moins forte', 'les trois'] * 2 + [AVEC], texte)
    verifie("c'est l'émission radio" in fin and 'Remède trouvé : la clé émet moins fort. ' in fin and "C'est gardé" in fin, texte)
    verifie(c.dit('choix') == '0 0 0 -20', c.dit('choix'))
    time.sleep(2.5)                              # on the flash, two seconds after
    c.ferme()
    c = b.carte('radio', 'csr')
    verifie(c.dit('choix') == '0 0 0 -20', 'oublie au redemarrage : ' + c.dit('choix'))
    c.attend('le banc', b.ouvert, 5)
    r = subprocess.run([sys.executable, '-B', str(la / 'debit.py'), '127.0.0.1', 'normal'], capture_output=True, text=True,
                       env={**os.environ, 'PG_BANC': str(b.port)}, timeout=30)
    verifie(r.returncode == 0 and 'comme au début' in r.stdout and c.dit('choix') == '0 0 0 0', r.stdout + r.stderr)
    c.ferme()


def debit_autre():
    """The radio again, of a dongle that has nothing to say of its strength; what helps is not wanted."""
    c, texte = Banc(5036).tower('radio')
    fin = texte.split('CONCLUSION')[-1]
    verifie(lignes(texte) == [SANS, AVEC, MUET, AVEC, MUET, SANS] + ['loin du canal', 'loin, allégé'] * 2 + [AVEC], texte)
    verifie("c'est l'émission radio" in fin and 'évite le canal du Wi-Fi et le son est allégé' in fin, texte)
    verifie(c.dit('choix') == '0 0 0 0', c.dit('choix'))
    c.ferme()


def debit_usb():
    """The USB's work being to blame."""
    c, texte = Banc(5037).tower('usb', 'csr')
    fin = texte.split('CONCLUSION')[-1]
    verifie(lignes(texte) == [SANS, AVEC, MUET, AVEC, MUET, SANS, SEUL, SEUL], texte)
    verifie("en cause, pas la radio" in fin and "c'est donc le travail de l'USB" in fin and 'Remède' not in fin, texte)
    c.ferme()


def debit_programme():
    """The rest of the program being to blame; the speaker is away at first, and gone for a moment."""
    def enceinte(c, t):
        c.dit(f'enceinte {int(not (t < 4 or 12 < t < 15))}')
    c, texte = Banc(5035).tower('programme', pendant=enceinte)
    fin = texte.split('CONCLUSION')[-1]
    verifie(lignes(texte) == [SANS, AVEC, MUET, AVEC, MUET, SANS, SEUL, SEUL], texte)
    verifie("en cause, pas la radio" in fin and "fabriquer le son suffit" in fin and 'Remède' not in fin, texte)
    c.ferme()


def debit_court():
    """Nothing to blame."""
    c, texte = Banc(5033).tower()
    fin = texte.split('CONCLUSION')[-1]
    verifie(lignes(texte) == [SANS, AVEC, MUET, AVEC, MUET, SANS] and 'ne freine presque pas' in fin and 'Remède' not in fin, texte)
    c.ferme()


def oublie():
    """Tower goes away in the middle, the window on trial: a minute later the screen is as usual by itself."""
    b = Banc(5034)
    c = b.carte(garde=False)
    c.attend('le banc', b.ouvert, 5)
    verifie(b.demande('wifi 16 64 64') == 'ok', 'wifi')
    verifie(c.p.wait(5) == 42, 'ne redemarre pas')
    c = b.carte()
    c.attend('le banc', b.ouvert, 5)
    verifie("fenetre 64 (a l'essai)" in c.dit('page /etat'), 'fenetre 64')
    verifie(b.demande('son 1') == 'ok', 'son')
    t = c.redemarre(75, 'oublie')
    verifie(t and 55 < t < 70, f'au bout de {t} s')
    c = b.carte()
    verifie('fenetre 32 ;' in c.dit('page /etat') and c.dit('usuel') == 'oui', 'pas comme d’habitude')
    c.ferme()


# The speed test's page: its two buttons, or the one that stops; what it can be up to.
TOWER, INTERNET, ARRETE = (139, 446), (317, 446), (228, 446)
REPOS, CHERCHE, DELAI, RECOIT, ENVOIE, ENCEINTE, FINI, PERSONNE, ANCIEN, COUPE = range(10)


def mesure(c, mot):
    """Mbit/s in, out, ms; nothing if there is no such line"""
    x = re.search(f'test de debit : {mot} ([0-9.]+) Mbit/s recus, ([0-9.]+) envoyes, delai ([0-9.]+) ms', c.dit('page /etat'))
    return list(map(float, x.groups())) if x else []


class Public:
    """A public test server: what it should be ("tout"), or one that says yes before it has read anything ("presse"),
    sends to https ("ailleurs"), never answers ("sourd"), has little to give ("avare"), refuses what is sent to it
    ("lecteur"), or cuts the line ("brusque")."""
    HOTES = ('speed.cloudflare.com', 'speedtest.tele2.net', 'scaleway.testdebit.info')
    DEMANDES = (('GET /__down?bytes=50000000', 'POST /__up'), ('GET /10GB.zip', 'PUT /upload.php'), ('GET /10G/10G.iso', 'PUT /'))

    def __init__(self, c, n, comment='tout', mbits=0, ms=15):
        self.n, self.comment, self.mbits, self.vus, self.ligne = n, comment, mbits, [], threading.Lock()
        self.prise = socket.socket()
        self.prise.setsockopt(socket.SOL_SOCKET, socket.SO_RCVBUF, 32 << 10)       # or a slow one looks fast from here
        self.prise.bind((f'127.0.1.{n + 1}', 0))
        self.prise.listen(32)
        c.dit(f'nom {self.HOTES[n]} {ms} 127.0.1.{n + 1} {self.prise.getsockname()[1]}')
        threading.Thread(target=self.ecoute, daemon=True).start()

    def ecoute(self):
        while True:
            threading.Thread(target=self.sert, args=(self.prise.accept()[0],), daemon=True).start()

    def sert(self, p):
        with p:
            try:
                p.settimeout(15)
                mot = b''
                while b'\r\n\r\n' not in mot:
                    x = p.recv(4096)
                    if not x:
                        return                   # called for the delay only
                    mot += x
                tete, _, corps = mot.partition(b'\r\n\r\n')
                self.vus.append(tete.decode())
                (self.donne if tete.startswith(b'GET') else self.prend)(p, len(corps))
            except OSError:
                pass

    def dit(self, p, code, suite=''):
        p.sendall(f'HTTP/1.1 {code}\r\nServer: faux\r\n{suite}Connection: close\r\n\r\n'.encode())

    def attend(self, n):
        if self.mbits:
            with self.ligne:                     # one for all who are there
                time.sleep(n * 8 / self.mbits / 1e6)

    def donne(self, p, _):
        if self.comment == 'sourd':
            return time.sleep(12)
        if self.comment == 'ailleurs':
            return self.dit(p, '301 Moved Permanently', f'Location: https://{self.HOTES[self.n]}/\r\nContent-Length: 0\r\n')
        reste = {'avare': 8 << 20, 'brusque': 1 << 20}.get(self.comment, 50_000_000)
        self.dit(p, '200 OK', f'Content-Type: application/octet-stream\r\nContent-Length: {reste}\r\n')
        while reste:
            n = min(reste, 16 << 10)
            p.sendall(b'0' * n)
            self.attend(n)
            reste -= n
        if self.comment == 'brusque':
            p.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack('ii', 1, 0))

    def prend(self, p, n):
        if self.comment == 'lecteur':
            return self.dit(p, '403 Forbidden', 'Content-Length: 0\r\n')
        if self.comment == 'presse':
            self.dit(p, '200 OK', 'Content-Length: 2\r\n')
            p.sendall(b'ok')
        while n < 50_000_000:
            x = p.recv(16 << 10)
            if not x:
                return
            verifie(not x.strip(b'\0'), f'autre chose que des octets vides : {x[:60]}')
            n += len(x)
            self.attend(len(x))
        self.dit(p, '200 OK', 'Content-Length: 0\r\n')

    def poli(self, quoi):
        """It was asked for what it has, by its name, and told nothing else."""
        recoit, envoie = self.DEMANDES[self.n]
        fin = f' HTTP/1.1\r\nHost: {self.HOTES[self.n]}\r\nUser-Agent: speedtest\r\n'
        ferme = 'Connection: close'
        attendu = [recoit + fin + ferme] + 4 * [envoie + fin + 'Content-Type: application/octet-stream\r\nContent-Length: 50000000\r\n' + ferme]
        verifie(self.vus == attendu, f'{quoi} : {self.vus}')


def internet():
    """The Internet test: beside Tower's figures, with a server in a hurry, elsewhere, on a slow line; stopped, left, and a
    game right behind it."""
    c = Carte('radio')
    accueil(c)
    avant = c.compte()
    c.touche(826, 344)
    ou = lambda: int(c.dit('debit').split()[0])

    def essai(quoi, nom, *serveurs, s=20):
        c.touche(*INTERNET)
        t = time.monotonic()
        time.sleep(1.2)                          # /etat is written once a second
        verifie(not mesure(c, '.*'), f'{quoi} : les chiffres d’avant sont restes')
        c.attend(quoi, lambda: ou() >= FINI, s)
        verifie(ou() == FINI, f'{quoi} : fini en phase {ou()}')
        verifie(c.dit('usuel') == 'oui', f'{quoi} : le son pas comme d’habitude')
        t = time.monotonic() - t
        time.sleep(1.2)
        c.photo(quoi)
        r = mesure(c, nom)
        print(f'  internet : {quoi}, {nom} {r}, {t:.0f} s', flush=True)
        return r

    a, b, d = Public(c, 0), Public(c, 1), Public(c, 2)
    r = essai('tout', 'Cloudflare')
    verifie(31 < r[0] < 35 and 27 < r[1] < 32 and r[2] < 20, f'tout {r}')
    a.poli('tout')
    a = Public(c, 0, 'presse', ms=0)
    r = essai('presse', 'Cloudflare')
    verifie(31 < r[0] < 35 and 27 < r[1] < 32, f'presse {r}')
    a.poli('presse')
    verifie(not b.vus and not d.vus, 'les autres serveurs ont servi pour rien')
    a = Public(c, 0, 'ailleurs')
    r = essai('ailleurs', 'Tele2')
    verifie(31 < r[0] < 35 and 27 < r[1] < 32, f'ailleurs {r}')
    b.poli('ailleurs')
    a = Public(c, 0, mbits=12)
    r = essai('lent', 'Cloudflare')
    verifie(10.5 < r[0] < 12.5 and 10.5 < r[1] < 12.8, f'lent {r}')
    # Stopped at any moment, it leaves nothing behind.
    a = Public(c, 0)
    for attente in (0, .4, 1.8, 6, 9):
        c.touche(*INTERNET)
        time.sleep(attente)
        phase = ou()
        c.touche(*ARRETE)
        t = time.monotonic()
        c.attend(f'arret apres {attente} s', lambda: ou() == REPOS, 2)
        verifie(time.monotonic() - t < .7, f'arret apres {attente} s : {time.monotonic() - t:.1f} s')
        time.sleep(1.2)
        verifie(not mesure(c, '.*') and c.dit('usuel') == 'oui', f'restes apres {attente} s, phase {phase}')
    c.photo('arrete')
    c.touche(*INTERNET)
    time.sleep(4)
    c.touche(49, 47)
    c.touche(300, 400)                           # at once
    s = c.sert(False, jeu=False)
    c.photo('jeu')
    c.dit('doigts 200 300 400 300 600 300')
    c.attend('trois doigts', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    c.dit('doigts')
    s.coupe()
    time.sleep(.5)
    fin = c.compte()
    verifie(fin[4:] == avant[4:], f'files et taches : {avant} puis {fin}')
    c.ferme()


def serveurs():
    """The Internet test when servers do not do as they should, or when there is no Internet."""
    c = Carte('radio')
    accueil(c)
    avant = c.compte()
    c.touche(826, 344)
    ou = lambda: int(c.dit('debit').split()[0])

    def essai(quoi, phase, s=25):
        c.touche(*INTERNET)
        t = time.monotonic()
        time.sleep(.2)
        c.attend(quoi, lambda: ou() >= FINI, s)
        t = time.monotonic() - t
        verifie(ou() == phase, f'{quoi} : fini en phase {ou()}')
        verifie(c.dit('usuel') == 'oui', f'{quoi} : le son pas comme d’habitude')
        time.sleep(1.2)
        c.photo(quoi)
        print(f'  serveurs : {quoi}, {t:.1f} s', flush=True)
        return t

    # Not one name: no Internet. The box says so at once, or says nothing.
    for h in Public.HOTES:
        c.dit(f'nom {h} 15 - 0')
    verifie(essai('sans-noms', PERSONNE) < 3, 'sans noms : trop long')
    for h in Public.HOTES:
        c.dit(f'nom {h} 7000 - 0')
    verifie(13 < essai('muet', PERSONNE) < 18, 'muet : pas la duree prevue')
    c.touche(*INTERNET)
    time.sleep(1)
    t = time.monotonic()
    c.touche(*ARRETE)
    c.attend('arret pendant la recherche', lambda: ou() == REPOS, 2)
    verifie(time.monotonic() - t < .7, 'arret pendant la recherche : trop long')
    time.sleep(7)                                # and the answer to that question comes to nobody
    # The first name comes too late, while the second is asked for: its address is not the second's.
    a, b, d = Public(c, 0, ms=6000), Public(c, 1, ms=2000), Public(c, 2)
    essai('tard', FINI)
    r = mesure(c, 'Tele2')
    verifie(r and 31 < r[0] < 35 and not a.vus and not d.vus, f'tard {r}, {a.vus}')
    b.poli('tard')
    for i in range(3):
        Public(c, i, 'ailleurs')
    essai('refus', ANCIEN)
    verifie(not mesure(c, '.*'), 'refus : des chiffres')
    # Not one takes what is sent: the first one's figures are worth something.
    for i in range(3):
        Public(c, i, 'lecteur')
    essai('lecteurs', FINI, 40)
    r = mesure(c, 'Cloudflare')
    verifie(r and 31 < r[0] < 35 and r[1] == 0, f'lecteurs {r}')
    Public(c, 0, 'sourd')
    Public(c, 1, 'brusque')
    d = Public(c, 2, 'avare')
    essai('avare', FINI)
    r = mesure(c, 'testdebit.info')
    verifie(r and 30 < r[0] < 36 and 27 < r[1] < 32, f'avare {r}')
    d.poli('avare')
    fin = c.compte()
    verifie(fin[3:] == avant[3:], f'restes : {avant} puis {fin}')
    c.ferme()


def vitesse():
    """The speed test: whole, without a speaker, an older Tower, nobody, stopped, left, and a game right behind it."""
    c, dits = Carte('radio'), []
    speed.print = lambda *a, **k: dits.append(' '.join(map(str, a)))

    def tower(ancien=False):
        """One visit, as Tower makes when it hears the screen"""
        fin = time.monotonic() + 6
        while True:
            try:
                prise = socket.create_connection(('127.0.0.1', c.port()), 3)
                break
            except OSError:
                if time.monotonic() > fin:
                    return dits.append('personne')
                time.sleep(.1)
        with prise:
            app.read(prise, 7) if ancien else salon.serve(prise, None, None)

    def bouton(**k):
        c.touche(*TOWER)
        fil = threading.Thread(target=tower, kwargs=k, daemon=True)
        fil.start()
        return fil

    def trouve(mot):
        return mesure(c, mot + ' le son')

    accueil(c)
    avant = c.compte()
    c.touche(826, 344)
    time.sleep(.3)
    c.photo('page')
    fil = bouton()
    time.sleep(.2)
    c.photo('cherche')
    time.sleep(5)
    c.photo('recoit')
    a, t = c.compte(), time.monotonic()
    time.sleep(2)
    images = (c.compte()[0] - a[0]) / (time.monotonic() - t)
    verifie(2 < images < 5, f'{images:.1f} images/s pendant la mesure')      # enough for a dial, and drawing has a cost
    c.attend('la mesure avec le son', lambda: trouve('avec'), 40)
    fil.join(3)
    time.sleep(.5)
    c.photo('fini')
    sans, avec = trouve('sans'), trouve('avec')
    verifie(31 < sans[0] < 35 and 27 < sans[1] < 32 and sans[2] < 20, f'sans {sans}')
    verifie(17 < avec[0] < 20 and 15 < avec[1] < 18 and avec[2] < 20, f'avec {avec}')
    verifie(len(dits) == 1 and 'avec le son Bluetooth' in dits[0] and 'canal 13' in dits[0], f'Tower : {dits}')
    print('  vitesse :', dits[0], flush=True)
    verifie(c.dit('usuel') == 'oui', 'le son pas comme d’habitude apres')
    apres = c.compte()
    verifie(apres[3:] == avant[3:], f'restes : {avant} puis {apres}')
    # No speaker: one column, half the time.
    c.dit('enceinte 0')
    dits.clear()
    fil, t = bouton(), time.monotonic()
    time.sleep(1)
    verifie(not trouve('sans'), 'les chiffres d’avant sont restes')
    c.attend('sans enceinte', lambda: trouve('sans') and not fil.is_alive(), 25)
    verifie(not trouve('avec') and 'avec le son' not in dits[0] and time.monotonic() - t < 18, f'sans enceinte : {dits}, {time.monotonic() - t:.0f} s')
    time.sleep(.4)
    c.photo('seul')
    c.dit('enceinte 1')
    # An older Tower hangs up; the test can be stopped at any moment, and leaving its page stops it.
    bouton(ancien=True).join(5)
    time.sleep(.8)
    c.photo('ancien')
    for attente in (0, 1.5, 4, 9):
        fil = bouton()
        time.sleep(attente)
        c.touche(*ARRETE)
        fil.join(8)
        verifie(not fil.is_alive(), f'pas arrete apres {attente} s')
        verifie(c.dit('usuel') == 'oui', f'le son pas comme d’habitude apres {attente} s')
        time.sleep(.4)                           # the button does what it says: until the page is drawn again, stop
    c.photo('arrete')
    fil = bouton()
    time.sleep(4)
    c.touche(49, 47)
    c.touche(300, 400)                           # at once
    fil.join(3)
    verifie(not fil.is_alive(), 'le test continue sans sa page')
    s = c.sert(False, jeu=False)
    c.photo('jeu')
    c.dit('doigts 200 300 400 300 600 300')
    c.attend('trois doigts', lambda: 'jeu : ferme' in c.dit('page /etat'), 8)
    c.dit('doigts')
    s.coupe()
    time.sleep(.5)
    # Nobody comes.
    c.touche(826, 344)
    c.touche(*TOWER)
    time.sleep(21)
    c.photo('personne')
    c.bouton('b')
    c.touche(826, 430)
    time.sleep(.3)
    c.photo('reglages')
    fin = c.compte()
    verifie(fin[4:] == avant[4:], f'files et taches : {avant} puis {fin}')
    c.ferme()


globals()[sys.argv[2]]()
print(('RATE ' if ratees else 'OK   ') + sys.argv[2], flush=True)
sys.exit(bool(ratees))
