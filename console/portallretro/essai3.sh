#!/bin/bash
# PortallRetro • essai : trois images envoyées d'avance au lieu de deux. Rien d'autre ne change.
# Crée l'image portallretro:essai-3images à partir de l'image locale portallretro:nettete. Rien n'est téléchargé.
# Ne modifie ni nettete, ni le conteneur, ni les jeux, ni les sauvegardes.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
base=portallretro:nettete
image=portallretro:essai-3images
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
tmp=$(mktemp -d /tmp/portallretro-essai3.XXXXXXXX)
trap 'rm -rf -- "$tmp"' EXIT
cat > "$tmp/sommes" <<'PG_SUMS'
@SOMMES@
PG_SUMS
# The rest of the image must be the version these files were written for.
docker run "${opts[@]}" -i --entrypoint sha256sum "$base" --check --quiet - < "$tmp/sommes" ||
    fail "$base n'a pas la version attendue : colle ce message dans la conversation, rien n'a été modifié."
mkdir "$tmp/image"
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp/image"
@ARCHIVE@
PG_FILES
cat > "$tmp/image/Dockerfile" <<DOCKER
FROM $base
COPY --chmod=644 *.py ./
ENV PORTALL_IMAGES=3
DOCKER
docker build --pull=false --network none --iidfile "$tmp/.built" "$tmp/image"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
[[ $(docker run "${opts[@]}" --entrypoint python3 "$built" -Bc 'import transport;print(transport.IN_FLIGHT)') == 3 ]] || fail 'Réglage absent.'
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
