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
MzeEEwBQAAA=
PG_FILES
cat > "$tmp/image/Dockerfile" <<DOCKER
FROM $base
COPY --chmod=644 *.py ./
DOCKER
docker build --pull=false --network none --iidfile "$tmp/.built" "$tmp/image"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
[[ $(docker run "${opts[@]}" --entrypoint python3 "$built" -Bc 'import transport;print(sorted(transport.TURNS))') == '[1, 2, 3]' ]] || fail 'Images tournées absentes.'
echo 'Test RetroArch : deux écrans simulés, puis Netteté'
if ! docker run "${opts[@]}" "$built" --check >"$tmp/check.log" 2>&1; then
    tail -65 "$tmp/check.log"
    fail 'Échec du test. Aucune image publiée.'
fi
grep -E '^OK •|^Autotest|^DRM OK' "$tmp/check.log" || true
grep -Fq 'Autotest catalogue 4 OK' "$tmp/check.log" || fail 'Test incomplet.'
if [[ $mode == intel ]]; then
    [[ $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] || fail 'Rendu Intel non confirmé.'
fi
docker image tag "$built" "$image"
[[ $(docker image inspect -f '{{.Id}}' "$base") == "$before" ]] || fail "$base a changé pendant la préparation."
echo
echo "Image prête • $image"
docker image inspect -f '{{index .RepoTags 0}} {{.Id}}' "$image"
echo "Inchangée  • $base $before"
echo "Aucun service modifié. Unraid → Docker → $app → Modifier → Référentiel : $image → Appliquer."
echo "Retour : remettre $base au même endroit → Appliquer."
