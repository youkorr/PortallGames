# PortallRetro • Édition publique de PortallGames • Licences

Licences relevées dans les [métadonnées officielles de Libretro](https://github.com/libretro/libretro-super/tree/master/dist/info)
et dans les paquets Debian. Aucun de ces composants n’est inclus dans l’application PAPP. L’installation les
télécharge sur la machine de l’utilisateur.

## Code du projet

| Composant | Licence | Usage commercial |
| --- | --- | --- |
| Serveur PortallRetro (code PortallGames), application PAPP, démo Comète | MIT | Oui, avec la notice de licence |
| Police DejaVu intégrée à la PAPP | Licence Bitstream Vera ([FONT-LICENSE](../../FONT-LICENSE)) | Oui |
| Filtre d’agrandissement du profil Netteté (`edges.py`), réécrit d’après AMD FidelityFX Super Resolution 1.0 | MIT, notice d’AMD ci-dessous | Oui, avec les deux notices |

> Copyright (c) 2021 Advanced Micro Devices, Inc. All rights reserved.
>
> Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated documentation
> files (the "Software"), to deal in the Software without restriction, including without limitation the rights to use, copy,
> modify, merge, publish, distribute, sublicense, and/or sell copies of the Software, and to permit persons to whom the
> Software is furnished to do so, subject to the following conditions:
>
> The above copyright notice and this permission notice shall be included in all copies or substantial portions of the
> Software.
>
> THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE
> WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
> COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE,
> ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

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
| `saturn` | Beetle Saturn ; Yabause | GPL-2.0-or-later ; GPL-2.0-or-later | Jeu ; BIOS de votre console facultatif, sinon le BIOS de remplacement de Yabause |
| `megadrive`, `megacd` | ClownMDEmu | AGPL-3.0 | Jeu |
| `mastersystem`, `gamegear`, `sg1000` | Gearsystem | GPL-3.0-or-later | Jeu, BIOS facultatif |
| `mame`, `neogeo` | MAME | GPL-2.0-or-later | Jeu et éventuel BIOS de borne (`neogeo.zip`) |
| `ps2` | Play! ; LRPS2 (PCSX2) | MIT ; GPL-3.0-or-later | Jeu ; BIOS de votre console pour PCSX2 seulement |
| `ps3` | RPCS3 | GPL-2.0 | Jeu, logiciel système officiel de Sony et licences de vos achats |
| `atari2600` | Stella | GPL-2.0-or-later | Jeu |
| `atari7800` | ProSystem | GPL-2.0-or-later | Jeu, BIOS facultatif (`7800 BIOS (U).rom`) |
| `lynx` | Handy | Zlib | Jeu, BIOS facultatif (`lynxboot.img`) |
| `atarist` | Hatari | GPL-2.0-or-later | Jeu ; TOS de votre machine facultatif (`tos.img`), sinon EmuTOS |
| `amiga` | PUAE | GPL-2.0-only | Jeu ; Kickstart acheté légalement facultatif, sinon AROS |

Les BIOS facultatifs de l’Atari et de l’Amiga vont dans `roms/bios/<dossier>`, par exemple
`roms/bios/lynx/lynxboot.img`. Les noms de Kickstart attendus par PUAE sont ceux de Libretro, par exemple
`kick34005.A500` (Amiga 500, Kickstart 1.3) ou `kick40068.A1200` (Amiga 1200, Kickstart 3.1). Les Kickstart
s’achètent légalement, par exemple avec Amiga Forever de Cloanto. Sans Kickstart, l’Amiga démarre avec AROS,
intégré à PUAE : certains jeux ne fonctionnent qu’avec un vrai Kickstart.

## Autres composants téléchargés

| Composant | Licence |
| --- | --- |
| RetroArch | GPL-3.0 |
| VirtualGL | wxWindows Library Licence (LGPL-2.1 avec exception) |
| Mesa (pilotes OpenGL et Vulkan) | MIT |
| Python, Pillow | PSF ; MIT-CMU |
| Polices Noto CJK | SIL Open Font License 1.1 |
| Police IBM Plex Sans 2.0.0 (menu), téléchargée depuis le paquet npm officiel d’IBM | SIL Open Font License 1.1 |
| EmuTOS 1.4 (remplaçant libre du TOS de l’Atari ST), téléchargé depuis son site officiel | GPL-2.0 |
| AROS (remplaçant libre du Kickstart de l’Amiga), intégré à PUAE | Licence publique AROS (APL) |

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
