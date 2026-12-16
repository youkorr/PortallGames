# PortallGames • essai vidéo Batocera

Référence [Portall 4.72.25-beta.48](https://github.com/youkorr/esphome_esp-video/tree/e2d4c638b78bde899602b706ecbdd74f00c7c81c), passerelle Waveshare dff9e13 et client PAPP 0.3.0. Ce test laisse les VM et les fichiers du client intacts.

## Trajet d’une image

- [Portall Display V2](https://github.com/youkorr/esphome_esp-video/blob/e2d4c638b78bde899602b706ecbdd74f00c7c81c/portall/portall_display.py#L304) reçoit du JPEG, vérifie sa longueur, le publie puis répond au PC. [Secondary Display](https://github.com/youkorr/esphome_esp-video/blob/e2d4c638b78bde899602b706ecbdd74f00c7c81c/portall/secondary_display.py#L372) conserve la dernière image et peut ignorer les images sans spectateur. Cet acquittement ne mesure pas la présentation sur le LCD. Batocera fournit déjà une source VNC locale. Ajouter un navigateur ou AirPlay imposerait une autre chaîne de transport à évaluer.
- [ha_send.py](https://github.com/youkorr/esphome_esp-video/blob/e2d4c638b78bde899602b706ecbdd74f00c7c81c/components/portall/ha_send.py#L132) donne un coût fixe de 0,07 par rectangle pour Workspace, mesuré avec son décodeur logiciel. Le minimum de 64 pixels évite les bandes étroites problématiques sur le P4. Le serveur découple capture et écriture avec une place pour une image et mesure le blocage. Sur un flux différentiel, sauter un rectangle sans conserver sa modification corromprait la référence.
- [Client](../client/main.cpp#L460) décode les JPEG via le codec du launcher, copie au besoin le tampon précédent avant une mise à jour partielle et envoie R après présentation, au plus une fois par intervalle de 16 ms. R ne contient aucun numéro de trame. La copie complète RGB565 peut coûter 1 228 800 octets par rectangle sur Waveshare. Les gains réseau ne prédisent donc pas le gain de fluidité.
- [Passerelle](bridge.py) assemble les rectangles VNC BGRX en mémoire, ajuste les proportions, dessine les touches puis encode le JPEG. La version antérieure envoyait toujours la totalité, même pour un curseur. Le plafond de 30 images/s et la qualité 92 restent identiques pour comparer A et B. Une image attend sa confirmation pendant que la prochaine réponse VNC peut arriver.

## Modification expérimentale

PG_DELTA=1 en mode waveshare uniquement. Comparaison des pixels RGB après composition. Un seul rectangle par présentation, aligné sur 16 pixels avec marge et minimum 64 × 64. Image complète au démarrage, après changement de résolution, au-delà de 50 % de surface, près du bord inférieur si l’alignement déborde, après deux secondes sans envoi et au prochain changement après dix secondes sans image complète. Pas de transmission redondante entre ces rappels. L’absence de réponse pendant six secondes entraîne une reconnexion. La vérification visuelle sur P4 reste indispensable, notamment au bord et lors du retour au menu.

## Validation

Depuis la racine du dépôt avec Pillow, lancer `PYTHONPATH=server python batocera/test_delta.py`. Sur 60 images synthétiques, en-têtes compris, curseur 1 742 790 → 95 636 octets, défilement 1 626 906 → 1 423 422. Comparaison exacte des pixels décodés avec le JPEG complet dans ces deux séquences. Ces tests de paquets excluent les rappels temporisés. Une vidéo où tout change peut coûter davantage en CPU sans économie de débit. Le test test_bridge.py utilise une VM QEMU de test avec écho clavier et un P4 simulé. Il contrôle la reconstruction, le tactile et le retour clavier.

## Essai Unraid

Réservé au Waveshare 1024 × 600. Lancer Batocera et la passerelle habituelle, ouvrir le PAPP. Extraire les fichiers du test dans un dossier distinct. Exécuter `bash trial.sh 60`. Laisser le terminal ouvert. Répéter le même trajet dans le menu pendant chaque minute. Des reconnexions sont normales au basculement. Une session de jeu en cours continue dans la VM. Le script rétablit le conteneur initial en sortie normale ou sur Ctrl+C. Pour reprendre uniquement la seconde phase, utiliser `bash trial.sh 60 B`. Chaque phase utilise un nom distinct et attend la suppression du conteneur temporaire. En cas de coupure, identifier le test actif avec `docker ps --filter name=portall-games-video-trial`, arrêter uniquement ce test puis redémarrer portall-games-batocera.

Les journaux donnent le débit applicatif vers le P4, les rectangles partiels, les présentations confirmées par seconde, le temps moyen de préparation et le temps de l’envoi à la confirmation. Ce dernier comprend les attentes et le traitement de la passerelle. Il ne mesure pas le délai entre la manette et l’écran. Sur une image fixe un faible nombre de confirmations est normal. Comparer les lignes sur une animation identique et contrôler les éventuelles traces de pixels.
