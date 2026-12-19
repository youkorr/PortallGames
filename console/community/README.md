# PortallGames · Catalogue 4 · PAPP 0.10.0

One ESP32-P4 running [P4 Launcher](https://github.com/giltal/ESP32_P4_Launcher), one x86-64 Unraid Docker host. No VM. Use the same trusted LAN with local broadcasts enabled. Screen IDs select a device and do not authenticate it. Do not expose these ports on the Internet. This is a test build, with no public image or commercial games.

## Installation sur Unraid

Prérequis pour une première installation · Unraid x86-64, Docker, Internet pour la construction, espace libre dans Docker et appdata, partage **PortallGames** privé et utilisateur SMB en lecture/écriture. La carte graphique Intel est facultative. Ce script télécharge les cœurs Linux depuis Libretro, les ressources Dolphin, LRPS2 et PPSSPP, VirtualGL et les paquets Debian. Il vérifie l’index, le type des modules et l’empreinte de VirtualGL. Les versions nightly de Libretro peuvent changer. Les cœurs s’exécutent comme du code natif. Utiliser uniquement des fichiers de confiance.

1. Décompresser [le ZIP SD](../../downloads/PortallGames-0100-SD.zip). Sauvegarder l’ancienne application hors de `apps`. Copier `apps/PortallGames` sur la carte SD. Relancer le Launcher et ouvrir PortallGames. Relever les huit caractères affichés.
2. Enregistrer [Portall-Community.sh](../../downloads/Portall-Community.sh) dans un nouveau dossier sous `/mnt/user/appdata/portall-games`. Vérifier l’empreinte de la révision choisie.
3. **Si PortallGames-Plus existe**, lancer `bash Portall-Community.sh preparer`. Conserver l’ancien référentiel pour le retour arrière. Une mise à niveau depuis Catalogue 3 conserve la variante active, y compris PAL1. Le script crée les dossiers manquants de Vita et Xbox sur le partage et affiche un inventaire. Un autre testeur peut partir de zéro avec `bash Portall-Community.sh installer ID_ECRAN` en remplaçant ID_ECRAN par ses huit caractères.
4. Attendre **Catalogue 4 prêt**. Pour tester ses jeux avant la bascule, utiliser les commandes ci-dessous. Quitter les parties avant toute modification du conteneur.
5. Pour une mise à jour, **Docker → PortallGames-Plus → Modifier → Référentiel**. Saisir `portall-games:1.0-catalogue4`. En **Vue avancée → Paramètres supplémentaires**, ajouter `--shm-size=512m` aux options existantes. Si elle existe déjà, remplacer sa valeur. Conserver les autres réglages puis appliquer. Docker limite normalement la mémoire partagée à 64 Mio. Dolphin en a utilisé 96,25 Mio en mode Wii et 64,25 Mio en mode GameCube sur les programmes de test. Vérifier avec `docker exec PortallGames-Plus df -h /dev/shm`. La limite de RAM globale reste inchangée. Pour une première installation, **Docker → Ajouter un conteneur → PortallGames-Plus**. Le modèle permet de régler les volumes, la langue initiale, l’ID, la cadence et le rendu. Le serveur peut rester en attente de l’écran jusqu’à l’ouverture de la PAPP.
6. Sur le P4, **Settings → Language → Français**, puis **Réglages → Manettes**. Le menu est aussi disponible en anglais, espagnol, allemand, italien, portugais, néerlandais, polonais, turc et japonais. Le premier lancement utilise `PG_LANG` ou l’anglais. Le choix enregistré dans `/data/salon.json` a priorité. Les journaux, les messages techniques du client, les jeux et les émulateurs gardent leur propre langue.

Le programme ne supprime ni conteneur ni VM et ne change aucun service actif. Pour revenir en arrière, remettre le précédent référentiel dans Unraid, par exemple `portall-games:1.0-catalogue3-pal1`. Garder l’ancienne image et la copie SD. Ne pas utiliser « Forcer la mise à jour » sur une image construite localement.

## Vérifier les BIOS sur un Catalogue 4 déjà installé

Pour regrouper cette détection et la correction du retour au menu de Vita3K, voir la [mise à jour hors ligne BIOS et Vita](vita/README.md). La PAPP reste inchangée.

Revenir au menu sur l’écran. Garder le conteneur démarré. Depuis le dossier contenant le fichier [bios.py](../salon/bios.py), exécuter le contrôle en lecture seule sur Unraid.

```bash
docker exec -i -u 99:100 -w /opt/pg PortallGames-Plus python3 -Bu - bilan < bios.py
```

Remplacer `bilan` par `relier` pour ajouter uniquement les liens Xbox et Saturn manquants sous `/data/system`. Les fichiers et liens existants restent en place, y compris les liens cassés signalés. Garder les sources dans le partage. Avec cette révision du serveur, la liaison s’effectue aussi au lancement d’un jeu. Avec une ancienne image, relancer la commande après l’ajout de nouveaux BIOS.

Le rapport vérifie que les trois cœurs se chargent, compte les éléments installés par Vita3K et contrôle la structure des cinq premiers jeux de chaque système lorsque le format le permet. Il ne valide ni une licence ni le démarrage effectif du titre. Le compteur `oom_kill` concerne tout le conteneur. Comparer les relevés avant et après un arrêt inattendu.

## PS Vita, Xbox, Saturn et Xbox 360

Garder la PAPP 0.10.0. Dans le dossier du script, lancer `bash Portall-Community.sh diagnostic` pour compter les titres détectés, contrôler les fichiers système et vérifier l’affichage OpenGL Core et Vulkan avec Comète. Ce diagnostic utilise les dossiers des jeux et des données en lecture seule. La détection d’un fichier ne garantit ni son intégrité ni son fonctionnement.

- **PS Vita** utilise Vita3K et Vulkan par défaut. Déposer les jeux dans `roms/psvita`. Voir les [fichiers Vita requis](SYSTEMS.md#fichiers-personnels-et-rendu). La première installation du logiciel système et du jeu s’effectue depuis la PAPP, avec de l’espace libre dans `/data`. Le test isolé `jeux` ignore la Vita car son répertoire temporaire est limité à 256 Mio.
- **Xbox** utilise xemu et OpenGL Core. Déposer ses images XISO compatibles dans `roms/xbox` et ses deux fichiers personnels dans `roms/bios/xbox`.
- **Xbox 360** utilise Xenia Edge sous Vulkan. Déposer les jeux dans `roms/xbox360`. Aucun BIOS requis. Tester séparément avec `bash Portall-Community.sh jeux xbox360`.

Les cœurs sont expérimentaux. La limite existante de 2 Gio ou de deux cœurs CPU peut affecter les jeux lourds. Vérifier les journaux avant d’augmenter les ressources. Aucun jeu commercial ou logiciel système propriétaire n’est inclus.

## Jouer et tester

[Tableau des 28 systèmes, formats et prérequis](SYSTEMS.md)

- **Select** ouvre les réglages. **Select + B** ferme le diagnostic. **Start** ouvre l’import. **X** actualise. **Y** marque un favori. **A** lance. **L + R** ou la commande tactile en haut à droite ouvre la pause et la sortie.
- Jusqu’à quatre ports RetroPad sur la PAPP 0.10.0, selon le Launcher, la connexion USB/Bluetooth, l’émulateur et le jeu. Aucune priorité de marque. Seul P1 contrôle les menus. Le tactile complète P1. L’ancienne PAPP PG2 reste en mode un joueur. Les mouvements, le pointage Wii et les accessoires spécialisés ne sont pas reproduits par une manette ordinaire.
- Copier les jeux dans le partage privé, par exemple `\\Tower\PortallGames\roms\wii` et `\\Tower\PortallGames\roms\ps2`. Garder les images multi-fichiers ensemble. Une ISO déposée à la racine peut demander de choisir la console dans **Ajouter**. Les dossiers de ROM restent en lecture seule dans Docker.
- Wii et GameCube utilisent Dolphin et ses [ressources Sys](https://docs.libretro.com/library/dolphin/#setup). Formats courants Wii · WBFS, ISO, RVZ, GCZ. Ne pas déposer une archive ZIP à la place du disque. Certains titres demandent une configuration de manette spécifique.
- PS2 · si disponible, déposer le BIOS personnel décompressé et les fichiers associés dans `roms/bios/ps2`, ou directement dans `one-data/system/pcsx2/bios`. [PCSX2](https://docs.libretro.com/library/lrps2/#bios) vérifie la validité du BIOS. Le sélecteur repère seulement les fichiers candidats par taille. Sans candidat, [Play!](https://docs.libretro.com/library/play/) accepte ISO, CSO, CHD, CUE, ELF et ISZ sans BIOS externe. Sa compatibilité varie selon le jeu. La sélection a lieu avant le lancement. Un échec après démarrage ne bascule pas de cœur. On peut ajouter la variable Docker `PG_PS2` et choisir `auto`, `pcsx2` ou `play`. Les sauvegardes de Play! et PCSX2 sont séparées.
- Les jaquettes en ligne envoient le titre du jeu à GitHub si l’option est activée. L’audio expérimental utilise la sortie du Launcher. Les deux options sont désactivées par défaut.

Le test de préparation vérifie les symboles et les formats de 22 cœurs pour 28 systèmes. Des programmes originaux vérifient l’image pour PS2 via Play!, Wii, GameCube, SNES, GB, GBC, GBA, Master System, Game Gear, Mega Drive, SG-1000, DS et PlayStation. Comète sur NES vérifie le parcours complet sur deux écrans simulés. Aucune de ces vérifications ne certifie la compatibilité des jeux commerciaux.

Pour faire un diagnostic avec les ROM locales, fermer la partie et lancer **une** des commandes sur l’hôte après préparation. Un conteneur temporaire utilise les mêmes dossiers en lecture seule, sans réseau. Les sauvegardes de test restent temporaires. Une absence d’image en 24 secondes peut aussi indiquer un démarrage lent. Vérifier les jeux à la main. Le journal peut contenir leurs noms.

```bash
bash Portall-Community.sh jeux ps2 wii
bash Portall-Community.sh jeux
```

La première commande cible les consoles indiquées. La seconde essaie le premier jeu reconnu de chaque système sauf la Vita. `IMAGE DÉTECTÉE` signifie que des images contrastées ont été observées, y compris d’éventuels écrans d’erreur. Les autres résultats distinguent blocage, arrêt, absence de jeu et image non confirmée. Pour un titre particulier, le lancer sur l’écran puis lire `docker logs --since 2m PortallGames-Plus 2>&1 | tail -100` sur Unraid.

## Quick setup in English

Extract the [SD ZIP](../../downloads/PortallGames-0100-SD.zip) and copy `apps/PortallGames` to the SD card. Keep old versions outside the apps folder. Open the app and note its eight-character ID. Create a private PortallGames share in Unraid. Download the [installer](../../downloads/Portall-Community.sh) into appdata and verify its hash. Run `bash Portall-Community.sh installer YOUR_ID` for a new setup. Choose Docker → Add Container → PortallGames-Plus. Existing users run `bash Portall-Community.sh preparer`, wait for the tests, then edit the existing repository field to `portall-games:1.0-catalogue4`. Add `--shm-size=512m` in Advanced View → Extra Parameters before applying to an existing container. The new template already includes it. Keep your old tag for rollback.

Copy your own games to `PortallGames/roms/<system>`. The guest reads this folder and writes saves under `/data`. Select opens settings, Start imports, A plays, L + R pauses. Use **Settings → Controllers** to inspect up to four slots. Hold Select + B to leave. Compatibility depends on your Launcher, controller and game. Enable covers and audio only if wanted. Online covers send game titles to GitHub. Run `bash Portall-Community.sh jeux ps2 wii` to probe one title per selected system without touching real saves. PCSX2 needs a personal BIOS under `roms/bios/ps2`. Play! is an alternative for compatible formats. Image detection alone cannot confirm playability.

For Vita3K, xemu and Xenia Edge, see the [system requirements](SYSTEMS.md#fichiers-personnels-et-rendu). Run `bash Portall-Community.sh diagnostic` to count games and test rendering with Comète. Only the live app installs Vita content into persistent storage. The new image preserves the active Catalogue 3 Play! adapter on upgrades, including PAL1.

## Developer checks

```bash
bash console/salon/stage.sh python3 -m unittest test_salon test_team test_resources test_unraid
bash console/salon/stage.sh python3 ../community/check_input.py
python3 -B console/community/package.py
python3 -B console/community/test_download.py
bash downloads/Portall-Community.sh ci
```

Rebuild the client with `python3 client/build.py --sdk /path/to/papp-sdk --one` and copy the resulting PAPP to `console/community/portallgames/portallgames.papp` before packaging. The [Store ZIP](../../downloads/PortallGames-0100-Store.zip) contains only the community folder. Validate in the Launcher checkout with `python3 tools/community.py`. Hardware testing should precede an upstream submission.
