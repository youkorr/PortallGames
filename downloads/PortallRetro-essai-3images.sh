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
edfcc2f743398da3790558dafe558bb324b9aa21b8890ef38aebcbef581cb4c7  app.py
4f06ba90dda8a4c3285eec9883b4d8a101c9098d4f8f0f15da42cdb28b41ace3  bios.py
134634709f59a8ca9d393b50202b135b0983dff296c53f2e5157b67b5e4fab17  cards.py
ac99257623dbcd1a740ce7e5448a593888cc633343128c25b10f8c51d8aaf5e3  connect.py
e557ae8c7d91b1d2a6976f3ff55818c7b032d603bae24327bedc8dfb653162f1  cores.py
f0f71a9d03371196c2f271c3d65b902b674c0a0933d6dc9b1f9fb736f3c27106  covers.py
3809603bcf03287061dfc7bc868fe591c548b06af2948aaaab8d2ec064787708  deck.py
7d5690ff5dd2f6b8e10199651e6ccca353d2c35bfe621962ec7325d48eb33c0f  diagnostic.py
d53d280db266cfe12a494fd3e2e346b087b8d2159c8bdfbc12ca2c98d3d231b3  dol.py
c08768e8c91888c3953471cc184369eb25a4f533179b057f09d639ae0a098e96  edition.py
489df3075dcaf87251d529d475aeafcec145600fc7ae73969fc5526f4f1de185  extras.py
7d8c85965009aa2422559ac6feccedff7c401a160520ce4063f914aca48ab768  games.py
bbbf0982249ea923d693132edd176877cdce03cc939ff0a25077935498f639c5  language.py
a1cd2705f9b348adf757e5bf6b632d2277a5ffd54cc05a790b7cbf5d78ba6d4e  library.py
a884cc827028031b5ff06143ad5f51e20e356c6e40bbf97899fda33c3f29fb86  menu.py
92cf41bc4eed6bd8666ed8cf0cb70bf649f1bb07bc18ef2c8514f6560aa48cc2  players.py
c63da1dc73231149f909719a4b829cd398022d3ce772298fd5edb3ab048f252a  probe.py
f4f849135bbda29760413c29f4223312f95547d032f0e6b75500566b5aeaaad1  ps2card.py
c6b5c554b3b2965dafa216cf9f863f4f6cd05a48d6031295c86aea590c42bd28  resources.py
5285017d916fa9c3e739ba912a1fbd1c736f608c106996e58fbc800d514a0af2  retro.py
f7c74561c036cf6add83009f83fbc5272626412de2c3b63ec3ed44bbb26b552a  salon.py
b458b81f32bc5d15a4f50eaac4509a4be1799dd2ab993676c914b23a9597449e  shelf.py
b5141d05a25c7edfd3a30b6e7d902ebcb807f3ff81bf9505340432e74648a109  sound.py
1411cb2f2af17789d84a0d0b891464dea3cea314852d0677043563806880af5e  test_edition.py
ddb03516542ca67597cd4bdf7d2ba27693d8021adb444eac885d1886991e0024  test_extras.py
476a897b2bf990d78db2bab943dc6ec4066861984d50a387083d2af826aabc80  test_menu.py
90abb8ad438f84197f0acea40c7afd448f3cce26fd49e4a2475de7c051bdda17  test_resources.py
e023abb7a3ec472b60efd8c67507c7b716cde378ed85792eeff6aabdd1a5a24f  test_salon.py
0d8644c32e90ce404c309d775476e46d2f2eeddbd464ea6acd834693b59200b9  test_stream.py
1942e0fd56da51995f4f1b0ce8372745140d8915b6add8f165cf0bd2d3054c35  test_team.py
30a36f63c962f5408a20cc35849be260827be05c3b2066dbe55349e8508fe185  ui.py
PG_SUMS
# The rest of the image must be the version these files were written for.
docker run "${opts[@]}" -i --entrypoint sha256sum "$base" --check --quiet - < "$tmp/sommes" ||
    fail "$base n'a pas la version attendue : colle ce message dans la conversation, rien n'a été modifié."
mkdir "$tmp/image"
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp/image"
H4sIAAAAAAAC/+1b63Lb2JGe33yKk/E6AGQIJkFSkhlDVbJHljWWRxpZu94qjRYFEYciRiAA44Ci
NC5V7bPsv/zbZ9i8SZ4k3X0O7tBlkkyyWytMYuFybt2nL193H2ZcZO4qiPx4ZSU33/wmVx+ujdGI
/sLV+DsYbvSLb/L9oL+xOfiG9b/5B1xLkXkpTP/N/8/r22+/PdqzmZSACYsjzpJgmi1TzoKIzcLg
Yp6xWZyyOPR5yrwkESbLVjG0nHKWzTm+Yl4kVjwVTPusWb0jL+JhPoqYMPgTcR/a+DjkaGJP7Dt6
H2oWrKcXLJI4zZiIp5c8K56ydDktnrJ5yj0/iC7yF0Gc3y2jIMtAqnuzNF6waRxl/DoLg3Omvqfc
D1I+zVyR+fFSNcs7WQuYNG+ZeNl0Lr8f7R/kb/cX3gU32fcJv6Dbo3B5EUTFwlKgBu96vd409IRg
B8EVn/QYXEDbDrvwFki5B0sWLF1GERAxYR6L+KrkvGBeuPJuBPOXnFiC3X0+Y64bwEpdVxc8nBly
WLzw0QK6shvmsJN0yetfaFKHxec/A+G6Uf+Y8Ag5Cd9/gO2vfwNyYBN8+PbOC0XjY8qzNIZP2U3C
de0YnzST6YbJvmqJtxTc1yayn8k0ES8j3+WRdx6W72+N5mKuAuCDWklBdRZML5sUJ8DbskUKNPC0
2QYWCLInd8wCBsMi997gEjdGJhttwUK1i5TzSDPKkRLPp2FM5nuZ15pQbepn0he9EJsT+OetJ7hq
T0taRm6yXCRqNCnktS1Lr3hqMjHFJQDNUt4t+SfxgrTKG2pkCZ5lwYKD2OrDKuOECGIcAmWt0stH
dXZKZbF2r3iE+1+2QIpxkZWF4ZWlN/UX8qWSbUvRpQiQ0xu19vx6ypOM6YefdtM0hla7h+/U3b95
4ZLTvdGeg7hcfTELIi8MO1aDxCFDKvSugmwutVbXwLBYqZdx2G4pBu4VzusMwMM0iS34c0J3OniE
C545SCWKAV/EkYNKZVjoLKoz4hXPZmi9HHaqdgmsy5U+2DDzHf34ac/9vLN/snNwYJAtddEQAjMv
OGzjWW0wUgLgAU+z3S9LL9Tl6KeDyZnJTssd+Lz/w3eHn83Knhzt/LB7cFZfWjBTctdmXyFRkQ/8
1c/BdNf75gYcCTvr1T6R1MjPescezoGHKM8Pc6PV9RL0yoQtVEYHRzq1gXJp/a1lhJ9cNMm69nof
9hZbmGxgG6f9szaNTWbK4YfGXdygtarZt7fZoP+4VeesskDogJ/5CL+HAeyh0etia0OG2vptjYyH
NXI1D0LOQh7p+RIM9pqN2w3vnlkpqiJTzf4IvQwiV6EDp76AB+ga3tEgF8PvNfaCnd+AVQWhMR5o
fNwts93MnYaxaH4iI7Lygva6yLi1+iiPUhBvFntf8VYIqQkuuSAP7iXniXBhHrfo1fRTHcOh/pCP
zb0I+cuGs6yKdmWMwT3N8vHBmIBwD86MxrolEHSRxcIFgOZGgJ5c1cs952C+OL2XdqVJSdUCl6Zp
/wf33cH+3vsTUFi7YTAeQzvZ3keRbj+edGjcoh49QWWf3NWcR64nQJl/PaHD35TQ4a8iFNq3aBWX
AVgrP99b4Xqws1NAaRm89BL0cy3INQUkB0qMmKL0O/AWMV8QW5+yFLzo/mHTJTcgtw7/bzAHvWJU
esWB3QkNphwtdJz6esTWmDU2mfzL1pnVt2tPg636I/gfMMYjs9My5heiTvSZEXvORsxx2JBx0Dqm
vwLQgAPAP5v5rfq3YqLCIKI9BfIswA+EN3TADEkYZPRNv2fT0IZSI+MuKT7mF/xatgFnB7BG+4/d
iP3Ml+zP//lfzP7J6rOdtx9eCmatMeEtM86FY/+L1jnWfqRr6Z/+iKYfkeMrq98HkZVjk1FQOPdt
DLFbqiOuNCpBTIIh3roIfgEvlwcttNPIQNhtCLuwH8CTOAHvMMuKIIZ6Ao9yCP4QhA8W0PgxAL7s
YIGvyiAggXVgU9gn3CoUgKo/yS35oqCV4tZ7If0sSEVhDBWuV+j3NwX4f2dcG3qLc9+bqOivC8o/
AvW2cOzkXlD1GABYoFUMgKM4I318BHI9LCHDqRzgrAEcnrGTeZnYgJ4Zk65M5iCoj4n3EdNlFO1d
eEFk0GeUaW+W4bIy6x6IfA937G7apHUZ/H0hdMuyFCC6A/dijNuY51FQ+29Bx1KbY7jXwWe8wX0D
l0HRtmE8vNtNzHcPursfxOXrOl0fnFXi/zJkb2pFuU0tMP7Y0PivCYvrmY4GugR9Fu4ySQmujFzb
7XdaUBKKuvlSph10HUXxHs/UyHSha3OFtwCvFl3oweJOf7UHNge0BppY0zgCfmTSfBs4QhJcg7HV
0YwbBrkzG+xXg0xyFq7MH7pzL5y5K+8mJ1kEPncBq0ZEtv3rybb/JporIDu9OIe5WmTexxPoUuHC
+BWwYVjhgzJaaH2q3jSKV+w8zrJ4wWjDu2Y4AJFrDF9h8qDN5BhmSV305QLwGfDXI+B/g3iwnWbM
M005G5ufrMLBE9xiGzk1d1zPSiMqFqDgYCCzuRcR6TTUgxtaOGD7f4sM9wJM1EbegrsuokjNdRfg
TVxXk5wsk83wFlj4z8z/VwzXzW81x/31H9u2R5vN+s9ww36q//wD6z+zFKRVVEo+OvgEiPVSqvVg
GFxWa6bowgQ9y2wBaM85ZvfBUn1/tLvHZpz75wAeoD+FF17IpmGAoCvjIV9w8J4UD6gCDSj9FJuJ
vMLi8y9LnhdUFl42z+9jUVSDOHYqa0NeFogsmIo7qkUAqbvrOHkLIEw2SELvBrO56v3hu3e7x73e
24PDtx8cHMYCVBxncRRMe9/tnuzsHzgKL32iPwCV3o/3wfZ/ertzsPud81WaQbSCE30LINxoq2+Y
EN9u9c1NG1/S9/HmBrzdgpgSv08gvOmbw62Rcdt7xg4xAcxiwI9ANRghv12gs9hOkghZVbpEJxFk
OdrUPmtUeUNsC4Optxws2U0xDhbjTBwNImue/qFS6mPBRSRRMqBWwH9pdg720OrJ7LNzrv3Uh/+u
Z7OfrvnoaG/803Xf1l5IKA6x3TN2lBv3UrI6Sn8gOFg5ZPsZm8PkAuDzMpVZYBA0XH5eIlwBibh4
GDpaLs4lnEY8j1AUOAQLTX0WgQASyp5jXQsra+jjuMWODo8Ro7r7H3f2dj85Q8BtAS4OSCpSN/AW
7HcsLB5dBWlMvkLX6j01U9MwLEqDRDccRxtqEsrb1f1KanVQ2KOISF7NAY2y0FtGU1gURMcZLgCE
fhr7HAXXIzYFURbjsmFEGkgTUknPl7LcoEcxOzraAf1JboxqCTXf7qIbOMAUoxfEUQKG0/uo17Yx
KV0vrLbaA0AVQ0DAPBkhRTJkUoVcEjMAYqqiCyOS1lNh11Tkba2niFVCCA8EA+gOwNebZiH0yRAS
MPgKHDlsCRruBBUyWrK1AbI1rMkWhnSLWICoF5K8gFWtOPCvGt4hAAggpPPTOBEUmeFbzGtiaAfL
+Mg9sUQhjCPF8c/eFRdzpH7zDUO9vQa9NNmPm1vANdCDqxsIOzh01mo83LDXNwfsQxBj2IekDrfW
R/2XgkJLdjTSkP35pjERxiuYlMzOYMxgu+0hWwiIZGXzT8c7HzGwmM2CqalS/dXZRmOaKkYZEgKn
RAXP4P36eOOlKKX9zb9+t7d74n7YP4R9lNKGXJBGAPf5D6wvpQM/xbOZ1Su7gAnL7dZkNDYr9mxj
fJu3O9o9do/2/x22zRoMxr0fQZUOD4+dUR/AEALN86WPWoRzlWkkivwqm0dCiOqMkoc7mXmXYJf6
MjkYszBYBGUiCV5Oue/cpaclATVd7ak8g+xtBcIPLoJMb9eMQf102chYQ5Lp+8qcO7i6nixVxU45
C82uQwPDwB1pfpibKxXbqvGhN42Li4F7aT5w0tXafK3JVUOxUcZDOfANFiYuxsTxSq5WEx2eKNWa
uIkbnB/IMEl/F16KpSpkMSlwwV9Yl2SEkKkKaAAgGCf8HfFg0pFJkzDdgXYKVkLYLaP9k/zZOj48
2TnZdQcgT/kcjmMr+hFlJzf5Ni2sIJrFp1py4YrleQ7XtTNn0Gtk8JA5YXwRTL2QIhl9zsMwVkx5
xj7FC84OlMUFTeHqDAmwBm7A4ILUpwhQPMqGKmso8NAE8c7KOYJJWjm042wS/+jpdDI8c8BiAZLS
KiUClJauZMr795pJ/cxKRgZGX72e1yN/yvVxEYdLXFeemcGhYJShwHHkpGYpX41dgUVUmdUYUdKi
pEsmYCX/iGyTIjLFRUyLx5kM0lp7X0ZqgZJSCIdey5vBWat5a6bTyWR9cKbmkw+10RA+SETVGku+
PqVmZ2q/P3CeFOGkHwgEdYAHYHevAAQcRuCHliBu5JPYwLLH12SVBYgPAgaKiFcBCGuh9TUCFxC1
oaZvO2AVSQpWz+2+48j7ubxvLXS1Nnr5cmzO6U+vxbwyCz0tjwuRY1X+a0LJ9BnAZfCdMjWAoBsh
TML0BfcDj0TXHgEe/4KYGGhGVJ5SR1yaeoKu0iA//mgRjODQzRdnY6v+icyy02++BAzTfEkazIVT
yZXK8hcQ1HpJOWenfg7I871EVqVMCYVFc51qijzVmLeqahnqcLUtqLI9amTzbhI0JU4ZV1iSv/WO
zeS16rZt9YejSXdeFvm48K71sW3mz+ujO3K4XxwUNHlbtG4U78Ny2tdW3966b1oYbHOrGOiF/fC0
0Ey2/9JsXWP2NITIQK/klWaB2iXg9UU2N0lEKluFNSRKqHNvOs+9Fcp3rMCVhGo1mKYVOM7LVMSS
xxMcwU+A/iMjUBXeFILdkFL6tyoMaNLo5aTDeDakBijZprZrA6vf4HTOOdhaBX4U49b1UUd3VVe0
jQ6uNlWH9lj2fy37W1tjUmc5w+t8qyZ3jPVC+csKNeVHsGF3yMyXZr97Vij45G5CKhU+qt1K/c1A
eMxzfhFE5hS0GvG3ySOMgfxcbHyeeUHY0nFlBXCAdRqgpt6l8cihS8fSpHGhIe7b98I65fakOmux
bPWoFr9eUCPb3kFTJdsI9l8uZb1cW40iaPB6fK+ATm9AB/MFmT8n/MJEt2DCqq4B3zi/APZdK6gp
534GQakKwLHGiKV9THLgoV0VoKtTAjLoy3ElokU6sYqBbsTLopiYQ+jonNIYMtIKVFqJ1kFGEt+c
1Q4gLoR+5dX2ueIdazYYLDC1XMNqZ3ku4dXYEQDkuK8TI4xTTBpZUx6EuvVqvIYWX34wAFjU+wLP
nJnGdIAIM8ytfC2txcuXCNBvMcgytIrWwCepvppWLiGlgEGrFOS/ltO+xC2cWIPZrarQ4/cf5VRf
bmXrJp2RQdPLXrCEr7DSW6Y1NHKmqU13F8L5CoxUj4bsh5KQf8F79Rq24mee5R9QUtSHjuGRAPfo
1ZhaA6epofYCaC0OGRCltMHGOnlXlALjVvIM73N2GeYsXIq5Uz/mkreqb/+Vky3Bu+hNvkzjEDnT
l2EhPKF0SfmmaRsHwmhftKMRMbly4uG5Zc/o3QzD6uKJAFfx5GUZBAWVzwmMIIo4gV4vhPb8qpOu
Oy1NaVYKz9krS4/x9NKsVxzxVVEApYyk0X4vU3IdHyidIt/LdK0y6xR5FSe+ZXLOodSrir9kgk3Z
eX/JHcCnudnHWzfxfHrnQkDiUIpU9cSTOpWhE+HkpxZUA5nMQHa1aksWHfYuuRjBgqtjF457tZ4v
YntAGS1dJRjRNeJn+QiBCIQg2xtN60KA4USetaCqK0mJgDAVxSSJI8G16tGeK+7kK6TT9HKWrFg2
HYa35LH3NsK44s2abpVDhTEEJjccPzbsdmQ0hDx8VT960GZ3BflKphivpSgQFXkFTf1+ADmJC875
uO3AsozmYbaFU09GlGygUzyGCeEFqE9alOc0mVw0qdgscxa1EXO32dpsReslz4isSvZDCqhJ58K+
EIG4bLI1jdnpZwWmphCkZr4aGC303t6kyszyD8b5L861n679gfZCvRpN6ic/lL/vJOO+WbiFqJlO
0tLA4Ko2TJU3U4mXJlqsarnq1Dj18olwEPpykllKvccQ/prqQAt+oWpq4drJz6MlpVwgWS88QFQb
V+auC3XIfz9SPdiSa4cX3eiz040zMtazsgrQEFlZxchBltzX55RpBAHsxIdVLt13pk/qjxINCZqV
mVG/bCFxwTWbkqwGk1ElUezoGCwl4HVcEiiZUZe4foNFYCq7REDSVoXWpObIq5r5ylhVB8nUbTvD
yd0CUE8OvX/z5j1c+5rZN+3xGP4t/msQ2LlSn4feDUUzfRM4sK6+GzVOdpgT4oQ16NXPXWGZWx1G
wzM1ASjhL4AKydfiQEdvP7JVGmR4YjXCrDRbBNcoUXjiiKfC6jUUqLaR0vDWfl406TIe9fbe0g/A
XMdJW0Vl+46o6CF9U1yD6JnuTKvff2U0fYGsXFryj36Kg56Zp/Q/6oUHCepz40/Ygqjyk65LfiMt
PJ7pI7wwqE2D3x08Sd+MfPITGr7e6L7RIRTk3puCQcKqxv9wx/iLZZgFso7amGdr8NfMc9KYJ2oR
3/ztB7J6u+NXENLplwetdO0kjRPYN+KxN81E82yZImkG0giC2CBnvFaFm/mS0cjRMTXzXPuoGSSr
Uk2a7EJNeCAEXsjSlLJNjjKUILZ4qLb5WwYZWrZhRcnKj1oHU/jMXMv7ypq2ylc3yFXfOjyRmgRG
+p0jyer+BUqb/2/jCPzPQuJpwF8+IHQv/NMfudb2nMSCmuorz9OVwJANZJ/mqUAE43f5Z8XwljOr
vE+KDG3d2X7GU7p4XKLwcmalugVha8zwlyZlCRLHVnXKIOsaMZ+USoTYI8TDSJjkxWGE8rtFvTfl
V0G8FKoYbLW5QrEIWnUpdDl2J7MuLfj2QNpwatAeYB7MKJhJs/XuFtUz+jLFQ60L+X5BQ+RSrp4a
qZG2hcD4oh5CVe3D54ZQqyinKOh3BoR7NgZ0mvnVnmg+X15r5nCigWMIhHZ7Kkc4M7UAi1dYwGZX
MWDXriivupLDxkooxHqEsaJEB4obmg5w2MZjTNdxrMJQf4klhIh7SxgjQgqxthGx6RyPe99h0Qjr
O7VfClfzGIo/TDFA/nwDz+gtsdqcz2eyNF/EV6Rh7VX/9n/++y4+NZOEHSSpwIvh9EFE4TfAD+2f
e0Tu6Xq6nq6n6+l6up6up+vperqerqfr6Xq6/s9ffwGGpbbgAFAAAA==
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
