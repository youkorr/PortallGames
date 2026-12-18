# PortallGames 1.0 · Aperçu 2 Intel

Extension pour l’installation Unraid x86-64 de la Preview 1. Conserver son image locale et son conteneur `portall-games-one`. Le serveur lit l’ID dans sa configuration et réutilise le partage de jeux et les sauvegardes. Aucun changement de carte SD, de firmware, de VM, de Jellyfin ou de Bluetooth.

Enregistrer sa progression et quitter le jeu avant de basculer. Les commandes suivantes s’exécutent depuis le dossier d’extraction.

- `bash gpu/start.sh` construit l’extension et lance un test isolé avant toute bascule. En cas de succès, il arrête la Preview 1 si elle tourne et démarre `portall-games-gpu`. Il conserve l’ancien conteneur.
- `bash gpu/start.sh test` permet de limiter le premier essai à la vérification du GPU, sans bascule.
- `bash gpu/start.sh retour` arrête la Preview 2 et démarre la Preview 1. Aucune VM nécessaire. Ne lancer qu’un seul serveur PortallGames à la fois.
- `docker logs -f --tail 30 portall-games-gpu` affiche les mesures, toutes les cinq secondes en jeu. Ctrl+C termine le suivi.
- `bash gpu/start.sh fps 30` change la cadence au prochain relevé. Valeurs disponibles 30, 45, 60 ou 0 pour lever la limite. Le redémarrage remet 60. Une seule image est en transit. La cadence ne modifie pas la vitesse d’émulation.

## Rendu et contrôles

VirtualGL 3.1.5 (archive officielle contrôlée par SHA-256) lance RetroArch sur le premier périphérique EGL utilisable. Le seul périphérique vidéo exposé au conteneur par le script est le nœud de rendu Intel `/dev/dri/renderD128`, avec son groupe numérique. Pas de passthrough PCI, de mode privilégié, de changement de permissions sur l’hôte ou de port VNC. Xvfb fournit la surface de capture, le processeur assure toujours la compression JPEG. Le son reste coupé.

L’autotest lance Comète sans accès aux jeux du partage. La bascule exige un affichage valide avec retour au menu, le rendu Intel indiqué par RetroArch et l’ouverture de renderD128 par son processus. Si un contrôle échoue, consulter `gpu/intel.log`. Les tests GitHub utilisent Mesa logiciel pour vérifier le chemin EGL et le refus d’un rendu logiciel par le contrôle Intel. Le matériel reste à tester sur Unraid.

Les ACK/s sont les présentations confirmées par la carte. Les durées en millisecondes donnent les moyennes par image pour la capture avec superposition, le JPEG, l’envoi TCP et le délai restant jusqu’à la confirmation. Le dernier délai inclut réseau, décodage et affichage. Pour comparer les versions, garder le même jeu, la même scène, la même carte et la même manette. Les 60 images/s sont un plafond.
