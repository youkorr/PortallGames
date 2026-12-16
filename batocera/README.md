# PortallGames 0.3.2 · Batocera sur Unraid

![PortallGames](portallgames.png)

Prototype de console distante pour P4Launcher. La VM exécute Batocera et son interface EmulationStation. La passerelle Docker lit le framebuffer QEMU local, envoie des JPEG au P4, puis traduit la manette et le tactile en touches clavier. Une carte à la fois. Aucun serveur supplémentaire dans Batocera.

## VM déjà installée en 0.3.0

Pour ajouter uniquement le logo à la VM, exécuter les quatre premières lignes du bloc ci-dessous puis remplacer la dernière par `bash batocera/icon.sh`. Le script conserve les métadonnées vmtemplate existantes. Actualiser Unraid. Si Docker affiche un point d’interrogation, lancer ensuite `bash batocera/docker-icon.sh`. Le script copie le PNG vérifié dans les deux caches Docker Manager et actualise uniquement le chemin de cette icône dans docker.json avec jq. La VM et le conteneur restent en marche. La correction est automatique lors des nouvelles installations. Le PAPP 0.3.0 reste identique.

## Nouvelle installation Unraid

1. Sauvegarder l’ancien dossier SD apps/PortallGames puis copier le dossier apps du [ZIP SD](https://raw.githubusercontent.com/youkorr/PortallGames/v0.3.0/downloads/PortallGames-SD-0.3.0.zip). Remplacer aussi icon.png. Relancer le Launcher pour rafraîchir l’icône. Ouvrir PortallGames et vérifier son IP.
2. Prévoir KVM, br0, 3 Gio de mémoire disponible, 25 Gio de stockage libre et une connexion Internet. L’installation récupère et vérifie l’image de base 0.1.0 si elle manque. Le logo est installé automatiquement pour la VM et référencé par le conteneur Docker. Lire [install.sh](install.sh) et [vm.xml](vm.xml). Le script est destiné à Unraid x86-64 et se lance en administrateur. Il utilise un disque fichier neuf dans /mnt/user/domains/Portall-Batocera, sans modifier les disques physiques. Aucun passthrough GPU. Aucun démarrage automatique. Ajuster l’adresse du P4 dans la dernière ligne.
3. Depuis le terminal Unraid exécuter le bloc suivant.

```bash
mkdir -p /mnt/user/appdata/portall-games/v031 &&
cd /mnt/user/appdata/portall-games/v031 &&
curl -fL https://raw.githubusercontent.com/youkorr/PortallGames/v0.3.2/downloads/Batocera-Bridge.tar.gz -o bridge.tgz &&
tar xzf bridge.tgz &&
bash batocera/install.sh 192.168.1.123
```

Le téléchargement officiel Batocera 44 est volumineux. [Source](https://batocera.org/download) et [contrôle MD5 du miroir](https://mirrors.o2switch.fr/batocera/x86_64/stable/last/batocera-x86_64-44-20261116.img.gz.md5). MD5 sert à détecter une corruption. Le script ne remplace jamais une VM existante. Il arrête uniquement les anciens conteneurs de jeux connus après le démarrage de la VM. Attendre la fin du premier démarrage et le redimensionnement automatique. Un redémarrage de la VM peut être nécessaire. Pas de ROM utilisateur importée automatiquement.

## Commandes

- MENU par défaut. Croix ou stick gauche, A pour Entrée, B pour Échap, Start et Select pour F1/F2. Le clavier utilise les flèches, Entrée, Échap et Y.
- Y ou bouton MENU/JEU en bas à droite change de profil. En JEU, A/B/X envoient x/z/s, L/R envoient q/w, Start envoie Entrée et Select Maj droite. ESC en bas envoie Échap. Régler les touches dans Batocera selon l’émulateur. Le périphérique vu par la VM est un clavier, sans axes analogiques. Toucher la barre pour les actions indiquées. Sur l’image, tiers gauche directionnel, centre B, droite A.
- HOME ou trois doigts 1,5 s quitte le PAPP. Quatre doigts une seconde pour les statistiques. Laisser le Launcher gérer le dongle. Audio distant différé.

## Vérification et reprise

```bash
virsh domstate Portall-Batocera
virsh domdisplay Portall-Batocera
docker logs --tail 15 portall-games-batocera
```

La console VNC doit rester sur 127.0.0.1:5998. Ne pas l’exposer au réseau. Le pont utilise le réseau hôte et vérifie le nom de la VM. Le lien P4 utilise TCP 5010 sans chiffrement ni authentification, sur LAN de confiance uniquement. La VM est raccordée au LAN par br0. Sécuriser les services réseau Batocera dans ses réglages. Ne pas démarrer plusieurs serveurs vers la même carte.

Pour arrêter, quitter Batocera proprement depuis son menu, puis exécuter `docker stop portall-games-batocera`. Pour reprendre après arrêt, `virsh start Portall-Batocera` puis `docker start portall-games-batocera`. Si le disque a été créé mais la définition échoue, vérifier le message de virsh et conserver les fichiers. Ne pas relancer l’installation sur un dossier existant. Les anciennes versions restent disponibles avec `docker start portall-games-nes` ou `docker start portall-games` après arrêt du pont.

## Limites des essais

Client compilé avec le SDK de Gil. Pont testé avec QEMU (affichage BIOS et écho clavier) et P4 simulé. Démarrage de Batocera 44 et fonctionnement sur Tower, Tab5 et Waveshare à vérifier. Vidéo virtuelle 2D et rendu logiciel, 640×360 avec barre tactile, plafond 30 images/s. Les performances 3D et les raccourcis varient selon le système invité. Pas de promesse de compatibilité de tous les émulateurs.

### Waveshare 1024 × 600 sur installation existante

Depuis le dossier contenant bridge.py et waveshare.sh sur Unraid, lancer
`bash waveshare.sh`. Le script conserve le conteneur précédent arrêté et
monte le fichier bridge.py en lecture seule. Garder ce dossier en place.
Toucher le coin supérieur droit pour afficher ou masquer les boutons.
Les proportions restent intactes. Le débit dépend du réseau et du décodeur.
Retour au conteneur précédent avec `bash waveshare.sh retour`.
Ne pas lancer install.sh pour cette mise à jour.
