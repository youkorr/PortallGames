# PortallPad 0.6.0 test 1 • Batocera x86-64 et Waveshare

Décompresser PortallPad-SD-060.zip à la racine de la SD. Garder PortallGames.
Lancer PortallPad (5011), manette associée au launcher. Sur réseau local de confiance uniquement.
Sur Tower, VM et passerelle habituelle en marche, extraire Retro-060.tgz dans un nouveau dossier,
puis lancer bash retro.sh et garder le terminal ouvert. L’essai utilise le mot de passe SSH
de Batocera via le terminal, sans stockage. Aucune modification du firmware.
Le Docker temporaire transmet les états par sa sortie standard via SSH. Les données de la manette
ne sont pas authentifiées entre le P4 et Tower. La VM crée un périphérique uinput USB virtuel
045e:028e sans vibrations. L’agent s’arrête à la fermeture de SSH. Le module uinput peut rester chargé.
Seule la ROM originale /userdata/roms/nes/Portall-Comete.nes est ajoutée si absente.

Toucher le coin supérieur droit pour la barre et les valeurs brutes. Tester sticks et gâchettes.
Si nécessaire configurer la manette dans EmulationStation, Hotkey sur Select.
Actualiser les jeux, NES, Portall-Comete, choisir un émulateur Libretro NES disponible.
Déplacer le vaisseau sous les cristaux. La ligne RetroArch avec un PID confirme son exécution.
Select + Start dépend de la configuration Batocera. Maintenir EXIT deux secondes pour envoyer
SIGINT aux processus retroarch de cette VM. Sauvegarder avant de sortir.
Quitter le jeu puis Ctrl+C et rouvrir PortallGames. En cas de coupure brutale, vérifier avec
docker ps -a --filter name=portall-games avant de retirer le seul conteneur temporaire
portall-games-pad060 et de démarrer portall-games-batocera.
Compilation depuis client/build.py avec --pad --out dans un répertoire séparé.
