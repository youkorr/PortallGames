# PortallGames · 28 systèmes, 22 cœurs

[Guide d’installation](README.md) · [Sources des tests](games.py) · [Métadonnées Libretro](https://github.com/libretro/libretro-super/tree/master/dist/info)

Le test **API** charge chaque cœur Linux x86-64 avec son adaptateur de manettes, lit les informations de version et vérifie les formats déclarés. Le test **Mire** lance un programme original dans RetroArch et vérifie la couleur obtenue sur l’écran virtuel. **Comète** inclut la partie, la pause, la reprise et la sortie avec deux clients simulés. Les essais de cette version ont produit une image sur 14 systèmes. Les résultats décrivent les vérifications disponibles sur PC. Ils ne certifient ni les ROM commerciales, ni les performances du serveur de chaque joueur.

Copier ses jeux dans le sous-dossier indiqué de `PortallGames/roms`. Les extensions indiquées sont celles du catalogue. Conserver les fichiers liés à un CUE ou GDI ensemble. Les chemins de BIOS ci-dessous sont relatifs à `/data/system`, généralement `/mnt/user/appdata/portall-games/one-data/system` sur Unraid. Les jeux et BIOS propriétaires sont à fournir par le joueur.

| Dossier | Cœur | Formats du catalogue | Niveau vérifié et contraintes |
| --- | --- | --- | --- |
| `ps2` | [Play!](https://docs.libretro.com/library/play/) et [PCSX2](https://docs.libretro.com/library/lrps2/) | ISO, CHD, CSO, CUE, ELF, ISZ, ZSO, CISO, GZ, M3U | **Mire PS2 via Play!** sans BIOS. PCSX2 vérifié au niveau API, BIOS personnel requis. Voir ci-dessous. |
| `wii` | [Dolphin](https://docs.libretro.com/library/dolphin/) | WBFS, ISO, RVZ, GCZ, CISO, WIA, DOL, ELF, WAD | **Mire Wii**. Sys fourni. Pas de reproduction des mouvements d’une Wiimote. |
| `gamecube` | Dolphin | GCM, ISO, RVZ, GCZ, CISO, WIA, DOL, ELF | **Mire GameCube**. Comme la Wii, nécessite davantage de mémoire partagée que les 64 Mio par défaut. |
| `nes` | Nestopia | NES | **Comète** sur deux écrans simulés. |
| `snes` | bsnes Mercury Performance | SFC, SMC | **Mire** |
| `gb` | Gambatte | GB | **Mire** |
| `gbc` | Gambatte | GBC | **Mire** |
| `gba` | mGBA | GBA | **Mire** |
| `nds` | DeSmuME | NDS | **Mire**. Les commandes tactiles du client pilotent la surcouche, pas un stylet DS. |
| `psx` | PCSX-ReARMed | CHD, PBP, CUE | **Mire** par programme de test avec BIOS simulé. Les disques peuvent demander un BIOS original. |
| `megadrive` | Genesis Plus GX | MD, GEN, BIN | **Mire** |
| `mastersystem` | Genesis Plus GX | SMS | **Mire** |
| `gamegear` | Genesis Plus GX | GG | **Mire** |
| `sg1000` | Genesis Plus GX | SG | **Mire** |
| `psp` | PPSSPP | ISO, CSO, PBP, CHD | **API**. Ressources PPSSPP fournies. Un jeu PSP a déjà été lancé sur une version précédente. |
| `n64` | Mupen64Plus Next | N64, Z64, V64 | **API**. Vérifier le pilote OpenGL. |
| `3ds` | Azahar | 3DS, 3DSX, CCI, CXI | **API**. Utiliser un dump compatible avec le cœur. |
| `dreamcast` | Flycast | CHD, CDI, CUE, GDI | **API**. BIOS optionnel selon le titre, `dc/dc_boot.bin`. |
| `megacd` | Genesis Plus GX | CUE, CHD | **API**. BIOS selon région, `bios_CD_E.bin`, `bios_CD_U.bin` ou `bios_CD_J.bin`. |
| `saturn` | [Beetle Saturn](https://github.com/libretro/libretro-super/blob/master/dist/info/mednafen_saturn_libretro.info) | CUE, CHD, CCD | **API**. Vérifier `sega_101.bin` ou `mpr-17933.bin` selon la région. |
| `fbneo` | FinalBurn Neo | ZIP, 7Z | **API**. Le jeu et les éventuels fichiers parents doivent correspondre à la version du cœur. |
| `neogeo` | FinalBurn Neo | ZIP, 7Z | **API**. Vérifier `fbneo/neogeo.zip` et la version du jeu. |
| `mame` | MAME | ZIP, 7Z | **API**. Certains titres demandent un jeu parent, un BIOS ou des disques complémentaires. |
| `wiiu` | [Cemu](https://github.com/libretro/libretro-super/blob/master/dist/info/cemu_libretro.info) | WUA, WUD, WUX, RPX | **API**. Cemu nécessite OpenGL 4.5 ou Vulkan. Les jeux chiffrés nécessitent leurs données personnelles. |
| `ps3` | [RPCS3](https://github.com/libretro/libretro-super/blob/master/dist/info/rpcs3_libretro.info) | ISO, SELF, EBOOT.BIN | **API**. Logiciel système `PS3UPDAT.PUP` requis. Prévoir de la mémoire et de l’espace pour son installation. |
| `psvita` | [Vita3K](https://github.com/libretro/libretro-super/blob/master/dist/info/vita3k_libretro.info) | VPK, ZIP, PKG, eboot.bin | **API**. Vulkan par défaut, données personnelles requises. Un fichier PKG peut aussi nécessiter sa licence. |
| `xbox` | [xemu](https://github.com/libretro/libretro-super/blob/master/dist/info/xemu_libretro.info) | ISO au format XISO, XISO, CHD | **API**. OpenGL Core et deux fichiers système personnels. Une extension .iso ne garantit pas une image compatible. |
| `xbox360` | [Xenia Edge](https://github.com/libretro/libretro-super/blob/master/dist/info/xenia_edge_libretro.info) | ISO, XEX, ZAR, XCP | **API**. Vulkan sous Linux. Pour un dossier extrait, conserver son arborescence avec `default.xex`. Aucun BIOS requis. |

## Fichiers personnels et rendu

Les chemins suivants partent de la racine du partage privé PortallGames.

- **Vita3K** recherche dans `roms/bios/psvita` le [logiciel système Sony](https://www.playstation.com/fr-fr/support/hardware/psvita/system-software/) sous le nom `PSP2UPDAT.PUP` ou `firmware.pup`, ainsi que `preinst.pup`. Ajouter également `font.pup` pour les polices. Utiliser uniquement des fichiers obtenus légalement. L’installation s’écrit dans `/data/system/vita3k`. Pour un jeu extrait, garder `roms/psvita/Nom du jeu/eboot.bin` avec ses fichiers. La variable facultative `PG_VITA_VIDEO=glcore` permet d’essayer OpenGL Core avec un cœur compatible.
- **xemu** attend `roms/bios/xbox/mcpx_1.0.bin` (512 octets) et `roms/bios/xbox/Complex_4627v1.03.bin` (256, 512 ou 1 024 Kio). Le serveur vérifie la taille. Le cœur vérifie le contenu et gère le disque et l’EEPROM dans `/data/system/xemu`. Conserver ces fichiers persistants. Voir [les exigences de xemu](https://xemu.app/docs/required-files/).
- **Beetle Saturn** cherche le BIOS directement sous `/data/system`. Déposer `mpr-17933.bin` pour les jeux européens ou américains et `sega_101.bin` pour les jeux japonais dans `roms/bios/saturn`. Le serveur relie chaque fichier reconnu, même si on ne possède que le BIOS d’une seule région. Un jeu au format CUE doit conserver toutes ses pistes avec les noms exacts, majuscules comprises. Un BIN isolé ne suffit pas.
- Les empreintes de référence de Libretro identifient le MCPX Xbox et les deux BIOS Saturn. Pour le fichier Complex, le nom et la taille permettent seulement de repérer un candidat. Utiliser ses propres fichiers de confiance.
- Les fichiers du partage sont reliés individuellement aux noms attendus sous `/data/system`. Les fichiers déjà présents à destination restent prioritaires. Garder les fichiers sources en place. Ne jamais déposer de firmware ni de ROM dans une issue.
- **Xenia Edge** et le profil Vulkan de Vita3K utilisent le pilote Mesa directement. Sur Intel, le test exige un rendu Intel. OpenGL Core passe par VirtualGL en mode Intel. L’autotest sur Comète vérifie le trajet vidéo en 1024 × 600. Une partie réelle reste nécessaire pour valider un titre.

## PS2 et Wii

1. Vérifier dans Unraid que **Paramètres supplémentaires** contient `--shm-size=512m`. Sur les mires, Dolphin réserve 96,25 Mio en mode Wii et 64,25 Mio en mode GameCube. La commande `docker exec PortallGames-Plus df -h /dev/shm` permet de voir la taille appliquée.
2. En PS2, le mode automatique utilise PCSX2 si un BIOS candidat est présent dans `pcsx2/bios` ou sur le partage privé `roms/bios/ps2`. Seul le cœur valide le contenu réel. Sans candidat, Play! traite ISO, CSO, CHD, CUE, ELF et ISZ. ISZ est toujours orienté vers Play! en mode automatique. ZSO, CISO, GZ et M3U passent par PCSX2. Pour isoler un problème, utiliser la variable Docker `PG_PS2=play` ou `PG_PS2=pcsx2`. Les deux cœurs ont des dossiers de sauvegarde différents.
3. Depuis le répertoire du script sur Tower, exécuter `bash Portall-Community.sh jeux ps2 wii`. Pour élargir le test, exécuter `bash Portall-Community.sh jeux`. Le premier titre reconnu de chaque dossier, sauf la Vita, est essayé avec des données temporaires. Une image contrastée peut être un menu ou une erreur. Les jeux installant leur firmware, écrivant de gros caches ou nécessitant un profil déjà configuré peuvent échouer en test isolé.
4. Si un titre se ferme sur l’écran, recueillir le journal juste après l’essai avec `docker logs --since 2m PortallGames-Plus 2>&1 | tail -100`. Masquer au besoin le nom du jeu. Ne pas mettre les BIOS ou jeux dans une issue.
