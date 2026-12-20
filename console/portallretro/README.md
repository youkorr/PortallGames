# PortallRetro • édition publique de PortallGames

PortallRetro affiche sur un écran ESP32-P4 ([P4 Launcher](https://github.com/giltal/ESP32_P4_Launcher)) des jeux
exécutés par des émulateurs open source sur un serveur Unraid x86-64 du même réseau local.

**Aucun jeu, BIOS, logiciel système, clé ni licence de jeu n’est fourni.** Chaque joueur utilise ses propres
fichiers, obtenus légalement. Lire les [mentions légales](MENTIONS-LEGALES.md) et le
[tableau des licences](LICENCES.md) avant d’installer.

## Différences avec PortallGames

- Pas de PS Vita, de Xbox ni de Xbox 360.
- Aucun émulateur sous licence non commerciale : ClownMDEmu (Mega Drive, Mega-CD), Gearsystem (Master System,
  Game Gear, SG-1000) et MAME (arcade, Neo Geo) remplacent Genesis Plus GX et FinalBurn Neo.
- L’image est toujours construite à partir de Debian, sans reprendre une ancienne image PortallGames.
- Nom, image, conteneur, modèle et dossiers séparés : `portallretro:1.0`, `PortallRetro`,
  `/mnt/user/appdata/portallretro`, partage `PortallRetro`.

## Installation sur Unraid

Prérequis : Unraid x86-64 avec Docker, accès Internet pendant la construction, quelques Go libres dans Docker et
`appdata`. Un GPU Intel est conseillé mais facultatif.

1. Installer l’application **PortallRetro** depuis le Store du P4 Launcher, l’ouvrir et noter les huit caractères
   affichés.
2. Dans Unraid, créer un partage **privé** nommé `PortallRetro`.
3. Enregistrer [PortallRetro.sh](../../downloads/PortallRetro.sh) dans `/mnt/user/appdata`, vérifier son
   empreinte SHA-256 avec celle publiée à côté, puis exécuter en root :

   ```bash
   bash PortallRetro.sh installer ID_ECRAN
   ```

   Le script télécharge les émulateurs depuis Libretro et Debian, construit l’image, la teste avec des programmes
   originaux, puis crée le modèle. Si un émulateur n’est pas publié, il s’arrête sans rien créer.
4. **Docker → Ajouter un conteneur → PortallRetro → Appliquer.**
5. Copier ses propres jeux dans `PortallRetro/roms/<console>`, par exemple `roms/snes`. Les BIOS personnels vont
   dans `roms/bios/<console>` (voir [LICENCES.md](LICENCES.md) pour savoir lesquels sont nécessaires).

Mise à jour : `bash PortallRetro.sh preparer`, puis **Modifier → Appliquer** dans Unraid. Diagnostic en lecture
seule : `bash PortallRetro.sh diagnostic`. Essai isolé d’un jeu par console : `bash PortallRetro.sh jeux snes`.

PortallRetro et PortallGames utilisent les mêmes ports réseau : ne démarrer qu’un des deux à la fois. Le script ne
modifie ni ne supprime aucun autre conteneur, image, VM ou sauvegarde.

Pour le désinstaller, supprimer le conteneur et le modèle **PortallRetro** dans Unraid. Les jeux et sauvegardes
restent dans le partage et dans `appdata/portallretro`.

## Sur le P4

Installe l’app **PortallRetro** depuis le Store du P4 Launcher (rubrique Community → Games), une fois la PR
acceptée par Gil. En attendant, décompresse `downloads/PortallRetro-100-SD.zip` à la racine de la carte SD
(dossier `apps/PortallRetro`). Le dossier du Store est dans [`store/portallretro`](store/portallretro).
La procédure de PR est dans [`store/PR-GIL.md`](store/PR-GIL.md).

**Select** ouvre les réglages (langue, manettes), **A** lance, **L + R** met en pause. Jusqu’à quatre manettes
selon le Launcher, l’émulateur et le jeu.

---

## English

PortallRetro is the public edition of PortallGames. It streams games run by open-source emulators on your
Unraid x86-64 server to an ESP32-P4 running P4 Launcher. **No games, BIOS, system software, keys or game licences
are included**: use your own, legally obtained files ([legal notice](MENTIONS-LEGALES.md),
[licences](LICENCES.md)). No PS Vita, Xbox or Xbox 360, and no non-commercial emulators.

Install the PortallRetro app from the P4 Launcher Store (or unzip `PortallRetro-100-SD.zip` to the SD card) and note its eight-character ID. Create a private
`PortallRetro` share, then run `bash PortallRetro.sh installer YOUR_ID` as root and choose
**Docker → Add Container → PortallRetro**. Copy your games to `PortallRetro/roms/<system>`. Run only one of
PortallRetro and PortallGames at a time: they use the same ports.
