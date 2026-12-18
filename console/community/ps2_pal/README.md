# PortallGames • essai PS2 PAL1

Le correctif vise le cœur Play! de `portall-games:1.0-catalogue3` pour x86-64.
Un jeu qui change de mode vidéo après l’initialisation de la sortie OpenGL peut
laisser une marge en haut de l’écran. La mire intégrée reproduit le passage
de 640 × 448 à 640 × 512. Sur un écran 1024 × 600, la zone verte passe alors
à 700 × 525 et commence à la ligne 75 avec la version de Play! testée.

Le module `play_mode.c` intercepte deux fonctions libretro de Play! uniquement.
Quand le cœur annonce un mode à 512 lignes ou le quitte, le module demande
à Play! de recalculer la zone de rendu. Il change la valeur renvoyée par
`play_presentation_mode` pendant une lecture puis rétablit le choix du joueur
à la lecture suivante. Aucune option n’est écrite sur disque. Le cœur peut
produire une image mal cadrée pendant la transition. Le module réutilise
l’adaptateur de manette d’origine et la même version du cœur. Il laisse
PCSX2, les autres consoles et la PAPP inchangés.

## Essai sous Unraid

Vérifier que le jeu concerné utilise Play! dans les journaux de PortallGames-Plus.
Depuis le dossier contenant l’archive, créer une image locale de test.

```sh
docker image inspect portall-games:1.0-catalogue3 >/dev/null &&
docker build --network=none --pull=false -t portall-games:1.0-catalogue3-pal1 - < Portall-PS2-PAL1.tar.gz
```

Le test démarre RetroArch et Play! dans un affichage virtuel temporaire avec
le rendu logiciel. Il exige quatre mesures successives à 800 × 600 centrées,
en NTSC puis lors de la transition vers PAL. Il n’utilise aucun jeu personnel,
aucune sauvegarde et aucun périphérique de l’hôte. Après une construction
réussie, quitter la partie, modifier uniquement le référentiel dans le modèle
Unraid existant et tester le jeu avec les mêmes paramètres vidéo. Conserver
`--shm-size=512m` pour Dolphin. Pour revenir en arrière, rétablir
`portall-games:1.0-catalogue3` dans le même modèle.

## Reproduction du paquet

Sur Debian 13 x86-64 équipé de GCC et Python 3, exécuter
`python3 -B console/community/ps2_pal/package.py` depuis la racine du dépôt.
Le paquet contient le module compilé, son code source, la mire PS2, le test
et le Dockerfile. Le lien dynamique vers `pg-play-input.so` sera résolu dans
l’image à partir de l’adaptateur d’origine. Le paquet ne contient aucun BIOS
ou binaire d’émulateur.
