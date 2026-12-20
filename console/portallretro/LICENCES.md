# PortallRetro • Édition publique de PortallGames • Licences

Licences relevées dans les [métadonnées officielles de Libretro](https://github.com/libretro/libretro-super/tree/master/dist/info)
et dans les paquets Debian. Aucun de ces composants n’est inclus dans l’application PAPP. L’installation les
télécharge sur la machine de l’utilisateur.

## Code du projet

| Composant | Licence | Usage commercial |
| --- | --- | --- |
| Serveur PortallRetro (code PortallGames), application PAPP, démo Comète | MIT | Oui, avec la notice de licence |
| Police DejaVu intégrée à la PAPP | Licence Bitstream Vera ([FONT-LICENSE](../../FONT-LICENSE)) | Oui |

## Émulateurs de l’édition publique

| Dossier | Émulateur | Licence | Fichiers à fournir par le joueur |
| --- | --- | --- | --- |
| `nes` | Nestopia | GPL-2.0-or-later | Jeu |
| `snes` | bsnes Mercury Performance | GPL-3.0 | Jeu |
| `gb`, `gbc` | Gambatte | GPL-2.0-only | Jeu |
| `gba` | mGBA | MPL-2.0 | Jeu |
| `nds` | DeSmuME | GPL-2.0 | Jeu |
| `psx` | PCSX ReARMed | GPL-2.0 | Jeu, BIOS facultatif |
| `psp` | PPSSPP | GPL-2.0 | Jeu |
| `n64` | Mupen64Plus-Next | GPL-2.0 | Jeu |
| `3ds` | Azahar | GPL-3.0-or-later | Jeu déchiffré par vos soins depuis votre console |
| `gamecube`, `wii` | Dolphin, ressources Sys | GPL-2.0-or-later | Jeu |
| `wiiu` | Cemu | MPL-2.0 | Jeu et clés personnelles de votre console |
| `dreamcast` | Flycast | GPL-2.0 | Jeu, BIOS facultatif |
| `saturn` | Beetle Saturn | GPL-2.0-or-later | Jeu et BIOS de votre console |
| `megadrive`, `megacd` | ClownMDEmu | AGPL-3.0 | Jeu |
| `mastersystem`, `gamegear`, `sg1000` | Gearsystem | GPL-3.0-or-later | Jeu, BIOS facultatif |
| `mame`, `neogeo` | MAME | GPL-2.0-or-later | Jeu et éventuel BIOS de borne (`neogeo.zip`) |
| `ps2` | Play! ; LRPS2 (PCSX2) | MIT ; GPL-3.0-or-later | Jeu ; BIOS de votre console pour PCSX2 seulement |
| `ps3` | RPCS3 | GPL-2.0 | Jeu, logiciel système officiel de Sony et licences de vos achats |

## Autres composants téléchargés

| Composant | Licence |
| --- | --- |
| RetroArch | GPL-3.0 |
| VirtualGL | wxWindows Library Licence (LGPL-2.1 avec exception) |
| Mesa (pilotes OpenGL et Vulkan) | MIT |
| Python, Pillow | PSF ; MIT-CMU |
| Polices Noto CJK | SIL Open Font License 1.1 |

## Retirés de l’édition publique

| Émulateur | Licence | Raison |
| --- | --- | --- |
| Vita3K (PS Vita) | GPL-2.0 | Logiciel système et licences de jeux personnelles requis |
| xemu (Xbox) | GPL-2.0 | BIOS et fichier MCPX personnels requis |
| Xenia Edge (Xbox 360) | BSD | Retiré avec la famille Xbox, par prudence |
| Genesis Plus GX | Non commerciale | Remplacé par ClownMDEmu et Gearsystem |
| FinalBurn Neo | Non commerciale | Remplacé par MAME |

## Obligations à respecter

- **Redistribution** : quiconque publie un binaire GPL, MPL ou AGPL, par exemple une image Docker prête à
  l’emploi, doit joindre sa licence et proposer son code source correspondant.
- **AGPL-3.0 (ClownMDEmu)** : en cas de modification de l’émulateur, son code modifié doit être proposé aux
  personnes qui l’utilisent à distance, y compris par l’écran Wi-Fi.
- **MIT** : conserver la notice de copyright et la licence dans les copies du code PortallGames.
- **Store du P4 Launcher** : la PAPP est un code original sous MIT, et son lien `source` pointe vers ce dépôt.
