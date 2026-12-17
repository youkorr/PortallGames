# PortallAuto 0.7.1 — essai Debian sur Unraid

Nécessite Portall-Debian déjà démarrée, sa manette virtuelle sur 15061, VNC sur 5995 en local et le conteneur portall-games-debian déjà installé. Cette mise à jour réutilise son image. Elle ne crée aucune VM. PortallAuto 0.7.1 lit papp_disp_info du launcher et transmet les dimensions logiques au début de chaque session TCP (PG2 suivi de deux entiers 16 bits little-endian). La passerelle adapte le JPEG et les commandes tactiles sans modifier la résolution interne de Debian. Les anciens clients sans dimensions gardent le mode de compatibilité 1024 × 600. Mettre à jour la passerelle et la PAPP ensemble.

1. Copier le dossier apps de PortallAuto-071-SD.zip sur la carte SD. Conserver le firmware FIX2. Retirer toute ancienne mise à jour en attente avant de redémarrer.
2. Sur Unraid, arrêter uniquement la passerelle avec docker stop portall-games-debian.
3. Ouvrir PortallAuto sur la carte connectée au Wi-Fi. Relever son ID de huit caractères.
4. Extraire PortallAuto-071-Unraid.tgz puis lancer bash auto/start.sh et saisir cet ID. Le conteneur portall-games-auto conserve le choix tant qu'il existe. Pour relancer après arrêt, démarrer la VM puis docker start portall-games-auto.
5. Pour changer de carte, relancer bash auto/start.sh avec le nouvel ID. Pour revenir à PortallPad, lancer bash auto/start.sh retour et rouvrir PortallPad.

En attente de connexion, la carte diffuse chaque seconde son ID dérivé de la MAC et son port TCP libre (5011 à 5019) sur UDP 15062. À chaque reconnexion la passerelle utilise l'IP source de la nouvelle annonce. Après un changement de Wi-Fi, rouvrir l'application si nécessaire. Sur un réseau qui bloque les diffusions, saisir IP:port affichés à la place de l'ID. Le mode manuel prend aussi en charge PortallGames 5010 (clavier) et PortallPad 5011 (manette). Il ne suit pas les changements d'adresse.

Utiliser uniquement sur un réseau local privé de confiance. L'ID est public, sans authentification ni chiffrement. Ne rediriger aucun port sur Internet. La passerelle ne choisit pas entre les VM. Les anciennes applications ne diffusent pas d'annonce.

Diagnostic avec docker logs --tail 20 portall-games-auto. Ne pas lancer deux passerelles pour le même écran.

Passerelle 0.7.2 pour PortallAuto 0.7.1

bash auto/start.sh 192.168.1.18:5011 keyboard utilise le clavier VNC pour contourner le canal virtio 15061. Adapter l’adresse ou utiliser l’ID de la carte. Le mode keyboard est le choix par défaut. Croix et stick gauche donnent les flèches, A valide, B revient, X et Y envoient x et z. La touche tactile EXIT ouvre le menu F1. Les axes analogiques complets nécessitent virtio. Le mode auto tente virtio puis utilise le clavier en cas d’erreur de connexion ou d’écriture. Une connexion ouverte sans lecteur actif peut rester silencieuse. Le mode virtio conserve le fonctionnement précédent. Ne pas exposer VNC sur le réseau.
