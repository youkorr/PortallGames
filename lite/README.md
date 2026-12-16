# PortallGames Lite — essai x86-64 hors écran

Lanceur original de [Gil Tal](https://github.com/giltal/RetroArch-PI/tree/32688c5bb34904707c28fc1f9ad1559b01d4753d), GPL-2.0-or-later selon son NOTICE. Les fichiers de test de ce dossier sont sous GPL-2.0-or-later. Les composants tiers conservent leurs licences. Vérifier séparément les droits de chaque cœur avant diffusion d’une image.

![Rendu 1024 × 600](preview.png)

Sur Debian 13 amd64 avec curl, gcc, git, file, dpkg, pkg-config, libsdl2-dev, libsdl2-ttf-dev, libsdl2-image-dev, libdrm-dev, libfreetype-dev, zlib1g-dev et fonts-dejavu-core, depuis ce dossier dans le dépôt complet :

```sh
git clone https://github.com/giltal/RetroArch-PI.git gil
git -C gil checkout --detach 32688c5bb34904707c28fc1f9ad1559b01d4753d
bash test.sh gil
```

Le test compile le lanceur original sans le paramètre Cortex-A53, puis compile une variante de test temporaire. Elle remplace les chemins de polices et ROM, sélectionne Nestopia à la place de FCEUmm et dessine dans deux tampons en mémoire sans périphérique DRM. Elle vérifie la détection du fichier du cœur et de Comete.nes. Elle ne lance ni RetroArch ni le jeu. Aucun binaire du lanceur distribué.

Prochaine validation dans QEMU avec noyau x86-64, VirtIO GPU, DRM/KMS et clavier virtuel. Examiner les raccourcis du lanceur et le retour de RetroArch avant de connecter le P4. Conserver Batocera séparé. Aucun temps de démarrage mesuré.

## Premier démarrage en VM

![Capture QEMU VirtIO](qemu.png)

Même environnement Debian 13 amd64 que ci-dessus, avec cpio, xz-utils, gzip et qemu-system-x86. Le script télécharge le noyau Debian 6.12.117, BusyBox et Nestopia, vérifie leurs SHA-256 et assemble deux fichiers de démarrage direct. Pour un essai local, sans installation sur le serveur :

```sh
bash image.sh gil
qemu-system-x86_64 -accel tcg -m 768 -nic none -vga none -device virtio-vga \
  -kernel out/linux -initrd out/initrd.gz -serial stdio \
  -append 'console=ttyS0 quiet video=Virtual-1:1024x600@60' -no-reboot
```

## Jouer à Comète

![Comète via la passerelle](playing.png)

La VM lance RetroArch 1.20 et Nestopia depuis le menu de Gil. Le module console.c utilise les tampons DRM de Gil avec SDL2 logiciel et le clavier PS/2 virtuel. Pas de VirGL, ni audio, ni sauvegardes persistantes. Les messages ALSA et MIDI dans qemu.log correspondent à cette limitation. Utiliser uniquement la ROM fournie. Le prototype fonctionne en mémoire et exécute les programmes en root dans la VM sans réseau ni disque.

Test QEMU avec le P4 simulé sur Linux, depuis lite dans le dépôt complet, avec Pillow installé. Ajouter aux options QEMU ci-dessus les paramètres suivants.

```
-machine q35 -smp 2 -name guest=Portall-Lite -vnc 127.0.0.1:96
```

Dès que le menu apparaît, lancer `python3 check.py` depuis un dossier temporaire avec le chemin absolu du script pour enregistrer les quatre captures dans ce dossier. Le test vérifie les déplacements gauche et droite et le retour. Le VNC local sans mot de passe est réservé aux hôtes de confiance.

## Essai Unraid sur installation existante Waveshare

Décompresser l’archive Lite dans /mnt/user/appdata/portall-lite puis se placer dans lite. Le script suppose que le conteneur portall-games-batocera existe avec son image et la variable PANEL. Prévoir plusieurs Go disponibles pour Docker et Internet pour construire localement. Le script Unraid reste à tester sur matériel.

1. Lancer `bash unraid.sh build`. La construction ne change aucune VM.
2. Arrêter la passerelle Batocera avec `docker stop portall-games-batocera`. La VM Batocera peut rester active si la mémoire disponible suffit.
3. Ouvrir PortallGames sur le Waveshare et lancer `bash unraid.sh start`. La VM temporaire utilise le port local 5996. Voir `docker logs --tail 10 portall-games-lite`.
4. En mode MENU, appuyer sur Bas puis A pour Nintendo puis A pour Comète. Jouer avec gauche et droite, B quitte le jeu. Si la barre indique JEU, utiliser Y pour revenir au mode MENU.
5. Pour terminer, quitter le jeu puis lancer `bash unraid.sh stop`. Cette commande coupe la VM temporaire identifiée par son UUID et perd son contenu en mémoire. Si Batocera tourne toujours, lancer `docker start portall-games-batocera`. Sinon redémarrer sa VM avant sa passerelle.

Le test ne modifie ni le XML ni le disque de Batocera. Il n’installe aucun démarrage automatique.
