# Pull request pour le Store de Gil (giltal/ESP32_P4_Launcher)

## Titre

Add PortallRetro 1.0.0 (Wi-Fi game streaming client, no games or BIOS included)

## Description (à coller telle quelle)

Adds `community/portallretro/`: **PortallRetro 1.0.0**, id `youkorr.portallretro`, category `games`, MIT.

**What it is.** A Wi-Fi client. The games run in RetroArch on a PortallRetro Docker container on the user's own x86-64 Linux machine with Docker (Unraid, Proxmox VM or LXC, Debian, Ubuntu...) on the local network. The P4 receives video and sound and sends the pad and touch input. The app shows an eight-character screen ID that the user enters in the server template to pair them.

**Server and setup guide:** https://github.com/youkorr/PortallGames/tree/claude/eloquent-wright-8rxrli/console/portallretro

**Legal position**
- The app and the server include **no game, BIOS, firmware, key or game licence**. The only bundled game is an original demo (Comète).
- Users must provide their own files, obtained legally: dumps of their own cartridges, discs and console BIOS, or DRM-free purchases. The app, the server notice and the README say that copies downloaded from third-party sites are not a legal source and that circumventing technical protection measures is regulated.
- Emulators that need encrypted firmware or per-game licences (PS Vita, Xbox, Xbox 360) were removed on purpose.
- Cores with non-commercial licences (Genesis Plus GX, FBNeo, PicoDrive, Snes9x) were replaced by GPL, MIT or BSD cores (ClownMDEmu, Gearsystem, MAME, ...). The server ships a licence table and installs the cores from the official libretro buildbot. The source of every core is public.
- The client is my own code, built with the papp-sdk. MIT licence.

**Checks**
- `python tools/community.py` → `ok community/portallretro (PortallRetro 1.0.0, id youkorr.portallretro, by youkorr)`
- `.papp` is 113 KB, icon 88×88.

**Network.** Use on a trusted local network only. No port should be forwarded to the Internet.

## Comment ouvrir la PR sans git

1. Connecte-toi sur GitHub et ouvre https://github.com/giltal/ESP32_P4_Launcher
2. Clique **Fork** puis **Create fork**.
3. Dans ton fork, ouvre le dossier `community/`, puis **Add file → Upload files**.
4. Décompresse `PortallRetro-100-Store.zip`. Glisse le dossier `portallretro` (celui qui contient `portallretro.papp`, `icon.png`, `app.json` et `README.md`), pas le zip.
5. En bas, choisis **Create a new branch** et nomme la branche `portallretro`, puis clique **Propose changes**.
6. Sur la page suivante, clique **Create pull request**, colle le titre et la description ci-dessus, puis valide.
7. Le contrôle automatique du dépôt de Gil s'affiche sur la PR. S'il signale un problème, envoie-moi le message.
