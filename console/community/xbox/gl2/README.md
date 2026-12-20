# PortallGames • Xbox GL2

GL2 rend permanents les réglages Xbox validés sur Tower avec Zapper et Xyanide :

    xemu_renderer = "opengl"
    xemu_cpu_core = "recompiler"
    xemu_video_aspect = "4:3"

Ces réglages ne dépendent plus de `/tmp/player/.config/retroarch/config/xemu/xemu.opt`, qui disparaît à chaque redémarrage du conteneur. À chaque lancement Xbox, `retro.py` écrit un fichier d'options propre à la session, puis le transmet à RetroArch avec `global_core_options` activé et `game_specific_options` désactivé. Les autres consoles ne changent pas.

Le journal du conteneur confirme les réglages à chaque lancement :

    PG xemu • options de session • xemu_renderer = "opengl" • xemu_cpu_core = "recompiler" • xemu_video_aspect = "4:3"

## Installation sur Unraid

Le script construit un nouveau tag local `portall-games:1.0-consoles1-saturn1-xbox1-gl2` à partir de l'image Xbox 1 déjà présente. Il fonctionne aussi depuis GL1. Il ne télécharge aucune image et ne modifie ni le conteneur en service ni les données. Il vérifie le choix d'OpenGL avec des fichiers vides avant d'afficher la marche à suivre.

    curl -fsSL -o /tmp/Portall-Xbox-GL2.sh https://raw.githubusercontent.com/youkorr/PortallGames/claude/eloquent-wright-8rxrli/downloads/Portall-Xbox-GL2.sh
    bash /tmp/Portall-Xbox-GL2.sh

Après « IMAGE OPENGL VALIDÉE », quittez la partie, puis allez dans Unraid → Docker → PortallGames-Plus → Modifier → Référentiel. Saisissez le tag affiché et cliquez sur Appliquer. Pour revenir en arrière, remettez le tag précédent indiqué par le script.

## Réglages facultatifs

Ajoutez-les comme variables dans le modèle Unraid :

- `PG_XEMU_CPU=direct` : moteur Direct x86. `auto` laisse le choix par défaut du cœur.
- `PG_XEMU_ASPECT=16:9` ou `letterbox`.

Une valeur inconnue revient aux réglages validés.

## Limites

- Les options choisies jeu par jeu dans RetroArch, comme les correctifs `xemu_zpatch_…`, ne sont plus lues pour la Xbox.
- Marvel vs. Capcom 2 reste bloqué après le logo avec cette version du cœur. Voir `../MvC2-xemu-libretro.md`.

## Contrôles

- `python3 -B -m unittest test_installer` : répétition hors ligne de l'installation, avec une doublure de docker.
- `test_xemu_gl.py` : lancé pendant la construction, puis comme sonde OpenGL.
