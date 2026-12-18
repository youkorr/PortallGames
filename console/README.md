# PortallGames 1.0 · Premier aperçu

Sur Unraid x86-64, un conteneur lance RetroArch et transmet l’image à une carte ESP32-P4. La bibliothèque française se pilote à la manette et au toucher. Le jeu original Comète est inclus pour le premier essai.

## Essayer sans changer de firmware

1. Vérifier que le partage privé `PortallGames` existe dans Unraid. Le compte Windows doit pouvoir y écrire, et l’utilisateur Unraid `nobody` doit pouvoir lire les jeux. Utiliser uniquement des fichiers de confiance.
2. Sur le P4 connecté au Wi-Fi, ouvrir **PortallAuto 0.7.1** si elle est déjà installée. Sinon, copier `apps/PortallGames` du ZIP sur la SD, puis ouvrir **PortallGames**. La PAPP de cet aperçu porte la version 0.9.0. Pour conserver une ancienne version du même nom, sauvegarder son dossier hors de `apps` avant la copie. Ne garder qu’une version active. Aucune mise à jour du Launcher ni du C6.
3. Relever l’ID à huit caractères. Fermer tout jeu en cours sur la précédente passerelle. Dans le dossier d’extraction du TGZ sur Unraid, lancer `bash one/start.sh` puis saisir l’ID. Il est également possible de le donner directement comme premier argument.
4. Le premier démarrage construit l’image localement. Prévoir Internet, environ 3 Gio libres dans le stockage Docker et au moins 1,5 Gio de mémoire disponible. Le script teste les huit modules puis lance Comète avec un écran simulé. Après réussite, il arrête uniquement l’ancienne passerelle `portall-games-auto` identifiée par son étiquette et lance `portall-games-one`. Il ne modifie aucune VM. Arrêter les autres passerelles PortallGames éventuellement actives sur cette carte.
5. Ouvrir la PAPP si nécessaire. La carte annonce son adresse et son port sur le réseau local. Le serveur lit la résolution du Launcher à chaque connexion. Lancer Comète puis un jeu personnel.

L’ID de l’écran est public et ne constitue pas un mot de passe. Utiliser un réseau local privé de confiance avec diffusion UDP 15062 et TCP 5011 à 5019 vers le P4. Aucune redirection sur Internet. Le conteneur utilise le réseau hôte pour recevoir les annonces. Il tourne sans privilèges, avec deux CPU au maximum et 2 Gio de mémoire, sans accès direct au GPU, aux périphériques USB ou au socket Docker.

## Jouer

| Action | Manette | Écran |
|---|---|---|
| Choisir | Haut et bas | Toucher le titre |
| Changer d’onglet | Gauche et droite | Mes jeux, Favoris, Récents |
| Changer de page | L ou R | Précédent ou Suivant |
| Lancer | A | Jouer |
| Favori | Y | Étoile |
| Relire les dossiers | X | Actualiser |
| Voir les commandes en jeu | — | Toucher l’écran puis + |
| Pause | L1 et R1 ensemble | II en haut à droite |
| Reprendre | B | Reprendre |
| Retour aux jeux | En pause, bas puis A | Quitter le jeu |

**Sauvegarder dans le jeu avant de le quitter.** Une déconnexion ferme aussi le jeu. Les sauvegardes prises en charge, les favoris et les titres récemment lancés sont dans `/mnt/user/appdata/portall-games/one-data`. Les sauvegardes de l’ancienne VM restent séparées. La liste Récents n’est pas une sauvegarde instantanée.

## Dossiers

Sous `/mnt/user/PortallGames/roms`, conserver les jeux décompressés dans les dossiers ci-dessous. Le montage est en lecture seule. Actualiser après la fin de la copie. Pour une jaquette, ajouter un fichier de même nom en .jpg ou .png à côté du jeu.

| Dossier | Formats | Cœur |
|---|---|---|
| psp | ISO, CSO, PBP | PPSSPP |
| psx | CHD, PBP, CUE avec pistes associées | PCSX ReARMed |
| nes | NES | Nestopia |
| snes | SFC, SMC | bsnes-mercury Performance |
| gb, gbc | GB, GBC | Gambatte |
| gba | GBA | mGBA |
| nds | NDS | DeSmuME |
| megadrive, mastersystem, gamegear | MD, GEN, BIN pour la Mega Drive, SMS pour la Master System, GG pour la Game Gear | Genesis Plus GX |

Les BIOS éventuellement requis doivent être fournis par le joueur dans `one-data/system`. Aucun jeu commercial ou BIOS n’est fourni. Les autres dossiers du partage sont ignorés. Certains titres PBP ont besoin d’écrire près du jeu. Préférer une ISO pour le premier essai PSP.

## Diagnostic et retour

- Pour voir la connexion, lancer `docker logs --tail 30 portall-games-one`. En cas d’échec avant le démarrage, consulter `one/autotest.log`.
- Pour relancer sur la même carte, exécuter `bash one/start.sh ID` après avoir remplacé ID. Pour un autre ID, arrêter puis retirer uniquement le conteneur `portall-games-one` dans Unraid en conservant image et appdata, puis relancer le script.
- Pour revenir à la version 0.7, vérifier que la VM Portall-Debian-Plus est démarrée puis exécuter `bash one/start.sh retour`. Le nouveau conteneur sera arrêté et l’ancienne passerelle relancée. L’application PG2 reste compatible.
- Après un redémarrage du serveur, démarrer uniquement le conteneur souhaité. Le script ne change pas les réglages de démarrage automatique d’Unraid.

## Portée de cet aperçu

Le jeu tourne avec Xvfb et Mesa en rendu logiciel. Le transfert JPEG est plafonné à 30 images/s. Le débit réel dépend du jeu et du réseau. Les ACK mesurent les présentations confirmées par le client. Le son reste coupé. Un joueur, sans stylet DS ni réglages avancés. Les sticks passent directement par l’interface d’entrée Libretro. Les commandes tactiles restent numériques.

Les essais avec écran simulé couvrent la NES et la PSP. Le chargement des bibliothèques des autres systèmes ne garantit pas la compatibilité des jeux. Cet aperçu ne reprend pas tous les cœurs de Debian Plus.

RetroArch et cinq modules proviennent de Debian 13. Le script télécharge les trois autres modules Linux x86-64 et les ressources PPSSPP sur [Libretro Buildbot](https://buildbot.libretro.com/). Ces versions quotidiennes peuvent évoluer. Le script compare le CRC à l’index du serveur, contrôle le format ELF et affiche les empreintes des fichiers. Les licences de chaque projet s’appliquent séparément, notamment les conditions non commerciales de Genesis Plus GX. L’archive contient les scripts, l’icône et Comète. La construction de l’image reste locale.
