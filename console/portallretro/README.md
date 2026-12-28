# PortallRetro • édition publique de PortallGames

PortallRetro affiche sur un écran ESP32-P4 ([P4 Launcher](https://github.com/giltal/ESP32_P4_Launcher)) des jeux
exécutés par des émulateurs open source sur une machine Linux x86-64 du même réseau local, avec Docker :
Unraid, Proxmox (VM ou conteneur LXC), Debian, Ubuntu ou un autre Linux.

**Aucun jeu, BIOS, logiciel système, clé ni licence de jeu n’est fourni.** Chaque joueur utilise ses propres
fichiers, obtenus légalement. Lire les [mentions légales](MENTIONS-LEGALES.md) et le
[tableau des licences](LICENCES.md) avant d’installer.

**English:** step-by-step guide in [INSTALL.md](INSTALL.md).

## Différences avec PortallGames

- Pas de PS Vita, de Xbox ni de Xbox 360.
- Aucun émulateur sous licence non commerciale : ClownMDEmu (Mega Drive, Mega-CD), Gearsystem (Master System,
  Game Gear, SG-1000) et MAME (arcade, Neo Geo) remplacent Genesis Plus GX et FinalBurn Neo.
- En plus : Atari 2600 (Stella), Atari 7800 (ProSystem), Atari Lynx (Handy), Atari ST (Hatari, avec EmuTOS
  si vous n’avez pas votre TOS) et Amiga (PUAE, avec AROS si vous n’avez pas de Kickstart).
- Saturn sans BIOS : sans BIOS personnel dans `roms/bios/saturn`, Yabause démarre le jeu avec son propre BIOS
  de remplacement (compatibilité moindre). Avec votre BIOS, Beetle Saturn reste utilisé. La variable Docker
  `PG_SATURN=beetle` ou `PG_SATURN=yabause` force l’un des deux.
- L’image est toujours construite à partir de Debian, sans reprendre une ancienne image PortallGames.
- Nom, image, conteneur, modèle et dossiers séparés : `portallretro:1.3`, `PortallRetro`,
  `/mnt/user/appdata/portallretro` et partage `PortallRetro` sur Unraid, `/opt/portallretro` ailleurs.
- L’image est construite sur la machine de chaque joueur : les émulateurs viennent directement de Libretro et
  PortallRetro n’en redistribue aucun binaire.

## Installation sur Unraid

Prérequis : Unraid x86-64 avec Docker, accès Internet pendant la construction, 8 Go libres dans Docker. Un GPU Intel est conseillé mais facultatif.

1. Installer l’application **PortallRetro** depuis le Store du P4 Launcher, l’ouvrir et noter les huit caractères
   affichés.
2. Dans Unraid, créer un partage **privé** nommé `PortallRetro`.
3. Enregistrer [PortallRetro.sh](../../downloads/PortallRetro.sh) dans `/mnt/user/appdata`, vérifier son
   empreinte SHA-256 avec celle publiée à côté, puis exécuter en root :

   ```bash
   bash PortallRetro.sh installer
   ```

   Le script télécharge les émulateurs depuis Libretro et Debian, construit l’image, la teste avec des programmes originaux, puis crée le
   modèle. Si un émulateur n’est pas publié, il s’arrête sans rien créer.
4. **Docker → Ajouter un conteneur → PortallRetro**, saisir les huit caractères affichés par l’app dans le champ
   **ID écran / Screen ID**, puis **Appliquer**. Pour changer d’écran plus tard : **Modifier**, nouvel ID, **Appliquer**.
5. Copier ses propres jeux dans `PortallRetro/roms/<console>`, par exemple `roms/snes`. Les BIOS personnels vont
   dans `roms/bios/<console>` (voir [LICENCES.md](LICENCES.md) pour savoir lesquels sont nécessaires).

Mise à jour : `bash PortallRetro.sh preparer`, puis dans Unraid **Modifier → Référentiel** : `portallretro:1.3` →
**Appliquer**. L’ancienne image reste disponible : le script affiche son nom pour revenir en arrière. Diagnostic en lecture
seule : `bash PortallRetro.sh diagnostic`. Essai isolé d’un jeu par console : `bash PortallRetro.sh jeux snes`.

PortallRetro et PortallGames utilisent les mêmes ports réseau : ne démarrer qu’un des deux à la fois. Le script ne
modifie ni ne supprime aucun autre conteneur, image, VM ou sauvegarde.

Pour le désinstaller, supprimer le conteneur et le modèle **PortallRetro** dans Unraid. Les jeux et sauvegardes
restent dans le partage et dans `appdata/portallretro`.

## Installation sur Proxmox, Debian, Ubuntu ou un autre Linux

Prérequis :
- une machine Linux **x86-64** avec **Docker Engine** et l’extension **compose** (`docker compose version`
  doit répondre) ;
- un accès root ou sudo, Internet pendant la construction, et quelques Go libres dans `/opt` ;
- un GPU Intel est conseillé mais facultatif.

**Proxmox.** Installer Docker dans une VM Debian (le plus simple) ou dans un conteneur LXC avec les options
`nesting=1` et `keyctl=1`. La VM ou le LXC doit être sur le pont du réseau local (par exemple `vmbr0`), pas
derrière un NAT : le P4 doit pouvoir le joindre directement. Pour le GPU Intel, transmettre
`/dev/dri/renderD128` à la VM ou au LXC ; sinon le rendu se fait par le processeur.

Docker Desktop sous Windows ou macOS n’est pas pris en charge, car le serveur a besoin du réseau de l’hôte.

1. Installer l’app **PortallRetro** sur le P4, l’ouvrir et noter les huit caractères affichés.
2. Télécharger le script et vérifier son empreinte :

   ```bash
   curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh
   ```

   ```bash
   curl -fLO https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/PortallRetro.sh.sha256
   ```

   ```bash
   sha256sum -c PortallRetro.sh.sha256
   ```

   La dernière commande doit afficher `PortallRetro.sh: OK`.
3. Construire et tester l’image :

   ```bash
   sudo bash PortallRetro.sh installer
   ```

   Le script crée `/opt/portallretro` avec `roms`, `data`, `docker-compose.yml` et `.env`, lisible par root
   seulement. Écrire l’ID affiché par l’app dans `.env`, après `PG_SCREEN=`. Pour le saisir ou le changer : `sudo nano /opt/portallretro/.env`, ligne `PG_SCREEN=`, puis relancer l’étape 4. Pour un
   autre dossier : `sudo PORTALLRETRO_DIR=/srv/portallretro bash PortallRetro.sh installer`.
4. Démarrer le serveur :

   ```bash
   cd /opt/portallretro && sudo docker compose up -d
   ```

5. Copier ses propres jeux dans `/opt/portallretro/roms/<console>` (par SFTP, WinSCP ou un partage Samba), puis
   les rendre lisibles par le serveur :

   ```bash
   sudo chmod -R a+rX /opt/portallretro/roms
   ```

Mise à jour : `sudo bash PortallRetro.sh preparer`, puis la commande qu’il affiche. Diagnostic et essai d’un jeu : comme sur
Unraid. Désinstallation : `cd /opt/portallretro && sudo docker compose down`. Les jeux et sauvegardes restent dans
le dossier.

Réseau local de confiance uniquement : ne jamais rediriger les ports de PortallRetro vers Internet.

## Sur le P4

Tailles d’écran prises en charge : 1024×600, 800×480, 1280×720 et 480×320. Joué sur une Waveshare 7B ; les autres
tailles sont testées avec l’application et le serveur sur un PC, pas encore sur les cartes.

Installe l’app **PortallRetro** depuis le Store du P4 Launcher (rubrique Community → Games), une fois la PR
acceptée par Gil. En attendant, décompresse `downloads/PortallRetro-110-SD.zip` à la racine de la carte SD
(dossier `apps/PortallRetro`). Le dossier du Store est dans [`store/portallretro`](store/portallretro).
La procédure de PR est dans [`store/PR-GIL.md`](store/PR-GIL.md).

**Select** ouvre les réglages (langue, manettes), **A** lance, **L + R** met en pause. Jusqu’à quatre manettes
selon le Launcher, l’émulateur et le jeu.

Au doigt : glisse vers le haut ou le bas pour changer de console, vers la gauche ou la droite pour changer
de jeu ; touche une vignette pour la sélectionner, puis la grande jaquette (ou la vignette encadrée) pour jouer.

Réglages → Profil vidéo :

- **Fluide** : image plus petite, agrandie par le P4. La cadence la plus haute.
- **Natif** : image à la taille de l’écran.
- **Netteté** : comme Natif, et les jeux sont dessinés plus finement puis réduits à la taille de l’écran : PSP quatre
  fois en largeur et en hauteur, PS1 et PS2 deux fois. Le serveur travaille plus. Les vidéos contenues dans les jeux
  gardent leur définition d’origine. Pour les autres consoles, dont l’émulateur dessine les quelques pixels d’origine
  (Saturn : 352 × 224), l’image est agrandie en suivant ses contours : les lignes restent nettes et n’ont plus d’escaliers.
  Ce filtre demande une puce graphique ; sans elle, et pour les consoles 3D comme la N64 ou la Dreamcast, l’image est
  seulement adoucie. Natif garde les carrés bien visibles de la console.

Réglages → Format de l’image, au prochain lancement d’un jeu :

- **Original** : l’image 4:3 des consoles de salon, avec des bords noirs à gauche et à droite.
- **Plein écran** : elle est élargie à tout l’écran. En PS2 avec PCSX2, le mode large du jeu est activé quand
  l’émulateur connaît un correctif pour lui : rien n’est alors déformé. Les consoles portables ne changent pas.

---

## English

PortallRetro is the public edition of PortallGames. It streams games run by open-source emulators on your
own x86-64 Linux machine with Docker (Unraid, Proxmox VM or LXC, Debian, Ubuntu…) to an ESP32-P4 running
P4 Launcher. The image is built on your machine: the emulators come straight from Libretro. **No games, BIOS, system software, keys or game licences
are included**: use your own, legally obtained files ([legal notice](MENTIONS-LEGALES.md),
[licences](LICENCES.md)). No PS Vita, Xbox or Xbox 360, and no non-commercial emulators. Without your own
Saturn BIOS, Saturn games run on Yabause and its replacement BIOS (`PG_SATURN=beetle` or `yabause` forces a core).

Install the PortallRetro app from the P4 Launcher Store (or unzip `PortallRetro-110-SD.zip` to the SD card) and note its eight-character ID. On Unraid, create a private
`PortallRetro` share, then run `bash PortallRetro.sh installer` as root and choose **Docker → Add Container → PortallRetro**, then type the ID in the
**ID écran / Screen ID** field and apply. Copy your games to `PortallRetro/roms/<system>`. Run only one of
PortallRetro and PortallGames at a time: they use the same ports.

On Proxmox, Debian, Ubuntu or another Linux with Docker Engine and compose: download `PortallRetro.sh` and
`PortallRetro.sh.sha256`, check them with `sha256sum -c PortallRetro.sh.sha256`, run
`sudo bash PortallRetro.sh installer` (then type the ID after `PG_SCREEN=` in `/opt/portallretro/.env`), then `cd /opt/portallretro && sudo docker compose up -d`. Copy
your own games to `/opt/portallretro/roms/<system>` and run `sudo chmod -R a+rX /opt/portallretro/roms`. On
Proxmox, put the VM or LXC (`nesting=1`, `keyctl=1`) on the LAN bridge, not behind NAT. Docker Desktop on Windows
or macOS is not supported.

On the touch screen, swipe up or down to change console and left or right to change game; tap a tile to
select it, then the big cover (or the framed tile) to play.

Settings → Video profile: **Smooth** (smaller picture, enlarged by the P4, highest rate), **Native** (the panel's own
size) or **Sharp** (like Native, with PSP games drawn four times finer each way, PS1 and PS2 games twice, then reduced to the
panel; the few pixels of older consoles are enlarged along the picture’s own edges, without stairs, when the server has a
graphics chip). Settings → Picture format: **Original** (4:3 with black borders) or **Full screen** (widened).
