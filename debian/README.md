# Portall-Debian • Tower test 1

Décompresser dans un répertoire permanent distinct, par exemple /mnt/user/appdata/portall-games/debian01.
Éteindre les VM de jeux, arrêter leurs passerelles. Le script ne les arrête pas lui-même.
Lancer bash install.sh install pad pour PortallPad (5011), ou bash install.sh pour PortallGames (5010).
L’image cloud Debian 13 Generic est vérifiée par SHA-512. Le premier démarrage nécessite DHCP,
Internet et plusieurs minutes de téléchargement. Attendre la ligne Portall services installés
dans /mnt/user/domains/Portall-Debian/boot.log. Éviter de publier ce journal en entier.
Ne pas effacer seed.img. Le fichier user-data est généré par pack.py depuis guest.sh.
12 Gio virtuels, 2 Gio RAM, 2 vCPU. La VM et la passerelle ne sont pas en démarrage automatique.
Aucun mot de passe n'est créé. La VM n'utilise pas SSH pour le pilotage.
RetroArch tourne sous player avec audio désactivé, RGUI, GL et repli logiciel Mesa.
La configuration ne se réécrit pas à la sortie. Choisir Load Core > Nestopia puis
Load Content > /home/player/roms/Comete.nes. La croix déplace le vaisseau.
Avec PortallPad toucher en haut à droite pour les axes. EXIT maintenu deux secondes
ferme RetroArch et le service le relance au menu. Sauvegarder avant.
Transport non authentifié entre P4 et Tower sur LAN de confiance uniquement.
VNC sur 127.0.0.1:5995. Canal manette local 127.0.0.1:15061 vers org.portall.pad.
Pour relancer ou changer de profil, bash install.sh start pad ou bash install.sh start classic
recrée seulement le Docker de ce test, sans réinstaller Debian.
Pour revenir à Batocera, quitter le jeu puis docker stop portall-games-debian et
virsh shutdown Portall-Debian. Vérifier l’arrêt avant de démarrer Batocera et son Docker.
Lakka conserve son réglage SSH sur disque. Le retirer avant de la remettre en service.
