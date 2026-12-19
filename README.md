# PortallGames 1.0 · Catalogue 4 · Test

[Setup / Installation](console/community/README.md) · [PAPP 0.10.0 SD](downloads/PortallGames-0100-SD.zip) · [Serveur Unraid](downloads/Portall-Community.sh) · [Dossier Store pour relecture](downloads/PortallGames-0100-Store.zip)

**Mise à jour Unraid** · Ajouter `--shm-size=512m` aux paramètres supplémentaires du conteneur existant pour Dolphin.

Le [guide des 28 systèmes](console/community/SYSTEMS.md) détaille les essais Vita3K, xemu et Xenia Edge. Après préparation, lancer `bash Portall-Community.sh diagnostic` sur Unraid pour vérifier les fichiers et les pilotes vidéo.

Dix langues, diagnostic de quatre ports manette et détection de la résolution du Launcher. Le serveur x86-64 utilise RetroArch. Dolphin inclut ses ressources Sys. La PS2 dispose de PCSX2 et de Play! en secours. Les tests de lancement sont documentés dans le guide.

![PortallGames, bibliothèque de démonstration](console/community/portallgames/screenshot.png)

## Versions antérieures

# PortallGames 1.0 · Catalogue 2 pour Unraid

[Mise à jour de PortallGames-Plus](downloads/Portall-Suite.sh) · [Guide, nettoyage ciblé et retour arrière](console/salon/README.md)

Bibliothèque tactile et manette, jaquettes, import depuis le partage privé et profils vidéo adaptés au Launcher. Nécessite le catalogue 1 local. Le script affiche un bilan par défaut.

![Menu du catalogue 2 sur un écran simulé](console/salon/apercu.jpg)

# PortallGames 1.0 · Aperçu 2 Intel

[Extension Unraid](downloads/PortallGames-1-preview2-Unraid.tgz) · [Guide Intel et retour arrière](console/gpu/README.md) · [SHA-256](downloads/PortallGames-1-preview2.sha256)

Cette extension réutilise la Preview 1 déjà installée. Les clients PortallGames et PortallAuto 0.7.1 restent compatibles. Lancer `bash gpu/start.sh` depuis le dossier d’extraction. L’archive se reconstruit avec `python console/gpu/package.py`.

# PortallGames 1.0 · Premier aperçu

Un seul conteneur Unraid, un client P4 et une bibliothèque en français. RetroArch lance directement le jeu sélectionné. PortallAuto 0.7.1 reste compatible.

[Guide et commandes](console/README.md) · [Unraid](downloads/PortallGames-1-preview1-Unraid.tgz) · [Carte SD](downloads/PortallGames-1-preview1-SD.zip) · [Empreintes SHA-256](downloads/PortallGames-1-preview1.sha256)

![Bibliothèque sur écran simulé](console/preview.png)

Pour compiler le client avec la chaîne Espressif et pyelftools, lancer `python client/build.py --sdk /chemin/papp-sdk --one`. Pour recréer les archives, exécuter `python console/package.py client/build/PortallGames.papp`. Le guide décrit le test à partir de ces archives.

## Prototypes précédents

# PortallGames 0.3.2 · Unraid

[Installation pour les testeurs et mise à jour de l’icône VM](batocera/README.md) · Client ESP32-P4 inchangé (0.3.0).

# PortallGames 0.3.0 — VM Batocera

![Icône PortallGames](client/icon.png)

[Guide Unraid](batocera/README.md) · [PAPP 0.3.0](downloads/PortallGames-SD-0.3.0.zip) · [Passerelle](downloads/Batocera-Bridge.tar.gz)

# PortallGames 0.2.0 — NES

[Installer le serveur NES et jouer à Comète](nes/README.md) avec le client PAPP 0.1.0.

# PortallGames 0.1.0

Prototype ORBIT pour P4Launcher et Docker. [Installation](Installation.txt) · [Compilation](BUILD.txt)

Tests en simulation sur cinq résolutions. Essais sur carte à effectuer. Le diagnostic USB Bluetooth ne réalise pas encore l’appairage. Utiliser uniquement sur un réseau de confiance.
