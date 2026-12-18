# PortallGames • Catalogue 2 pour Unraid

Mise à jour de **PortallGames-Plus** déjà installé avec `portall-games:1.0-catalogue1`. Une seule instance, sans VM. Les 20 modules et les 27 systèmes de cette image sont conservés. Le chargement d’un module ne garantit ni la compatibilité des jeux ni leurs performances. Les BIOS nécessaires restent à fournir par l’utilisateur.

![Menu sur un écran simulé, avec trois titres fictifs et la démo Comète](apercu.jpg)

## 1. Retirer les anciens essais

Sauvegarder et quitter les parties. Laisser **PortallGames-Plus** démarré. Télécharger [Portall-Suite.sh](../../downloads/Portall-Suite.sh) depuis la révision choisie, contrôler son empreinte et exécuter dans le même dossier sur Unraid.

```bash
bash Portall-Suite.sh bilan
```

Le bilan ne modifie rien. Il limite les candidats aux six conteneurs arrêtés `portall-games-auto`, `portall-games-batocera`, `portall-games-debian`, `portall-games-lakka`, `portall-games-gpu`, `portall-games-one` et aux quatre VM éteintes `Portall-Batocera`, `Portall-RetroArch`, `Portall-Debian`, `Portall-Debian-Plus`. Une instance active ou non reconnue reste en place. Pour la retirer, l’arrêter proprement puis refaire le bilan. Si la liste convient, exécuter la commande suivante.

```bash
bash Portall-Suite.sh nettoyer
```

Le script vérifie les identités, sauvegarde les métadonnées Docker et les définitions XML dans un dossier privé `/mnt/user/appdata/portall-games/retrait-XXXXXXXX` et contrôle à nouveau les identités avant retrait. Garder ce dossier privé, car les fichiers peuvent contenir des paramètres sensibles. Le journal indique les retraits réussis. En cas d’interruption, relire ce journal et refaire le bilan. Une définition de VM se rétablit avec `virsh define /chemin/vers/Portall-Batocera.xml` en utilisant son XML sauvegardé.

Les images Docker, les volumes, les disques virtuels, les modèles Unraid et les dossiers de jeux et de sauvegarde sont conservés. Le gain de place sera limité. Les JSON sont des relevés de configuration, pas des sauvegardes des systèmes de fichiers internes. Après retrait des conteneurs, les anciens scripts de comparaison des previews devront être réinstallés pour les réutiliser. Aucun arrêt forcé ni purge globale.

## 2. Tester et activer

```bash
bash Portall-Suite.sh preparer
```

Cette commande indépendante utilise l’image catalogue 1 locale, construit le catalogue 2 et vérifie les 20 modules. Elle exécute Comète sur deux écrans simulés avec des répertoires temporaires, sans réseau ni montage des ROMs. Le mode Intel vérifie aussi le pilote du moteur OpenGL et l’accès à renderD128 pendant les deux sessions. Le test ne remplace jamais le conteneur actif.

Attendre **Catalogue 2 prêt**, quitter la partie et fermer la PAPP. Dans **Docker → PortallGames-Plus → Modifier**, remplacer uniquement le référentiel par `portall-games:1.0-catalogue2` et appliquer. Conserver les volumes, l’ID d’écran, le réseau hôte, la limite de mémoire, le CPU et le GPU. Pour revenir en arrière, remettre `portall-games:1.0-catalogue1` et appliquer. Conserver ces images locales tant qu’elles servent. Ne pas demander une mise à jour par téléchargement depuis un registre.

## 3. Jouer

Ouvrir la PAPP PortallGames ou PortallAuto 0.7.1 compatible PG2. L’ID de huit caractères dans le modèle Unraid choisit l’écran. Sur un autre écran, changer cet ID. L’adresse IP, le port annoncé et les dimensions logiques sont relus à la connexion. Un seul écran à la fois sur un réseau local de confiance. La découverte UDP 15062 ne fournit aucune authentification.

| Commande | Action |
| --- | --- |
| ← → ou stick | Choisir le jeu |
| ↑ ↓ | Changer de page |
| L ou R | Mes jeux, favoris ou récents |
| A / B | Valider ou revenir |
| X / Y | Actualiser ou marquer un favori |
| Start / Select | Ajouter ou ouvrir les réglages |
| L + R dans un jeu | Mettre en pause pour reprendre ou quitter |

- **Import**. Terminer la copie depuis Windows dans `\\Tower\PortallGames\roms`, puis toucher **+ Ajouter**. Les formats uniques et certaines ISO sont reconnus directement. Pour les fichiers ambigus, choisir le fichier puis la console et confirmer. Le choix reste dans `/data/salon.json`. Les fichiers restent à leur place. Pour corriger un choix, ranger le jeu dans son sous-dossier, par exemple `roms\psp`, et actualiser. Garder les jeux à plusieurs fichiers ensemble dans le sous-dossier de la console. Laisser les BIOS dans `/data/system`.
- **Jaquettes**. Un JPG ou PNG du même nom que la ROM est prioritaire. À défaut, le programme cherche dans le cache et peut afficher les images contenues dans une ISO PSP ou l’icône d’un fichier NDS. Pour les autres, une illustration sert de fond. La recherche facultative dans [Libretro Thumbnails](https://github.com/libretro-thumbnails) démarre sur le titre sélectionné après une courte pause. Le nom sans extension, des variantes et la console sont envoyés à GitHub par HTTPS. Aucun contenu de ROM ni chemin local n’est envoyé. Le résultat dépend du nom, de la région et du catalogue disponible. Le cache reste dans `/data/covers` quand l’option est coupée.
- **Écran**. Le profil Natif suit les dimensions données par le Launcher. Pour réduire le flux, activer Fluide dans les réglages puis fermer et rouvrir la PAPP. Sur le Waveshare 1024 × 600, le flux passe à 816 × 480. Sur un Tab5 annoncé en 1280 × 720, il passe à 1024 × 576. Les petits formats restent natifs. Le P4 remet l’image à l’échelle. Le profil affecte aussi le menu.
- **Mesure**. Lancer le même jeu et comparer deux séquences identiques d’une minute, son coupé. Utiliser `docker logs -f --since 10s PortallGames-Plus` et quitter le suivi avec Ctrl+C. La qualité JPEG varie de 52 à 78 selon le temps de confirmation, avec repli à 42 pour les trames de plus de 1 Mio. Une seule image est en vol. Les ACK/s mesurent les confirmations du P4. Le P95 va de la capture à la confirmation. Le client qui envoie les réponses M permet de détailler les étapes du P4. Les réponses R restent compatibles.
- **Son en dernier**. L’option stéréo est expérimentale et coupée par défaut. Sélectionner la sortie Bluetooth du Launcher sur l’ESP32-P4 puis activer le son dans PortallGames avant de lancer un jeu. Le dongle reste côté ESP32-P4. Le serveur envoie du PCM 48 kHz, environ 1,54 Mbit/s de plus. Seuls trois blocs de 20 ms sont conservés côté serveur. Si le débit baisse ou que le son coupe, le désactiver et relancer le jeu. Le test simulé vérifie les paquets, sans valider le casque ni la liaison radio.

## Développement

```bash
cd console/salon
bash stage.sh python3 -m unittest -v test_salon test_unraid
python3 -B package.py
bash -n ../../downloads/Portall-Suite.sh
```

Le script distribué embarque la surcouche Python et le Dockerfile, sans ROM. La CI teste la surcouche avec les huit modules de la Preview 2 et le rendu logiciel EGL. Le test Unraid utilise le catalogue complet local. Aucun nouveau firmware n’est requis.
