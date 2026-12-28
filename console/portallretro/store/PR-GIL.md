# Pull requests pour le dépôt de Gil (giltal/ESP32_P4_Launcher)

Déjà dans son dépôt : PortallRetro 1.1.0 ([PR 171](https://github.com/giltal/ESP32_P4_Launcher/pull/171)) et 1.1.5
([PR 173](https://github.com/giltal/ESP32_P4_Launcher/pull/173)).

En préparation, par-dessus son lanceur 0.53.0 du 24 décembre 2026. Une PR par sujet, pour qu’il puisse les relire et les
accepter séparément.

| N° | Sujet | Branche du fork | Texte | État |
|---|---|---|---|---|
| 1 | Tab5 : charge seulement avec une batterie, clé USB reconnue après une coupure de courant | `tab5-power` | [PR-GIL-1-tab5.md](PR-GIL-1-tab5.md) | **prête à ouvrir** : la clé USB a été essayée sur le Tab5 (0.52.1, même code) |
| 2 | Enceinte Bluetooth : deuxième enceinte, clé refusée, premier appel | `bt-speaker` | [PR-GIL-2-bluetooth.md](PR-GIL-2-bluetooth.md) | **prête à ouvrir** : premier appel essayé sur le Waveshare, le reste sur PC |
| 3 | PortallRetro : fiche du Store pour le serveur 1.4 | `portallretro-server-1.4` | [PR-GIL-3-portallretro.md](PR-GIL-3-portallretro.md) | après la sortie du serveur 1.4 |
| 4 | Clé Bluetooth perdue pendant le démarrage : Bluetooth et DevLink ne restent plus bloqués | `bt-dongle-lost` | [PR-GIL-4-dongle.md](PR-GIL-4-dongle.md) | **prête à ouvrir** : une première version essayée sur le Waveshare, celle-ci sur PC |
| 5 | Wi-Fi : la puce C6 ne s’endort plus entre deux paquets | `wifi-speed` | [PR-GIL-5-wifi.md](PR-GIL-5-wifi.md) | attend un `ping` depuis Tower, launcher sur son accueil |
| 6 | Affichage : une appli dessine droit dans l’écran, sans copie (s’appuie sur la [PR 150](https://github.com/giltal/ESP32_P4_Launcher/pull/150)) | `panel-surfaces` | [PR-GIL-6-affichage.md](PR-GIL-6-affichage.md) | attend les images par seconde sur 0.53.0 |
| 7 | Manette NVIDIA Shield : touches Home et Retour, et ordre des boutons | `pad-shield` | [PR-GIL-7-shield.md](PR-GIL-7-shield.md) | attend l’essai de la touche Home avec l’image 0.53.0-pr4-xip |
| 8 ? | Le programme du lanceur en PSRAM au lieu de la mémoire flash | à créer | à écrire | seulement si l’essai montre un vrai gain |

Chaque branche est aussi fabriquée toute seule, pour les quatre images qui couvrent toutes ses cartes : branche
`test/pr-each` du fork, workflow « Each pull request on its own »
([passage du 28 décembre](https://github.com/youkorr/ESP32_P4_Launcher/actions/runs/52211638229)). Les six branches fusionnées
l’une après l’autre donnent exactement les sources de l’image `0.53.0-pr4-xip`.

Les PR 1, 2, 4, 5 et 7 ne dépendent pas l’une de l’autre et se fusionnent dans n’importe quel ordre ; la 3 attend la sortie
publique du serveur 1.4, et la 6 contient la PR 150, déjà ouverte chez Gil.

## L’appli 1.1.6 (mouvement régulier)

À proposer au Store une fois le serveur 1.4 public. Essai du 28 décembre 2026 sur le Waveshare 7B (lanceur
0.53.0-pr4-xip, image `portallretro:essai-regulier`), même partie, ancienne et nouvelle façon alternées huit fois sans dire
laquelle ; le joueur a choisi la nouvelle.

| | ancienne | nouvelle |
|---|---|---|
| à-coups par seconde | 16,6 | 2,6 |
| images reçues par seconde (doubles compris dans l’ancienne) | 39,5 | 32,8 |
| retard entre le jeu et l’écran | 81 ms | 72 ms |
| images différentes dessinées par le jeu, par seconde (estimation) | – | 46 |

Pas encore essayé : une longue partie, le Tab5.

## Les images d’essai

Toutes réunissent les PR 1, 2, 4, 5 et 6 par-dessus 0.53.0, pour le Tab5 et le Waveshare 7B. Celle à installer est la
dernière, `0.53.0-pr4-xip`, la seule qui a aussi la PR 7.

| Image | En plus | Ce que sa comparaison dit |
|---|---|---|
| `0.53.0-pr3-rx0` | rien | le point de départ |
| `0.53.0-pr3` | le moteur de réception RX6, déjà dans le code de Gil mais éteint | si RX6 mérite sa PR |
| `0.53.0-pr3-xip` | RX6, et le programme copié en PSRAM au démarrage (`CONFIG_SPIRAM_XIP_FROM_PSRAM`) | si la mémoire flash freine le Wi-Fi : la PR 8 |
| `0.53.0-pr4-xip` | comme `pr3-xip`, avec la manette NVIDIA Shield (PR 7) | si la touche Home rouvre le menu par-dessus un jeu |

Ce que `pr3-xip` a montré le 28 décembre : les images par seconde remontent nettement (pas encore de chiffre), mais la
touche Home de la manette n’ouvrait plus le menu. Le décodeur de cette manette existait dans les images d’essai depuis la
0.49 et n’avait pas été repris sur la 0.53.0. L’affichage direct (PR 6) n’y est pour rien : le vrai code du menu, essayé
sur PC par-dessus lui, s’ouvre, affiche les images par seconde et quitte.

Vu en même temps, côté serveur PortallRetro (rien à changer chez Gil) :

- sur une page qui ne bouge pas, le menu ne s’ouvrait qu’au mouvement suivant : corrigé dans les sources du serveur 1.4 ;
- le menu ouvert plus de 6 secondes ferme la partie (`P4 sans réponse`, `console/salon/transport.py`), car l’appli ne
  répond plus pendant ce temps : à corriger.

Pourquoi la mémoire flash est soupçonnée :

- Le lanceur de Gil plafonne à 19–22 Mbit/s, il l’a mesuré lui-même sur sa carte (`boards/sdio_network.defaults`), et RX6
  n’y change rien (19 contre 21). Sur le Tab5 : 21,3 Mbit/s avec RX6.
- PortallOS (33 à 40 Mbit/s) et Portall (30 à 36, sans RX6) exécutent leur programme depuis la PSRAM. Celui de Gil le lit
  dans la mémoire flash, par deux fils à 80 MHz, à travers le même cache que les images et les paquets du Wi-Fi.
- Ce n’est pas encore une preuve : PortallOS a d’autres réglages à lui (`CONFIG_COMPILER_OPTIMIZATION_PERF`,
  `CONFIG_LWIP_TCPIP_CORE_LOCKING`, que le test de vitesse d’Espressif utilise aussi), et le Tab5 a une puce C6 plus
  ancienne et une puissance d’émission réduite.

Ce que cela coûte, lu dans les images : 3,4 Mio de PSRAM et 10 Kio de mémoire interne. Il reste 82 Kio de mémoire interne
avant le démarrage des tâches, contre 92 ; PortallOS démarre avec 64 sur la même puce.

Chaque texte dit ce qui a été essayé et sur quelle carte : les lignes `@@…@@` se remplissent après l’essai. Le lien
pré-rempli vient ensuite de :

```bash
python3 -B console/portallretro/store/lien.py tab5-power "Tab5: charge only with a battery fitted, USB power once the USB host listens" console/portallretro/store/PR-GIL-1-tab5.md
```
