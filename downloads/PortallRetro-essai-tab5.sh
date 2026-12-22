#!/bin/bash
# PortallRetro • essai : images déjà tournées pour l'écran du Tab5 (720x1280 utilisé en 1280x720). Rien d'autre ne change.
# Crée l'image portallretro:essai-tab5 à partir de l'image locale portallretro:1.2. Rien n'est téléchargé.
# Ne modifie ni la version 1.2, ni le conteneur, ni les jeux, ni les sauvegardes.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
base=portallretro:1.2
image=portallretro:essai-tab5
owner=portallretro-1
app=PortallRetro
node=/dev/dri/renderD128
[[ ${1:-} == preparer ]] || { echo "bash $0 preparer"; exit 0; }
[[ $(id -u) == 0 ]] || fail 'Exécuter en root.'
docker info >/dev/null 2>&1 || fail 'Docker ne répond pas.'
[[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$base" 2>/dev/null) == "$owner" ]] ||
    fail "Image locale $base absente."
if docker image inspect "$image" >/dev/null 2>&1; then
    [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$image") == "$owner" ]] || fail 'Tag déjà utilisé par une autre image.'
fi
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
tmp=$(mktemp -d /tmp/portallretro-essai-tab5.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
cat > "$tmp/sommes" <<'PG_SUMS'
edfcc2f743398da3790558dafe558bb324b9aa21b8890ef38aebcbef581cb4c7  app.py
4f06ba90dda8a4c3285eec9883b4d8a101c9098d4f8f0f15da42cdb28b41ace3  bios.py
134634709f59a8ca9d393b50202b135b0983dff296c53f2e5157b67b5e4fab17  cards.py
ac99257623dbcd1a740ce7e5448a593888cc633343128c25b10f8c51d8aaf5e3  connect.py
e557ae8c7d91b1d2a6976f3ff55818c7b032d603bae24327bedc8dfb653162f1  cores.py
f0f71a9d03371196c2f271c3d65b902b674c0a0933d6dc9b1f9fb736f3c27106  covers.py
3809603bcf03287061dfc7bc868fe591c548b06af2948aaaab8d2ec064787708  deck.py
7d5690ff5dd2f6b8e10199651e6ccca353d2c35bfe621962ec7325d48eb33c0f  diagnostic.py
d53d280db266cfe12a494fd3e2e346b087b8d2159c8bdfbc12ca2c98d3d231b3  dol.py
e6d35ca0ae09233e62b797853e14a423e72ef6535980651c65fb0f7275792189  edition.py
489df3075dcaf87251d529d475aeafcec145600fc7ae73969fc5526f4f1de185  extras.py
137e02f04f286dbb38f630aa7f02c8eebbed7b10bad8edebbdfcddabd3f5a468  games.py
bbbf0982249ea923d693132edd176877cdce03cc939ff0a25077935498f639c5  language.py
a1cd2705f9b348adf757e5bf6b632d2277a5ffd54cc05a790b7cbf5d78ba6d4e  library.py
3add7a6d67716cbe94369100bb1af284bd23d3c511af963795f9bf466709e086  menu.py
92cf41bc4eed6bd8666ed8cf0cb70bf649f1bb07bc18ef2c8514f6560aa48cc2  players.py
1075ecc8fc00e772722885d6102f393dc991f7cdc08b6017e355e81979110981  probe.py
f4f849135bbda29760413c29f4223312f95547d032f0e6b75500566b5aeaaad1  ps2card.py
c6b5c554b3b2965dafa216cf9f863f4f6cd05a48d6031295c86aea590c42bd28  resources.py
4d87e80940c9fabf09ade594ee6dde56afdf3be1b45f1708018efee03d4eeedd  retro.py
01418f5fc871342f33d0999c77777473d04b6a0b0482d5c39bbe51db1450b9ad  salon.py
b458b81f32bc5d15a4f50eaac4509a4be1799dd2ab993676c914b23a9597449e  shelf.py
b5141d05a25c7edfd3a30b6e7d902ebcb807f3ff81bf9505340432e74648a109  sound.py
1411cb2f2af17789d84a0d0b891464dea3cea314852d0677043563806880af5e  test_edition.py
ddb03516542ca67597cd4bdf7d2ba27693d8021adb444eac885d1886991e0024  test_extras.py
4ae508699f2d997d71f3d85b6a15e72382e7c671c30431c571c4c1b1ae5c469c  test_menu.py
90abb8ad438f84197f0acea40c7afd448f3cce26fd49e4a2475de7c051bdda17  test_resources.py
2372fab15b5f1dfd5761c13d23cfdd2edef5caef83836e983a15b5e6e6abd7db  test_salon.py
27ee68fca6dfb639714a063aa20fe9b9457f114b4e60b9e116b9b96b2075d660  test_stream.py
1942e0fd56da51995f4f1b0ce8372745140d8915b6add8f165cf0bd2d3054c35  test_team.py
4c128c546a1e0e0b442fb79483266cdef436d2cc4c434b120630dff316e229b4  test_window.py
e29e60dada52ea1ee71e978557d3ba30062577776809c0aa78bbee27a2618e45  transport.py
30a36f63c962f5408a20cc35849be260827be05c3b2066dbe55349e8508fe185  ui.py
PG_SUMS
# The rest of the image must be the version these files were written for.
docker run "${opts[@]}" -i --entrypoint sha256sum "$base" --check --quiet - < "$tmp/sommes" ||
    fail "$base n'a pas la version attendue : colle ce message dans la conversation, rien n'a été modifié."
mkdir "$tmp/image"
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp/image"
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
PG_FILES
cat > "$tmp/image/Dockerfile" <<DOCKER
FROM $base
COPY --chmod=644 *.py ./
DOCKER
docker build --pull=false --network none --iidfile "$tmp/.built" "$tmp/image"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
[[ $(docker run "${opts[@]}" --entrypoint python3 "$built" -Bc 'import transport;print(sorted(transport.TURNS))') == '[1, 2, 3]' ]] || fail 'Images tournées absentes.'
echo 'Test RetroArch : trois écrans simulés (dont le Tab5), puis Netteté'
if ! docker run "${opts[@]}" "$built" --check >"$tmp/check.log" 2>&1; then
    tail -65 "$tmp/check.log"
    fail 'Échec du test. Aucune image publiée.'
fi
grep -E '^OK •|^Autotest|^DRM OK' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 4 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    [[ $(grep -c '^DRM OK' "$tmp/check.log") == 3 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
[[ $(docker image inspect -f '{{.Id}}' "$base") == "$before" ]] || fail "$base a changé pendant la préparation."
echo
echo "Image prête • $image"
docker image inspect -f '{{index .RepoTags 0}} {{.Id}}' "$image"
echo "Inchangée  • $base $before"
echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel : $image → Appliquer."
echo "Retour : remettre $base au même endroit → Appliquer."
