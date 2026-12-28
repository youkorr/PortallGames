#!/bin/bash
# PortallRetro • essai « PSP rapide » : comme portallretro:essai-image4, mais la PSP émulée va deux fois plus vite qu'une vraie.
# Un jeu qui retombe à 30 images par seconde quand une image est longue à dessiner reste ainsi à 60.
# Burnout Legends et WipEout Pure (Europe), prévus pour 30, reçoivent en plus un code connu qui les fait dessiner à 60.
#   bash {ce fichier} preparer    crée l'image portallretro:essai-psp60 à partir de l'image locale portallretro:essai-image4
#   bash {ce fichier} bilan       les mesures de chaque jeu joué depuis le démarrage du conteneur (ne modifie rien)
#   bash {ce fichier} origine     le prochain jeu PSP lancé retrouve la vitesse d'une vraie PSP, pour comparer
#   bash {ce fichier} rapide      le prochain jeu PSP lancé va de nouveau vite
# Ne modifie ni l'image de départ, ni la version 1.3, ni le conteneur, ni les jeux, ni les sauvegardes. N'efface rien.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
image=portallretro:essai-psp60
base=portallretro:essai-image4
owner=portallretro-1
app=PortallRetro
node=/dev/dri/renderD128
work=/tmp/portallretro-essai-psp60-1
what=${1:-}
case $what in
    preparer|bilan|origine|rapide) ;;
    *) echo "bash $0 preparer | bilan | origine | rapide"; exit 0 ;;
esac
[[ $(id -u) == 0 ]] || fail 'Exécuter en root.'
docker info >/dev/null 2>&1 || fail 'Docker ne répond pas.'
ours(){ [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$1" 2>/dev/null) == "$owner" ]]; }
mkdir -p "$work/image"

preparer(){
    ours "$base" || fail "Image locale $base absente."
    if docker image inspect "$image" >/dev/null 2>&1; then
        ours "$image" || fail 'Tag déjà utilisé par une autre image.'
    fi
    local mode before built line
    mode=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_RENDER=//p')
    [[ $mode == intel || $mode == cpu ]] || fail "Conteneur $app absent ou PG_RENDER inattendu."
    opts=(--rm --init --network none --shm-size=512m --read-only --memory=2g --cpus=2 --pids-limit=192
        --cap-drop=ALL --security-opt=no-new-privileges
        --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
        --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777 -e PG_RENDER="$mode")
    if [[ $mode == intel ]]; then
        [[ -c $node ]] || fail 'GPU Intel renderD128 absent.'
        opts+=(--device "$node:$node:rw" --group-add="$(stat -c %g "$node")")
    fi
    before=$(docker image inspect -f '{{.Id}}' "$base")
    echo "Image de départ • $base"
    cat > "$work/sommes" <<'PG_SUMS'
b645e31f0a241708500af594061d81af9a9cd0365fb3fbd3f45afe6466bc6a34  app.py
4f06ba90dda8a4c3285eec9883b4d8a101c9098d4f8f0f15da42cdb28b41ace3  bios.py
134634709f59a8ca9d393b50202b135b0983dff296c53f2e5157b67b5e4fab17  cards.py
ac99257623dbcd1a740ce7e5448a593888cc633343128c25b10f8c51d8aaf5e3  connect.py
e557ae8c7d91b1d2a6976f3ff55818c7b032d603bae24327bedc8dfb653162f1  cores.py
45b90e1755800c09b02fb92746a1c231530cf26f439f5b65f8cbfef7d57420f7  covers.py
3809603bcf03287061dfc7bc868fe591c548b06af2948aaaab8d2ec064787708  deck.py
7d5690ff5dd2f6b8e10199651e6ccca353d2c35bfe621962ec7325d48eb33c0f  diagnostic.py
d53d280db266cfe12a494fd3e2e346b087b8d2159c8bdfbc12ca2c98d3d231b3  dol.py
1a10bebf750ddf69e23edcfcdcf7d2600231036a8f96e5445bce1179ee70d4db  edges.py
09329eb4657ee04f5619c5a217054cbcee649d246764533ff69ea4c873185fe6  edition.py
489df3075dcaf87251d529d475aeafcec145600fc7ae73969fc5526f4f1de185  extras.py
67b1da348c815b2494559d8b8a48d2c29a156e6b8b4541a37185555b9749e55c  frames.py
137e02f04f286dbb38f630aa7f02c8eebbed7b10bad8edebbdfcddabd3f5a468  games.py
bbbf0982249ea923d693132edd176877cdce03cc939ff0a25077935498f639c5  language.py
a1cd2705f9b348adf757e5bf6b632d2277a5ffd54cc05a790b7cbf5d78ba6d4e  library.py
4f7253b228e8739988286c4f2c01a104bdd26a008e04cd184766d99d943e9b83  menu.py
92cf41bc4eed6bd8666ed8cf0cb70bf649f1bb07bc18ef2c8514f6560aa48cc2  players.py
f4f849135bbda29760413c29f4223312f95547d032f0e6b75500566b5aeaaad1  ps2card.py
c6b5c554b3b2965dafa216cf9f863f4f6cd05a48d6031295c86aea590c42bd28  resources.py
b51087826556a70823eb1eed52e74eae38723734db327566d611878dd93baa62  salon.py
b458b81f32bc5d15a4f50eaac4509a4be1799dd2ab993676c914b23a9597449e  shelf.py
341bf809955a8199556f4358f9d363b3710dbc9ebfd1e441321b037a9812ef56  sound.py
8d1c5dcdf76dbd18d2d9837c6ae68c3568264f38b8d2ca994df90d50c2c663be  speed.py
0339fb5d5cb44aa8eb7219e2c0065b74e9105189af510cef8a2c24e282161320  strings.txt
1411cb2f2af17789d84a0d0b891464dea3cea314852d0677043563806880af5e  test_edition.py
ddb03516542ca67597cd4bdf7d2ba27693d8021adb444eac885d1886991e0024  test_extras.py
2ab2f6c996f26a793911dc53eab38fce4720d4663c5f99dfb6d3e849eac9b291  test_menu.py
90abb8ad438f84197f0acea40c7afd448f3cce26fd49e4a2475de7c051bdda17  test_resources.py
7d04274edf89b5471aac5751d691ad2767555fe1f0b0cb135c96af3da5b03e91  test_rhythm.py
11b8cfab4cb64f76b349ae01f684849eb0faf6121b1e82675dc1b5c36cf2d39c  test_salon.py
08bd9c0b2e9f9f05ccae3dd8203e5ed6604f93cc1ee590bd33d2e0de56eaf1f2  test_sound.py
a4b740c9df225616405ef9d5fdae446b92c253913268c81f131c9512a4a03a65  test_speed.py
f3a73fcd85a5978d502602bfc62204ab4fc51551ab5d0aba088e4c7774eb9575  test_stream.py
9cf39c07db510056de1f5a19df9d42d3bf83ee8da9be3c5ba319b4d3521ce1fa  test_team.py
31bcdb8bad09e101f8ca4088787bdd0655af0e388e03a8a5f588f35f706afcff  test_window.py
05306e87f029e5e5190cc046238cd1eb4450a6312470c65ecfde70983f481496  transport.py
30a36f63c962f5408a20cc35849be260827be05c3b2066dbe55349e8508fe185  ui.py
PG_SUMS
    # The rest of the image must be the version these files were written for.
    docker run "${opts[@]}" -i --entrypoint sha256sum "$base" --check --quiet - < "$work/sommes" ||
        fail "$base n'a pas la version attendue : colle ce message dans la conversation, rien n'a été modifié."
    base64 -d <<'PG_FILES' | tar xzf - -C "$work/image"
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
PG_FILES
    cat > "$work/image/Dockerfile" <<DOCKER
FROM $base
COPY --chmod=644 *.py ./
DOCKER
    docker build --pull=false --network none --iidfile "$work/built" "$work/image"
    built=$(cat "$work/built")
    echo 'Images et rythme du jeu : un écran virtuel et des écrans simulés'
    rythme(){ docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_pictures test_rhythm test_speed >"$work/rythme.log" 2>&1; }
    # A virtual display started for the first time reads everything from the disk, and may take longer than a game waits for it.
    if ! rythme; then
        cp "$work/rythme.log" "$work/rythme-1.log"
        echo 'Premier lancement pas concluant : deuxième essai'
        rythme || { tail -40 "$work/rythme.log"; fail 'Échec du test. Aucune image publiée.'; }
    fi
    grep -a -e '^Ran ' -e '^OK' "$work/rythme.log"
    docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
    echo 'Réglages de l’émulateur PSP'
    docker run "${opts[@]}" --entrypoint python3 "$built" -B probe.py ppsspp >"$work/psp.log" 2>&1 || { tail -20 "$work/psp.log"; fail 'Échec du test. Aucune image publiée.'; }
    grep -a 'glage' "$work/psp.log"
    [[ $(grep -ac '^Réglage OK ppsspp ppsspp_[lc]' "$work/psp.log") == 2 ]] ||
        fail 'Cet émulateur PSP ne connaît pas ces réglages. Aucune image publiée : colle ce message dans la conversation.'
    echo 'Test RetroArch : trois écrans simulés (dont le Tab5), puis Netteté'
    check(){ docker run "${opts[@]}" -e PG_FPS=60 "$built" --check >"$work/check.log" 2>&1; }
    # It gives a game eight seconds to appear; the very first start can take longer, while everything is read from the disk.
    if ! check; then
        cp "$work/check.log" "$work/check-1.log"
        echo 'Premier lancement pas concluant : deuxième essai'
        check || { tail -65 "$work/check.log"; fail 'Échec du test. Aucune image publiée.'; }
    fi
    grep -E '^OK •|^Autotest|^DRM OK' "$work/check.log" || true
    grep -Fq 'Autotest catalogue 4 OK' "$work/check.log" || fail 'Test incomplet.'
    if [[ $mode == intel ]]; then
        [[ $(grep -c '^DRM OK' "$work/check.log") == 3 ]] || fail 'Rendu Intel non confirmé.'
    fi
    # The new way needs the X server to tell when this renderer has drawn a picture.
    if grep -a '^Images du jeu' "$work/check.log" || ! grep -aq ' jeu=[1-9]' "$work/check.log"; then
        grep -a '^En jeu' "$work/check.log" || true
        fail 'Tower ne voit pas quand le jeu dessine avec ce rendu. Aucune image publiée : colle ce message dans la conversation.'
    fi
    echo "Rythme du jeu suivi • $(grep -ao ' jeu=[0-9]*/s' "$work/check.log" | tr -d '\n')"
    docker image tag "$built" "$image"
    [[ $(docker image inspect -f '{{.Id}}' "$base") == "$before" ]] || fail "$base a changé pendant la préparation."
    echo
    echo "Image prête • $image"
    docker image inspect -f '{{index .RepoTags 0}} {{.Id}}' "$image"
    echo "Inchangée  • $base $before"
    echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel : $image → Appliquer."
    echo "Retour : remettre $base au même endroit → Appliquer."
    echo
    echo 'Mesures des parties jouées avec l’image actuelle, à coller aussi dans la conversation :'
    bilan
}

read -r -d '' table <<'PG_AWK' || true
# Le journal du conteneur, partie par partie : ce que le jeu dessine, ce qui part, et ce qui manque.
function v(r,  x) { if (match($0, r) == 0) return 0; x = substr($0, RSTART, RLENGTH); gsub(/[^0-9.]/, "", x); return x + 0 }
BEGIN { rate[1] = "60"; rate[2] = "30"; rate[3] = "moins" }
/^Image .* psp / { fast = /PSP rapide/ ? ", PSP rapide" : "" }
/^D.*marrage .*_libretro/ {
    core = $2; sub(/_libretro.*/, "", core); name = $0; sub(/^[^ ]+ [^ ]+ ./, "", name); sub(/. \([0-9]+, [0-9]+\).*$/, "", name)
    key = name "  [" core fast "]"; fast = ""
    if (!(key in all)) order[++games] = key
    all[key] += 0
}
/^En jeu / && games {
    g = v(" jeu=[0-9.]+"); c = g >= 40 ? 1 : g >= 22 ? 2 : 3; i = key SUBSEP c; p = v("[0-9.]+ Kio"); a = v("[0-9.]+ ACK")
    all[key]++; n[i]++; drawn[i] += g; sent[i] += a; q[i] += v("Q[0-9]+"); size[i] += p; out[i] += a * p * .008192; room[i] += v("Wi-Fi [0-9]+")
    late[i] += v("retard_ms=[0-9]+"); jerk[i] += v("a-coups=[0-9.]+"); s = v("silences=[0-9.]+"); quiet[i] += s; if (s) long[i] += s * v("/s de [0-9]+ ms")
    board[i] += v("carte=[0-9]+"); again[i] += v("renvois=[0-9]+")
}
END {
    for (k = 1; k <= games; k++) {
        key = order[k]
        if (all[key] == 0) continue
        printf "\n%s\n", key
        for (c = 1; c <= 3; c++) {
            i = key SUBSEP c
            if (n[i] == 0) continue
            m = n[i]
            printf "  %3.0f %% du temps, dessine %.0f/s : envoie %.1f/s, Q%.0f, %.0f Kio, %.1f Mbit/s (possible %.0f), retard %.0f ms, à-coups %.1f/s\n", 100 * m / all[key], drawn[i] / m, sent[i] / m, q[i] / m, size[i] / m, out[i] / m, room[i] / m, late[i] / m, jerk[i] / m
            if (c < 3) printf "        silences %.1f/s de %.0f ms, attente de la carte %.0f %%, paquets renvoyés %.1f/s\n", quiet[i] / m, quiet[i] ? long[i] / quiet[i] : 0, board[i] / m, again[i] / m / 5
        }
    }
    if (games == 0) print "Aucune partie dans le journal de ce conteneur."
}
PG_AWK

running(){ [[ $(docker container inspect -f '{{.State.Running}}' "$app" 2>/dev/null) == true ]] || fail "Le conteneur $app n'est pas en marche."; }

# Counters of this machine's network: how the pictures' connection mends what the Wi-Fi loses.
tcp(){ LC_ALL=C awk '$1=="TcpExt:"||$1=="Tcp:"{ if(!($1 in head)){ head[$1]=1; n=split($0,k) } else for(i=2;i<=n;i++) print k[i], $i }' /proc/net/netstat /proc/net/snmp; }

bilan(){
    local ip
    running
    echo "Image  • $(docker container inspect -f '{{.Config.Image}}' "$app")"
    docker logs "$app" 2>&1 | LC_ALL=C awk "$table" | tail -70
    docker logs --since 13s "$app" 2>&1 | grep -a '^En jeu' >/dev/null || return 0
    echo
    echo 'Partie en cours : mesure du Wi-Fi pendant 30 secondes. Continue à jouer.'
    tcp > "$work/tcp-1"; sleep "${PG_TOUR:-30}"; tcp > "$work/tcp-2"
    LC_ALL=C awk -v t="${PG_TOUR:-30}" 'NR==FNR{ was[$1]=$2; next } { now[$1]=$2-was[$1] }
        END{ m=split("OutSegs RetransSegs TCPFastRetrans TCPSackRecovery TCPLossProbes TCPLossProbeRecovery TCPTimeouts TCPLostRetransmit TCPSpuriousRTOs",k)
            for(i=1;i<=m;i++) printf "  %-22s %8.1f par seconde\n", k[i], now[k[i]]/t }' "$work/tcp-1" "$work/tcp-2"
    ip=$(docker logs "$app" 2>&1 | awk '$1=="Connexion"{ ip=$2 } END{ print ip }')
    if [[ -n $ip ]] && command -v ss >/dev/null; then
        ss -tin "dst $ip" 2>/dev/null | grep -o '[a-z]* wscale.*' | cut -c1-460 || true
    fi
}

vitesse(){
    running
    [[ $(docker container inspect -f '{{.Config.Image}}' "$app") == "$image" ]] ||
        fail "Le conteneur $app n'utilise pas encore cette image : Modifier → Référentiel : $image → Appliquer."
    docker exec "$app" sh -c 'printf %s "$1" > /tmp/pg-psp' x "$1" || fail 'Le conteneur ne répond pas.'
}
origine(){ vitesse origine; echo 'Le prochain jeu PSP lancé aura la vitesse d’une vraie PSP. Le jeu en cours ne change pas : quitte-le, puis relance-le.'; }
rapide(){ vitesse ''; echo 'Le prochain jeu PSP lancé ira vite. Le jeu en cours ne change pas : quitte-le, puis relance-le.'; }

"$what"
