# Pull request pour le Store de Gil (giltal/ESP32_P4_Launcher)

## Le plus simple : PR déjà préparée

Le dossier est déjà sur ton fork, dans la branche `portallretro` de youkorr/ESP32_P4_Launcher, par-dessus la
dernière version de Gil. Connecte-toi à GitHub, ouvre ce lien, vérifie, puis clique **Create pull request** :

[Ouvrir la PR pré-remplie](https://github.com/giltal/ESP32_P4_Launcher/compare/main...youkorr:ESP32_P4_Launcher:portallretro?quick_pull=1&title=Add+PortallRetro+1.0.0+%28Wi-Fi+game+streaming+client%2C+no+games+or+BIOS+included%29&body=%2A%2ACommunity+app%3A%2A%2A+%60community%2Fportallretro%2F%60%0A%0A-+%5Bx%5D+The+folder+holds+the+%60.papp%60+%28or+%60url%60%2C+%60sha256%60%2C+%60size%60+in+%60app.json%60%29%2C+%60icon.png%60+and+%60app.json%60%0A-+%5Bx%5D+%60python+tools%2Fcommunity.py%60+passes%0A-+%5Bx%5D+I+tried+the+app+on+a+board+%28which+one%3F%29%3A+my+ESP32-P4+board+with+P4+Launcher%2C+against+the+PortallRetro+server+on+Unraid+%28Intel+UHD+770%29%3A+the+menu+and+the+Com%C3%A8te+demo+run%0A-+%5Bx%5D+I+wrote+it%2C+or+I+may+share+it%3B+the+licence+is+in+%60app.json%60%0A-+%5Bx%5D+If+it+is+built+on+GPL+code%2C+its+source+is+published+and+linked+in+%60source%60+%28the+client+is+not+built+on+GPL+code%3B+%60source%60+links+the+server+and+its+sources%29%0A-+%5Bx%5D+An+update+has+a+higher+version+than+the+one+it+replaces+%28new+app%2C+1.0.0%29%0A%0AWhat+the+app+does%2C+and+how+to+use+it%3A%0A%0AAdds+%60community%2Fportallretro%2F%60%3A+%2A%2APortallRetro+1.0.0%2A%2A%2C+id+%60youkorr.portallretro%60%2C+category+%60games%60%2C+MIT.%0A%0A%2A%2AWhat+it+is.%2A%2A+A+Wi-Fi+client.+The+games+run+in+RetroArch+on+a+PortallRetro+Docker+container+on+the+user%27s+own+x86-64+Linux+machine+with+Docker+%28Unraid%2C+Proxmox+VM+or+LXC%2C+Debian%2C+Ubuntu...%29+on+the+local+network.+The+P4+receives+video+and+sound+and+sends+the+pad+and+touch+input.+The+app+shows+an+eight-character+screen+ID%3B+the+user+types+it+in+the+server%27s+Unraid+form+%28or+its+.env+file+on+other+Docker+hosts%29.%0A%0A%2A%2AServer+and+setup+guide%3A%2A%2A+https%3A%2F%2Fgithub.com%2Fyoukorr%2FPortallGames%2Ftree%2Fclaude%2Feloquent-wright-8rxrli%2Fconsole%2Fportallretro%0A%0A%2A%2ALegal+position%2A%2A%0A-+The+app+and+the+server+include+%2A%2Ano+game%2C+BIOS%2C+firmware%2C+key+or+game+licence%2A%2A.+The+only+bundled+game+is+an+original+demo+%28Com%C3%A8te%29.%0A-+Users+must+provide+their+own+files%2C+obtained+legally%3A+dumps+of+their+own+cartridges%2C+discs+and+console+BIOS%2C+or+DRM-free+purchases.+The+app%2C+the+server+notice+and+the+README+say+that+copies+downloaded+from+third-party+sites+are+not+a+legal+source+and+that+circumventing+technical+protection+measures+is+regulated.%0A-+Emulators+that+need+encrypted+firmware+or+per-game+licences+%28PS+Vita%2C+Xbox%2C+Xbox+360%29+were+removed+on+purpose.%0A-+Cores+with+non-commercial+licences+%28Genesis+Plus+GX%2C+FBNeo%2C+PicoDrive%2C+Snes9x%29+were+replaced+by+GPL%2C+MIT+or+BSD+cores+%28ClownMDEmu%2C+Gearsystem%2C+MAME%2C+...%29.+The+server+ships+a+licence+table+and+installs+the+cores+from+the+official+libretro+buildbot.+The+source+of+every+core+is+public.%0A-+The+client+is+my+own+code%2C+built+with+the+papp-sdk.+MIT+licence.%0A%0A%2A%2AChecks%2A%2A%0A-+%60python+tools%2Fcommunity.py%60+%E2%86%92+%60ok+community%2Fportallretro+%28PortallRetro+1.0.0%2C+id+youkorr.portallretro%2C+by+youkorr%29%60%0A-+%60.papp%60+is+113+KB%2C+icon+88%C3%9788.%0A%0A%2A%2ANetwork.%2A%2A+Use+on+a+trusted+local+network+only.+No+port+should+be+forwarded+to+the+Internet.%0A%0A%0A%F0%9F%A4%96+Generated+with+%5BClaude+Code%5D%28https%3A%2F%2Fclaude.com%2Fclaude-code%29%0A%0Ahttps%3A%2F%2Fclaude.ai%2Fcode%2Fsession_01TUymkKUisR6ULg2D425VJu%0A)

Le texte complet de la PR, rempli selon le modèle du dépôt de Gil, est dans [PR-GIL-body.md](PR-GIL-body.md).

## Titre

Add PortallRetro 1.0.0 (Wi-Fi game streaming client, no games or BIOS included)

## Description (à coller telle quelle)

Adds `community/portallretro/`: **PortallRetro 1.0.0**, id `youkorr.portallretro`, category `games`, MIT.

**What it is.** A Wi-Fi client. The games run in RetroArch on a PortallRetro Docker container on the user's own x86-64 Linux machine with Docker (Unraid, Proxmox VM or LXC, Debian, Ubuntu...) on the local network. The P4 receives video and sound and sends the pad and touch input. The app shows an eight-character screen ID; the user types it in the server's Unraid form (or its .env file on other Docker hosts).

**Server and setup guide:** https://github.com/youkorr/PortallGames/tree/claude/eloquent-wright-8rxrli/console/portallretro

**Legal position**
- The app and the server include **no game, BIOS, firmware, key or game licence**. The only bundled game is an original demo (Comète).
- Users must provide their own files, obtained legally: dumps of their own cartridges, discs and console BIOS, or DRM-free purchases. The app, the server notice and the README say that copies downloaded from third-party sites are not a legal source and that circumventing technical protection measures is regulated.
- Emulators that need encrypted firmware or per-game licences (PS Vita, Xbox, Xbox 360) were removed on purpose.
- Cores with non-commercial licences (Genesis Plus GX, FBNeo, PicoDrive, Snes9x) were replaced by GPL, MIT or BSD cores (ClownMDEmu, Gearsystem, MAME, ...). The server ships a licence table and installs the cores from the official libretro buildbot. The source of every core is public.
- The client is my own code, built with the papp-sdk. MIT licence.

**Checks**
- `python tools/community.py` → `ok community/portallretro (PortallRetro 1.0.0, id youkorr.portallretro, by youkorr)`
- `.papp` is 113 KB, icon 88×88.

**Network.** Use on a trusted local network only. No port should be forwarded to the Internet.

## Comment ouvrir la PR sans git

1. Connecte-toi sur GitHub et ouvre https://github.com/giltal/ESP32_P4_Launcher
2. Clique **Fork** puis **Create fork**.
3. Dans ton fork, ouvre le dossier `community/`, puis **Add file → Upload files**.
4. Décompresse `PortallRetro-100-Store.zip`. Glisse le dossier `portallretro` (celui qui contient `portallretro.papp`, `icon.png`, `app.json` et `README.md`), pas le zip.
5. En bas, choisis **Create a new branch** et nomme la branche `portallretro`, puis clique **Propose changes**.
6. Sur la page suivante, clique **Create pull request**, colle le titre et la description ci-dessus, puis valide.
7. Le contrôle automatique du dépôt de Gil s'affiche sur la PR. S'il signale un problème, envoie-moi le message.
