# PortallGames · Essai PSP sur Unraid

Ce test utilise le conteneur Intel de la Preview 2 comme source de l’image Docker. Il reprend la bibliothèque, l’ID du P4 et les sauvegardes de la Preview 1. Il fonctionne sur un réseau local de confiance. Il ne modifie ni la configuration des VM, ni celle des conteneurs existants.

## Sur l’écran

On peut conserver PortallGames 0.9.0 ou PortallAuto 0.7.1. Pour mesurer aussi les durées sur la carte, utiliser PortallGames 0.9.1. Quitter la PAPP, éteindre la carte et sauvegarder le dossier de l’application sur le PC. Copier le dossier `apps/PortallGames` du ZIP sur la microSD en remplacement de la version précédente. Conserver une seule application active. Si on utilise uniquement PortallAuto, on peut simplement garder cette application pour le premier essai. Aucun flash du Launcher ou du C6.

## Sur Tower

1. Laisser `portall-games-one` en marche et `portall-games-gpu` arrêté. Ouvrir la bibliothèque sur la carte. Quitter toute partie.
2. Dans le dossier du script, lancer `bash Portall-Jeu-P4.sh fluide` et garder le terminal ouvert. Une seule image est envoyée à la fois, avec Q52 en jeu et Q91 dans le menu. Le flux est plafonné à 60 images par seconde.
3. Choisir le jeu, jouer au moins 30 secondes, enregistrer sa progression et choisir **Pause → Quitter le jeu**. Le serveur temporaire s’arrête et le script relance la Preview 1. Une déconnexion du P4 met aussi fin à la session. Si le terminal a été fermé brutalement, vérifier les conteneurs actifs avant de redémarrer la Preview 1. Ne pas laisser deux serveurs écrire simultanément dans les sauvegardes.
4. Pour une comparaison à qualité égale, relancer avec `bash Portall-Jeu-P4.sh natif` et rejouer la même séquence.

Le profil fluide règle le bureau virtuel et le flux de toute la session selon la résolution du Launcher. Il choisit 816 × 480 sur un écran 1024 × 600, 1024 × 576 sur un 1280 × 720 et 640 × 384 sur un 800 × 480. Les autres écrans gardent leur résolution native. Le Launcher agrandit ensuite l’image et adapte le tactile. Avec les pas de 1/16 du PPA du Launcher 0.49, les 816 × 480 donnent 1020 × 600 centrés. L’image peut être moins nette.

## Mesures

La ligne JEU indique la cadence des confirmations et le délai entre le début de la capture et la confirmation. Le P95 correspond au seuil que ne dépassent pas 95 % des observations de la période. Les temps de capture et de compression JPEG sont réels. Les périodes en pause et les premières secondes de lancement sont exclues.

Avec le client 0.9.1, une image JPEG portant la commande 0xd1 reçoit une réponse M au format little-endian `<cH5I` avec numéro d’image sur 10 bits et cinq durées en microsecondes. Les autres images gardent la réponse R. La ligne P4 présente les temps moyens convertis en millisecondes.

- Réception du corps JPEG après lecture de l’en-tête, y compris une attente éventuelle de tampon.
- Attente dans la file avant décodage.
- Décodage du JPEG et écriture dans la surface.
- Attente avant l’appel de présentation.
- Présentation au Launcher et acquisition du tampon suivant. La dalle peut encore être en cours de rafraîchissement.

Le reste est le temps du trajet côté serveur moins ces cinq mesures. Il inclut notamment l’arrivée de l’en-tête, la réponse et l’ordonnancement. Ces mesures ne déterminent pas la latence complète de la manette.
