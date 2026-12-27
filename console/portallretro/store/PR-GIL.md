# Pull requests pour le dépôt de Gil (giltal/ESP32_P4_Launcher)

Déjà dans son dépôt : PortallRetro 1.1.0 ([PR 171](https://github.com/giltal/ESP32_P4_Launcher/pull/171)) et 1.1.5
([PR 173](https://github.com/giltal/ESP32_P4_Launcher/pull/173)).

En préparation, par-dessus son lanceur 0.53.0 du 24 décembre 2026. Une PR par sujet, pour qu’il puisse les relire et les
accepter séparément.

| N° | Sujet | Branche du fork | Texte | État |
|---|---|---|---|---|
| 1 | Tab5 : charge seulement avec une batterie, clé USB reconnue après une coupure de courant | `tab5-power` | [PR-GIL-1-tab5.md](PR-GIL-1-tab5.md) | à essayer sur le Tab5 avec l’image 0.53.0-pr2 |
| 2 | Enceinte Bluetooth : deuxième enceinte, clé refusée, premier appel | `bt-speaker` | [PR-GIL-2-bluetooth.md](PR-GIL-2-bluetooth.md) | même image |
| 3 | PortallRetro : fiche du Store pour le serveur 1.4 | `portallretro-server-1.4` | [PR-GIL-3-portallretro.md](PR-GIL-3-portallretro.md) | après la sortie du serveur 1.4 |
| 4 | Clé Bluetooth perdue pendant le démarrage : Bluetooth et DevLink ne restent plus bloqués | `bt-dongle-lost` | [PR-GIL-4-dongle.md](PR-GIL-4-dongle.md) | même image que 1 et 2 |

Les PR 1, 2 et 4 ne dépendent pas l’une de l’autre et se fusionnent dans n’importe quel ordre ; la 3 attend la sortie
publique du serveur 1.4.

Chaque texte dit ce qui a été essayé et sur quelle carte : les lignes `@@…@@` se remplissent après l’essai. Le lien
pré-rempli vient ensuite de :

```bash
python3 -B console/portallretro/store/lien.py tab5-power "Tab5: charge only with a battery fitted, USB power once the USB host listens" console/portallretro/store/PR-GIL-1-tab5.md
```
