# PortallOS

Notre propre launcher pour l'écran **Waveshare ESP32-P4-WIFI6-Touch-LCD-7B** (1024×600). Écrit de zéro : ce n'est pas une copie modifiée du [launcher de Gil](https://github.com/giltal/ESP32_P4_Launcher). Il s'installe à côté de lui et sait lui rendre l'écran.

**Version 0.1.7, un essai.** Sur un vrai écran, la 0.1.4 affiche, se connecte au Wi-Fi, lance PortallRetro et joue le son sur une enceinte, avec une vieille clé CSR ou une TP-Link UB500. Trois choses n'ont encore été essayées que sur PC :

- l'Atom Lite ;
- la réserve de son de la 0.1.5, qui s'adapte aux silences du Wi-Fi. Voir [Le son Bluetooth et le Wi-Fi](#le-son-bluetooth-et-le-wi-fi) ;
- les [tests de débit](#les-tests-de-débit), avec Tower (0.1.6) et avec Internet (0.1.7).

## Ce qu'il fait

- **PortallRetro 1.1.5** est dans le launcher : une touche, et le jeu arrive.
- **Enceinte et manettes Bluetooth** par une clé dans la prise USB, avec le moteur de [Portall](https://github.com/youkorr/esphome_esp-video). Voir [Les clés Bluetooth](#les-clés-bluetooth).
- **Une barre par-dessus le jeu** : reprendre, volume, mesures, essai du son, quitter.
- **L'essai du son** mesure le débit du même jeu avec et sans le son Bluetooth, deux fois chacun, en une minute et demie environ. Il dit si le son freine le Wi-Fi, et si c'est le processeur.
- **Deux tests de débit** : avec Tower, sans passer par Internet, et avec un serveur public. Voir [Les tests de débit](#les-tests-de-débit).

## L'installer

Le launcher de Gil l'installe comme une mise à jour. Le Wi-Fi, les réglages et les jeux de la carte SD restent.

Depuis Tower, `bash PortallOS-essai.sh ADRESSE_DE_L_ECRAN` ([le script](../downloads/PortallOS-essai.sh)) envoie l'image, puis dit quoi faire à chaque étape de l'essai. À la main :

1. Copier `PortallOS-0.1.7-waveshare7b.bin` sur la carte SD sous le nom `/update/launcher.bin`.
2. Redémarrer l'écran, puis toucher « Install » à la question du launcher.
3. PortallOS démarre et demande s'il faut le garder.

**Par un câble USB** : `PortallOS-0.1.7-waveshare7b-complet.bin` contient tout, chargeur compris. Il se flashe à l'adresse `0x0` avec [l'outil d'Espressif](https://espressif.github.io/esptool-js/), dans Chrome ou Edge. Il efface les réglages gardés dans l'écran (appairages Bluetooth, DevLink) et prend la place du launcher de Gil. Pour revenir à celui-ci, flasher son fichier complet de la même façon.

Si PortallOS est déjà là par ce chemin, flasher seulement `PortallOS-0.1.7-waveshare7b.bin` à l'adresse `0x20000` garde les réglages.

Dans tous les cas, PortallOS lit le Wi-Fi dans `/config/wifi.txt` sur la carte SD (`ssid=…` et `password=…`), et à défaut celui déjà enregistré par l'autre launcher.

## Les clés Bluetooth

| Clé | Ce que PortallOS fait pour elle |
|---|---|
| Realtek RTL8761BU, comme la TP-Link UB500 | lui envoie son programme au branchement |
| Vieille CSR `0A12:0001`, Bluetooth 1.1 à 3.0, et ses copies « CSR8510 » | répond à sa place aux questions sur le Bluetooth LE, qu'elle ne comprend pas |
| M5Stack Atom Lite avec un programme de clé Bluetooth 2.0.0 ou plus récent | lui parle par sa ligne série, et lui redemande ce qui s'est perdu en route |

- **Chaque clé a sa propre liste d'appareils.** L'enceinte et la manette s'associent une fois par clé. En remettant une clé, on retrouve sa liste.
- **Changer de clé** redémarre l'écran tout seul, quelques secondes après un message. Pendant un jeu, il attend la fin de la partie.
- La page « Enceinte et manettes » donne le nom de la clé. Si elle ne marche pas, elle dit pourquoi et quoi faire.

## Les tests de débit

Depuis l'accueil : « Test de débit », puis « Tester Tower » ou « Tester Internet ». Chacun mesure la réception, l'envoi et le temps que met une réponse. Leurs chiffres restent côte à côte sur la page jusqu'au redémarrage. La première seconde de chaque transfert n'est pas comptée. « Arrêter », quitter la page ou lancer un jeu arrête le test.

### Avec Tower

C'est le chemin des jeux : le Wi-Fi entre Tower et l'écran. Le test se fait une fois sans le son Bluetooth et, si l'enceinte est connectée, une fois avec : c'est du silence qui part vers l'enceinte, on n'entend rien. Compter un quart de minute, ou une demi-minute avec l'enceinte.

Il n'y a pas d'adresse à taper. C'est le conteneur PortallRetro de Tower qui répond, par le même chemin qu'un jeu. Il doit être allumé, avec une image qui connaît ce test : `portallretro:essai-debit` ([le script qui la prépare](../downloads/PortallRetro-essai-debit.sh)), ou une plus récente. Avec une image plus ancienne, l'écran le dit.

Le chiffre qui compte pour les jeux est la réception. Ces repères viennent d'une simulation : le vrai serveur et la vraie application, avec un Wi-Fi ralenti, en Natif à 60 images par seconde.

| Réception | Ce que donne un jeu |
|---|---|
| 28 Mbit/s et plus | 50 à 60 images par seconde |
| 18 à 28 Mbit/s | environ 50, un peu plus douces |
| 11 à 18 Mbit/s | 30 à 45 |
| moins de 11 Mbit/s | moins de 30 |

`docker logs PortallRetro` garde aussi le résultat, avec la force du Wi-Fi, son canal, et la part des paquets que Tower a dû renvoyer.

### Avec Internet

L'écran échange des octets vides avec un serveur public fait pour ça. Tower n'a rien à faire. Compter un quart de minute et environ 45 Mo, sans le son Bluetooth.

- **Une fibre n'affichera pas son vrai débit.** Tout passe d'abord par le Wi-Fi de l'écran, qui plafonne entre 30 et 40 Mbit/s. Si Internet va aussi vite que Tower, c'est ce Wi-Fi qui limite. S'il va nettement moins vite, la limite est la ligne ou le serveur.
- **Les jeux n'en dépendent pas** : ils viennent de Tower.
- **Le serveur** est celui de Cloudflare (`speed.cloudflare.com`). S'il ne répond pas ou refuse, l'écran essaie Tele2 (`speedtest.tele2.net`), puis `scaleway.testdebit.info`. La page dit lequel a servi.
- **Ce qu'il voit** : l'adresse Internet de la box, comme tout site visité. L'écran ne lui dit rien d'autre, ni son numéro, ni les résultats. L'échange n'est pas chiffré : il n'y a rien à cacher, et chiffrer fausserait la mesure.

## Le son Bluetooth et le Wi-Fi

**La cause : la radio de la clé.** Elle émet sur la même bande que le Wi-Fi, à quelques centimètres de son antenne. Mesuré le 27 décembre 2026 avec la 0.1.4 et une TP-Link UB500, sans jeu, trois minutes d'affilée :

| Pendant la mesure | Wi-Fi reçu |
|---|---|
| sans le son | 33,5 Mbit/s |
| avec le son | 24,9 Mbit/s |
| le même son fabriqué, les mêmes octets sur l'USB, mais la radio muette | 34,0 Mbit/s |

L'USB, le programme et le processeur sont donc hors de cause. Avec le son, le Wi-Fi se tait aussi par moments, de 57 à 136 ms d'affilée.

Rendre la clé plus discrète (loin du canal du Wi-Fi, son allégé) réduisait la perte à 12 % dans cette mesure, mais n'a pas donné un jeu plus fluide. Les deux corrections utiles sont ailleurs :

- **Les images, sur Tower.** Le serveur de PortallRetro règle maintenant leur poids sur le débit réel. Quand le Wi-Fi baisse, elles deviennent plus douces au lieu de devenir plus rares. L'application Portall fait déjà ainsi.
- **Le son, dans PortallOS.** Jusqu'à la 0.1.4, il ne gardait que 68 ms de son d'avance : chaque silence plus long s'entendait. La 0.1.5 commence avec 100 ms et ajoute, après chaque coupure, ce qui a manqué, jusqu'à 250 ms. Le prix : le son arrive un peu plus tard sur l'enceinte, de 30 à 180 ms selon le Wi-Fi.

Avec la 0.1.5, un jeu un peu trop lourd pour Tower garde aussi un son continu : s'il tourne à 58 images sur 60, le son est joué un peu plus lentement, sans trou. En dessous de 57 images, il reste des trous. Leurs bords sont adoucis, sans claquement.

La ligne des mesures, pendant le jeu, compte les coupures du son et donne l'avance visée.

**Corrigé en chemin**, en comparant tous nos réglages avec ceux de Portall :

- La puce Wi-Fi de l'écran (ESP32-C6) prend ses réglages de réception dans notre programme. L'un d'eux, la fenêtre de réception, était à 64. Pour les tampons qu'elle a, le guide d'Espressif donne 32 au plus, et Portall a 32 (0.1.2).
- Chaque lecture du réseau attendait la tâche du réseau, qui passe après celles du son Bluetooth. Dans Portall, la lecture se fait sans l'attendre (0.1.3).
- Quand la puce Wi-Fi n'a plus de place, le pilote d'Espressif jette ce qu'on lui envoie au bout de 12 ms. Leur prochaine version le fait attendre ; PortallOS aussi (0.1.3).

**Le témoin.** `PortallOS-0.1.7-portall-waveshare7b-complet.bin` est le même launcher avec le pilote d'Espressif sans notre moteur de réception, et des réglages réseau repris de Portall.

**Pour mesurer, depuis Tower**, sans jeu et avec l'enceinte connectée : allumer « Mesures pendant le jeu » dans Réglages, puis `bash PortallOS-debit.sh ADRESSE_DE_L_ECRAN` ([le script](../downloads/PortallOS-debit.sh)). En trois minutes environ :

1. Il mesure le Wi-Fi sans le son, avec le son, puis avec **tout sauf la radio** : l'écran fabrique le son et envoie autant d'octets à la clé par l'USB, mais dans des commandes qui n'émettent rien. Si le Wi-Fi reste rapide, l'USB et le programme ne sont pas en cause. S'il ralentit autant qu'avec le son, ce sont eux, et une mesure de plus sans l'USB les sépare.
2. Si c'est la radio, il essaie de la rendre plus discrète : la clé émet moins fort (clés CSR seulement), évite le canal du Wi-Fi, et le son est allégé (229 kbit/s au lieu de 328).
3. Si un réglage aide à chaque fois, il propose de le garder sur l'écran. `bash PortallOS-debit.sh ADRESSE_DE_L_ECRAN normal` remet tout comme avant.

L'écran ne redémarre pas. Une clé CSR garde sa force réduite tant qu'elle a du courant : la débrancher lui rend la sienne.

Tant que « Mesures pendant le jeu » est allumé et qu'aucun jeu n'est ouvert, l'écran écoute pour cela sur le port 5030. Un appareil du réseau de la maison peut y lancer une mesure, couper le son ou faire redémarrer l'écran. Il ne peut rien y lire d'autre que des chiffres. De ce qu'il change, seul le réglage de la radio de la clé peut rester.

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

L'écran donne deux pages à lire ; elles ne changent rien. Le nom du Wi-Fi, son mot de passe et le numéro de l'écran y sont rayés.

- `http://ADRESSE_DE_L_ECRAN/etat` : mémoire, processeur, Wi-Fi, Bluetooth, dernier plantage, résultats de l'essai du son et des tests de débit.
- `http://ADRESSE_DE_L_ECRAN/journal` : les dernières lignes du journal.

S'il plante trois fois de suite sans autre launcher à qui rendre l'écran, PortallOS démarre sans Bluetooth et le dit. « Redémarrer l'écran » réessaie avec.

## Pas dans cette version

- Le haut-parleur de l'écran : le son sort seulement sur une enceinte Bluetooth.
- Les manettes branchées en USB : la prise sert à la clé Bluetooth.
- Un clavier pour entrer le Wi-Fi, les mises à jour depuis l'écran, les autres applications, les autres écrans.

## Le fabriquer

GitHub le fait à chaque changement ([portallos.yml](../.github/workflows/portallos.yml)). Avec `[publier]` dans le message du commit, l'image va dans `downloads/` avec son empreinte.

Ailleurs, avec ESP-IDF 5.5.6 : `idf.py build` dans ce dossier, ou `idf.py -DPORTALLOS_REGLAGES=portall build` pour le témoin. Les cartes SD de 64 Go et plus demandent en plus `FF_FS_EXFAT` à 1 dans `components/fatfs/src/ffconf.h` d'ESP-IDF.

Le nom du projet reste `launcher_waveshare_p4_7b` : c'est ce que le launcher de Gil vérifie avant d'installer.

## L'essayer sans l'écran

```bash
python3 -B portallos/outils/essais.py /tmp/essais         # images, pages, manettes, son, clés : 30 secondes
python3 -B portallos/outils/pc/cles.py /tmp/cles          # le moteur Bluetooth avec des clés simulées : une minute
python3 -B portallos/outils/pc/maquette.py /tmp/maquette  # le launcher entier avec le vrai serveur : 3 minutes
python3 -B portallos/outils/apercu.py /tmp/apercu         # les pages en images
```

## Ce qu'il y a dedans

| Dossier | Rôle |
|---|---|
| `main/carte.c` | l'écran, le tactile et la carte SD de la Waveshare 7B |
| `main/ui/` | les pages et leur dessin |
| `main/retro.cpp`, `main/papp/` | l'application PortallRetro (`client/main.cpp`), telle quelle, dans le launcher |
| `main/reseau.cpp`, `bluetooth.cpp`, `son.cpp`, `manettes.cpp` | Wi-Fi, Bluetooth, son, manettes |
| `main/debit.cpp` | les tests de débit de l'accueil ; `console/salon/speed.py` est l'autre bout du premier, sur Tower |
| `main/banc.cpp` | les mesures de débit demandées par `PortallOS-debit.sh` |
| `components/usb_bluetooth/` | le moteur Bluetooth de Portall ; `reserve.h`, la réserve de son, est à nous |
| `tiers/correctifs/` | les corrections apportées à esp_hosted d'Espressif |
| `sdkconfig.defaults`, `sdkconfig.portall` | nos réglages, et ceux du témoin par-dessus |
| `outils/` | essais, aperçus et vérification de l'image |

## Licences

Le code de ce dossier est sous licence MIT, © 2026 youkorr. Le moteur Bluetooth a sa propre notice (`components/usb_bluetooth/LICENSE`), comme le programme des clés Realtek (`components/usb_bluetooth/firmware/`) et la police Inter (`main/ui/INTER-OFL.txt`). ESP-IDF, esp_hosted et CherryUSB sont téléchargés à la fabrication, sous licence Apache 2.0.
