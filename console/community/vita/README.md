# PortallGames • BIOS et Vita3K • essai 1

Cette mise à jour x86-64 réutilise les cœurs de l’image locale
`portall-games:1.0-catalogue4`. Elle ajoute la recherche des BIOS pour
[la Xbox et la Saturn](../SYSTEMS.md#fichiers-personnels-et-rendu) et la commande
de diagnostic `bios.py`. Elle ne fournit ni jeux ni BIOS.

## Installation sur Unraid

Quitter la partie. Depuis le répertoire où l’[archive](../../../downloads/Portall-Vita-BIOS1.tar.gz)
a été téléchargée, vérifier son empreinte et construire une image distincte.

```bash
echo 'f883246aafeedbc3b90a13c392244650c90c5530d84d6e45ce95349e93544c2f  Portall-Vita-BIOS1.tar.gz' | sha256sum -c - &&
docker build --network=none --pull=false -t portall-games:1.0-catalogue4-fix1 - < Portall-Vita-BIOS1.tar.gz
```

Dans **Docker → PortallGames-Plus → Modifier**, choisir
`portall-games:1.0-catalogue4-fix1` dans **Référentiel** puis appliquer.
Garder les chemins, le GPU et les autres réglages, dont `--shm-size=512m`.
Pour revenir en arrière, remettre `portall-games:1.0-catalogue4` et appliquer.
Les liens créés sous `/data/system` restent utilisables. Ne pas supprimer
le disque virtuel Xbox, qui contient les sauvegardes.

Vérifier le conteneur et les fichiers visibles par le joueur.

```bash
docker inspect -f '{{.Config.Image}}' PortallGames-Plus
docker exec -u 99:100 PortallGames-Plus python3 -Bu /opt/pg/bios.py bilan
```

Avec cette image, la liaison se fait automatiquement au lancement du jeu.
Le mode `relier` permet aussi de préparer les liens des deux consoles avant
le lancement. Un fichier existant, un choix ambigu ou un lien cassé restent
intacts. Le contrôle `API OK` signale un cœur chargeable. La compatibilité
d’un jeu précis doit être testée à l’écran.

## Reproduction du test Vita

Avec RetroArch 1.20.0 de Debian 13, un essai à partir de la mire originale
[`chart.c`](chart.c) provoquait un arrêt SIGABRT lors du second enregistrement
des options `SET_CORE_OPTIONS_V2_INTL` de Vita3K, après la lecture du titre.
L’adaptateur Vita limite la version négociée de l’interface des options à 1.
Les mises à jour successives des options restent possibles. Les autres cœurs
conservent le comportement habituel. Le journal de l’adaptateur indique
`PG Vita3K • interface options v1`.

Avec [VitaSDK](https://vitasdk.org/) dans le PATH, exécuter `sh chart.sh`.
Copier le VPK produit dans `roms/psvita` et actualiser la bibliothèque.
Après installation du logiciel système personnel, la mire affiche trois
bandes rouge, verte et bleue. Vérifier la sortie puis relancer la mire.
Un test sur machine de développement avec Vulkan logiciel ne mesure ni les
performances du GPU Intel ni la compatibilité des jeux de l’utilisateur.

Pour reconstruire l’archive avec les sources depuis la racine du dépôt,
exécuter `python3 -B console/community/vita/package.py` sur Debian 13 x86-64
avec GCC. La bibliothèque de liaison vide utilisée pendant la compilation
n’est pas incluse dans l’archive. Le module charge le cœur de l’image par
son nom, depuis le répertoire parent de l’adaptateur.
