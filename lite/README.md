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

Utiliser Bas, Entrée puis Échap pour consulter la liste Nintendo et revenir. Le test s’arrête à la sélection du jeu. RetroArch est absent. Aucun disque persistant ni réseau. Cette image de développement utilise DRM/KMS avec rendu CPU. Le journal qemu.log mesure uniquement l’initialisation du lanceur. Le portage Buildroot, VirGL et les essais sur P4 restent à faire.
