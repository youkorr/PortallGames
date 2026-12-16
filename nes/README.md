# PortallGames 0.2.0 · NES

Extension pour l’image locale portall-games:0.1.0 sur Unraid x86-64 et le PAPP 0.1.0. Aucun changement de carte SD. Le serveur exécute le cœur Libretro Nestopia de Debian et transmet les images par TCP 5010 au P4. Réseau local de confiance uniquement.

Depuis ce dossier, lancer `bash install.sh 192.168.1.18` en adaptant l’IP et les CPU 10,11 au besoin. Le script télécharge le paquet Debian, vérifie son SHA-256, construit et teste la nouvelle image, crée portall-games-nes et arrête les anciens serveurs ORBIT actifs avant de démarrer la NES. Il ne supprime aucun conteneur. Si le test échoue, les anciennes sessions restent intactes.

**Comète** démarre si le dossier est vide. Place le vaisseau sous les cristaux pour augmenter le compteur. Un raté remet le score à zéro. Utilise la croix ou le stick gauche. Au tactile la croix est centrée à 20 % de la largeur et à mi-hauteur. Touche à gauche ou à droite de ce centre dans les 40 % de gauche. Les zones suivantes sur toute la hauteur correspondent à Select, Start (RUN), B et A. Commandes sur manette via le Launcher.

**Tes jeux**. Copie tes propres ROM iNES non compressées dans `/mnt/user/appdata/portall-games/roms/nes/`. Au démarrage, le premier .nes par ordre alphabétique est chargé. Pour choisir un titre, place son fichier seul ou préfixe son nom par 00, puis lance `docker restart portall-games-nes`. Les fichiers sont montés en lecture seule. La variable facultative ROM sélectionne un nom exact. Une ROM incompatible peut empêcher le démarrage. Contrôler avec `docker logs --tail 10 portall-games-nes`.

Prototype silencieux, un joueur, cadence NTSC, sans sauvegarde persistante ni catalogue. L’image 320×240 est étirée par le client. Les essais utilisent un P4 simulé. Pour revenir à ORBIT, arrêter portall-games-nes et démarrer un seul ancien conteneur.

## Construction de la cartouche originale

Avec cc65, exécuter `ca65 comete.s -o cart.o` puis `ld65 -C cart.cfg cart.o -o Comete.nes`. Le jeu original et les fichiers de cette extension sont fournis sous licence MIT (voir LICENSE à la racine). Le cœur est téléchargé séparément par le script. [Sources et licences du paquet Nestopia](https://packages.debian.org/trixie/libretro-nestopia).
