#!/bin/bash
(
set -euo pipefail
app=PortallGames-Plus
base=portall-games:1.0-consoles1-saturn1-xbox1
image=$base-gl2
release=ec60b3c4a3e1df5a9a771f0d89fa3ec48d4abdc49b876a64682b791cb1601f7a
stop_gl_test() { echo "ARRÊT • $* • Conserve le référentiel actuel dans Unraid." >&2; exit 1; }
echo 'PortallGames • Xbox GL2 • OpenGL, recompilateur et 4:3 permanents • préparation sans arrêt de service'
parent=$(docker image inspect -f '{{.Id}}' "$base") || stop_gl_test "Image locale manquante $base"
[[ -n "$parent" ]] || stop_gl_test 'Identifiant de base absent'
active=$(docker container inspect -f '{{.Config.Image}}' "$app") || stop_gl_test 'Conteneur introuvable'
[[ "$active" == "$base" || "$active" == "$base-gl1" || "$active" == "$image" ]] || stop_gl_test "Autre version en service • $active"
current=$(docker container inspect -f '{{.Image}}' "$app") || stop_gl_test 'Conteneur indisponible'
[[ -n "$current" && "$current" == "$(docker image inspect -f '{{.Id}}' "$active")" ]] || stop_gl_test 'Le tag actif a changé'
[[ $(docker image inspect -f '{{index .Config.Labels "org.portall.xbox.source"}}' "$base") == 975b74ad0ae0fe4209e1ce31e2f55e6850d3efc41033eb278e09a1202f50bca6 ]] || stop_gl_test 'Version de Xbox 1 non reconnue'
if ! docker image inspect "$image" >/dev/null 2>&1; then
  tgz=$(mktemp /tmp/pg-xemu-gl2.XXXXXXXX)
  trap 'rm -f -- "$tgz"' EXIT
  base64 -d > "$tgz" <<'PG_GL_ARCHIVE'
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
PG_GL_ARCHIVE
  echo "$release  $tgz" | sha256sum -c - || stop_gl_test 'Collage incomplet'
  docker build --network=none --pull=false --progress=plain --build-arg BASE="$base" \
    --label "org.portall.xbox.gl.source=$release" --label "org.portall.xbox.gl.parent=$parent" \
    -t "$image" - < "$tgz" || stop_gl_test 'Construction impossible'
fi
[[ $(docker image inspect -f '{{index .Config.Labels "org.portall.xbox.gl.source"}}' "$image") == "$release" &&
   $(docker image inspect -f '{{index .Config.Labels "org.portall.xbox.gl.parent"}}' "$image") == "$parent" ]] ||
  stop_gl_test 'Ce nom désigne déjà une autre image. Image conservée'
verified=$(docker image inspect -f '{{.Id}}' "$image") || stop_gl_test 'Image introuvable après construction'
[[ -n "$verified" ]] || stop_gl_test 'Identifiant de sortie absent'
echo 'Contrôle du choix OpenGL par xemu, sans réseau, sans écran ni données utilisateur'
docker run --rm --pull=never --init --network none --read-only --user 99:100 --pids-limit 192 \
    --memory=2g --cpus=2 --shm-size=512m --cap-drop=ALL --security-opt=no-new-privileges \
    --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777 --entrypoint timeout "$verified" \
    -k 2 24 python3 -Bu /opt/pg/test_xemu_gl.py || stop_gl_test 'Sélection OpenGL non confirmée'
[[ "$verified" == "$(docker image inspect -f '{{.Id}}' "$image")" &&
   "$parent" == "$(docker image inspect -f '{{.Id}}' "$base")" &&
   "$current" == "$(docker container inspect -f '{{.Image}}' "$app")" ]] || stop_gl_test 'Une image a changé durant le test'
echo "IMAGE OPENGL VALIDÉE • $verified"
echo 'Le conteneur en service et les données restent inchangés.'
if [[ "$active" == "$image" ]]; then
  echo "Version déjà sélectionnée • $image"
else
  echo "Quitte la partie. Unraid → Docker → $app → Modifier → Référentiel → $image → Appliquer"
  echo "Retour possible en remettant $active."
  echo "Réglages facultatifs dans le modèle Unraid : PG_XEMU_CPU=direct ou auto, PG_XEMU_ASPECT=16:9 ou letterbox."
fi
)
