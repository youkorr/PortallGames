# Portall-RetroArch • essai Lakka X11 6.1 sur Tower

Archive à extraire dans un nouveau dossier permanent de /mnt/user/appdata/portall-games.
Arrêter les essais PortallPad, quitter tout jeu puis éteindre Batocera depuis son menu.
Ouvrir PortallGames (5010) sur le Waveshare 192.168.1.18. Lancer bash install.sh.
Le script reprend l’image Docker de portall-games-batocera et monte bridge.py en lecture seule.
Lakka utilise son disque SATA virtuel comme support persistant. Laisser démarrer live et
terminer le redimensionnement. Ne pas sélectionner installer. VNC local 127.0.0.1:5996.
Les 1024 × 600 demandés au GPU virtuel ne garantissent pas la résolution choisie par Lakka.
Le test utilise les touches clavier VNC. L’agent Python de Batocera pour PortallPad
n’est pas installé dans Lakka. Le Bluetooth reste sur le P4. Ne pas activer SSH par défaut.
Le fichier Comete.nes fourni peut être importé via le partage ROMs si Samba est activé dans Lakka.

Pour revenir à Batocera, quitter le jeu et éteindre Lakka via RetroArch.
Après confirmation de l’arrêt par virsh domstate Portall-RetroArch, utiliser
docker stop portall-games-lakka puis virsh start Portall-Batocera et docker start portall-games-batocera.
Pour revenir à Lakka, éteindre Batocera puis lancer bash install.sh start depuis ce dossier.
La VM et le Docker Lakka ne démarrent pas automatiquement.
