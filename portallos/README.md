# PortallOS

Notre propre launcher pour l'écran **Waveshare ESP32-P4-WIFI6-Touch-LCD-7B** (1024×600). Écrit de zéro : ce n'est pas une copie modifiée du [launcher de Gil](https://github.com/giltal/ESP32_P4_Launcher). Il s'installe à côté de lui et sait lui rendre l'écran.

**Version 0.1.0, un essai.** Elle a tourné sur PC, avec le vrai serveur PortallRetro. Elle n'a pas encore été essayée sur un vrai écran.

## Ce qu'il fait

- **PortallRetro 1.1.5** est dans le launcher : une touche, et le jeu arrive.
- **Enceinte et manettes Bluetooth** par une clé USB, avec le moteur de [Portall](https://github.com/youkorr/esphome_esp-video). Les clés Realtek RTL8761BU (TP-Link UB500) reçoivent leur programme au branchement.
- **Une barre par-dessus le jeu** : reprendre, volume, mesures, essai du son, quitter.
- **L'essai du son** mesure le débit du même jeu avec et sans le son Bluetooth, deux fois chacun, en une minute et demie environ. Il dit si le son freine le Wi-Fi, et si c'est le processeur.

## L'installer

Le launcher de Gil l'installe comme une mise à jour. Le Wi-Fi, les réglages et les jeux de la carte SD restent.

Depuis Tower, `bash PortallOS-essai.sh ADRESSE_DE_L_ECRAN` ([le script](../downloads/PortallOS-essai.sh)) envoie l'image, puis dit quoi faire à chaque étape de l'essai. À la main :

1. Copier `PortallOS-0.1.0-waveshare7b.bin` sur la carte SD sous le nom `/update/launcher.bin`.
2. Redémarrer l'écran, puis toucher « Install » à la question du launcher.
3. PortallOS démarre et demande s'il faut le garder.

**Par un câble USB** : `PortallOS-0.1.0-waveshare7b-complet.bin` contient tout, chargeur compris. Il se flashe à l'adresse `0x0` avec [l'outil d'Espressif](https://espressif.github.io/esptool-js/), dans Chrome ou Edge. Il efface les réglages gardés dans l'écran (appairages Bluetooth, DevLink) et prend la place du launcher de Gil. Pour revenir à celui-ci, flasher son fichier complet de la même façon.

Dans tous les cas, PortallOS lit le Wi-Fi dans `/config/wifi.txt` sur la carte SD (`ssid=…` et `password=…`), et à défaut celui déjà enregistré par l'autre launcher.

## Revenir au launcher de Gil

Quand PortallOS est installé à côté de lui :

- **Avant « Garder »** : couper le courant suffit.
- **Après** : Réglages, « Revenir au launcher de Gil ».
- **Tout seul** : si PortallOS plante trois fois de suite au démarrage.

Le launcher de Gil renomme le fichier en `launcher.done` après l'avoir installé. Pour remettre PortallOS, il faut copier le fichier à nouveau.

## Pendant un jeu

| Geste | Effet |
|---|---|
| Bouton central de la manette (HOME), ou Select + Start pendant 1 s | ouvre ou ferme la barre |
| Quatre doigts sur l'écran | ouvre la barre |
| Trois doigts pendant 1,5 s | quitte PortallRetro |

## Si quelque chose ne va pas

L'écran donne deux pages à lire, sans rien pouvoir y changer. Le nom du Wi-Fi, son mot de passe et le numéro de l'écran y sont rayés.

- `http://ADRESSE_DE_L_ECRAN/etat` : mémoire, processeur, Wi-Fi, Bluetooth, dernier plantage, résultat de l'essai du son.
- `http://ADRESSE_DE_L_ECRAN/journal` : les dernières lignes du journal.

## Pas dans cette version

- Le haut-parleur de l'écran : le son sort seulement sur une enceinte Bluetooth.
- Les manettes branchées en USB : la prise sert à la clé Bluetooth. L'Atom Lite n'est pas reconnu non plus.
- Un clavier pour entrer le Wi-Fi, les mises à jour depuis l'écran, les autres applications, les autres écrans.

## Le fabriquer

GitHub le fait à chaque changement ([portallos.yml](../.github/workflows/portallos.yml)). Avec `[publier]` dans le message du commit, l'image va dans `downloads/` avec son empreinte.

Ailleurs, avec ESP-IDF 5.5.6 : `idf.py build` dans ce dossier. Les cartes SD de 64 Go et plus demandent en plus `FF_FS_EXFAT` à 1 dans `components/fatfs/src/ffconf.h` d'ESP-IDF.

Le nom du projet reste `launcher_waveshare_p4_7b` : c'est ce que le launcher de Gil vérifie avant d'installer.

## L'essayer sans l'écran

```bash
python3 -B portallos/outils/essais.py /tmp/essais       # images, pages, manettes, son : quelques secondes
python3 -B portallos/outils/pc/maquette.py /tmp/maquette  # le launcher entier avec le vrai serveur : 3 minutes
python3 -B portallos/outils/apercu.py /tmp/apercu       # les pages en images
```

## Ce qu'il y a dedans

| Dossier | Rôle |
|---|---|
| `main/carte.c` | l'écran, le tactile et la carte SD de la Waveshare 7B |
| `main/ui/` | les pages et leur dessin |
| `main/retro.cpp`, `main/papp/` | l'application PortallRetro (`client/main.cpp`), telle quelle, dans le launcher |
| `main/reseau.cpp`, `bluetooth.cpp`, `son.cpp`, `manettes.cpp` | Wi-Fi, Bluetooth, son, manettes |
| `components/usb_bluetooth/` | le moteur Bluetooth de Portall |
| `tiers/correctifs/` | les corrections apportées à esp_hosted d'Espressif |
| `outils/` | essais, aperçus et vérification de l'image |

## Licences

Le code de ce dossier est sous licence MIT, © 2026 youkorr. Le moteur Bluetooth a sa propre notice (`components/usb_bluetooth/LICENSE`), comme le programme des clés Realtek (`components/usb_bluetooth/firmware/`) et la police Inter (`main/ui/INTER-OFL.txt`). ESP-IDF, esp_hosted et CherryUSB sont téléchargés à la fabrication, sous licence Apache 2.0.
