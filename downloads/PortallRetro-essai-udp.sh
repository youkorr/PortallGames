#!/bin/bash
# PortallRetro • essai : les réponses du P4 passent aussi par UDP (application 1.1.5), et le journal note la cause de chaque pause.
# Crée l'image portallretro:essai-udp à partir de l'image locale portallretro:essai-menu2. Rien n'est téléchargé.
# Ne modifie ni essai-menu2, ni la version 1.2, ni le conteneur, ni les jeux, ni les sauvegardes.
set -euo pipefail
fail(){ echo "$*" >&2; exit 1; }
base=portallretro:essai-menu2
image=portallretro:essai-udp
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
tmp=$(mktemp -d /tmp/portallretro-essai-udp.XXXXXXXX)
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
09329eb4657ee04f5619c5a217054cbcee649d246764533ff69ea4c873185fe6  edition.py
489df3075dcaf87251d529d475aeafcec145600fc7ae73969fc5526f4f1de185  extras.py
137e02f04f286dbb38f630aa7f02c8eebbed7b10bad8edebbdfcddabd3f5a468  games.py
bbbf0982249ea923d693132edd176877cdce03cc939ff0a25077935498f639c5  language.py
a1cd2705f9b348adf757e5bf6b632d2277a5ffd54cc05a790b7cbf5d78ba6d4e  library.py
b376f371dc84734b57f9c998b27727506f01753b7b783491c71422218a87ee81  menu.py
92cf41bc4eed6bd8666ed8cf0cb70bf649f1bb07bc18ef2c8514f6560aa48cc2  players.py
1075ecc8fc00e772722885d6102f393dc991f7cdc08b6017e355e81979110981  probe.py
f4f849135bbda29760413c29f4223312f95547d032f0e6b75500566b5aeaaad1  ps2card.py
c6b5c554b3b2965dafa216cf9f863f4f6cd05a48d6031295c86aea590c42bd28  resources.py
4d87e80940c9fabf09ade594ee6dde56afdf3be1b45f1708018efee03d4eeedd  retro.py
01418f5fc871342f33d0999c77777473d04b6a0b0482d5c39bbe51db1450b9ad  salon.py
b458b81f32bc5d15a4f50eaac4509a4be1799dd2ab993676c914b23a9597449e  shelf.py
b5141d05a25c7edfd3a30b6e7d902ebcb807f3ff81bf9505340432e74648a109  sound.py
1c01e8af5a36f8480d5ab35ac50986d455ce95205950228e0d8793a4995274d5  strings.txt
1411cb2f2af17789d84a0d0b891464dea3cea314852d0677043563806880af5e  test_edition.py
ddb03516542ca67597cd4bdf7d2ba27693d8021adb444eac885d1886991e0024  test_extras.py
a4cc9880e313f33169e578b19d02eaee9dbec10f11b1a47f93aa33541abe467f  test_menu.py
90abb8ad438f84197f0acea40c7afd448f3cce26fd49e4a2475de7c051bdda17  test_resources.py
2372fab15b5f1dfd5761c13d23cfdd2edef5caef83836e983a15b5e6e6abd7db  test_salon.py
f3a73fcd85a5978d502602bfc62204ab4fc51551ab5d0aba088e4c7774eb9575  test_stream.py
1942e0fd56da51995f4f1b0ce8372745140d8915b6add8f165cf0bd2d3054c35  test_team.py
a40539b675bdcdd52e6bc656d09120c778aae4d9cad8bdb407afcd36f67d7ea1  test_window.py
3563b2a57371948882657862428b030c1b3dd503b4492dbebe54f3e3b0efd3a1  transport.py
30a36f63c962f5408a20cc35849be260827be05c3b2066dbe55349e8508fe185  ui.py
PG_SUMS
# The rest of the image must be the version these files were written for.
docker run "${opts[@]}" -i --entrypoint sha256sum "$base" --check --quiet - < "$tmp/sommes" ||
    fail "$base n'a pas la version attendue : colle ce message dans la conversation, rien n'a été modifié."
mkdir "$tmp/image"
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp/image"
H4sIAAAAAAAC/+0923LbRpZ55lcgk80CsCCYpChZZgxvybbsKLYjja2st0rmoCCiKSImARoAdRmX
q/Zb9mnztt+w+ZP9kj2XbqBxISWPJ1NbtYQTCZe+nj73c7qViyz3r6I4TK7cxc03f8jVhWtvMKDf
cNV+9x/s9XvqHb/vdfce7H5jdL/5B1zLLA9S6P6b/5/Xn/70p5MXfYMxYGgksTAW0ThfpsKIYmMy
iy6muTFJUiOZhSI1gsUic4z8KoGSY2HkU4GvjCDOrkSaGeY70+2cBLGYqVayoQG/YhFCmRCbHAz7
w/6K2sdQ+0A+nN8Yvzw7GRqBMUuynAYWZcY8CIVxkSQhfsf6sbjOXZhEJ5ovkjQ3smT8QeTFU54u
x8VTPk1FEEbxRfEimgt1HyXqbhlHeQ5k0ZmkydwYJ3EOfcyic0N+T0UYpWKc+1keJktZTFVy5zAA
VXIR5OMpfz85eqXeHs2DC+EYPy3EBd2ezJYXUVyMKQVw4F2n0xnPgiwzXkWXYtgx4IJ5HhgXwRxB
F+QIj3QZxzAhBFMsrsqly4xgdhXcZEa4FAQerB6KieH7EYzU961MzCY2N4sXProwr/zG8IzTdCmq
X6hTz0jOf4WJW3b140LECFX4/jMsU/UbTAcWJIRvz4NZVvuYijxN4FN+sxCW+QafTMewbMf4ZC6C
ZSZCc8j1HMPMkmUc+iIOzmfl+892fTCXEcBBjqSYdR6NP9RnvADYliVSmINI62VggIC8vGIuABgG
+eIJDnFv4BiDfRioeZEKEZt22dIiCKkZxwiDPGh0KBf1HRGcVaDNKfx4GmRClqchLWN/sZwvZGtM
JZUlSy9F6hjZGIcAc2bcd/nXIohSHTZUyM1EjkgPaGvt6IDLsijBJhDXtFohkp1XEo57eCliXP+y
BM4YB6kNDK88vam+4JcSt105LzkB7t6ulBfXY7HIDev47WGaJlDq8Pi5vPvXYLYUdG83+yAo6y8m
URzMZi2jwckhQLT5XkX5lKnWMoEzuWmQC1huRgP/Evv1eiCi6pMt4HNKdxaIlAuRezhLRAMxT2IP
icp2UdroPeKVTCbI8TzjTK4ScJdLq7fnqBV9/faF/+7g6PTg1SubmLGPnBSAeSGsgT2qNEZEADAQ
aX74cRnMLG79rDccOcZZuQLvjn5+dvzO0dbk5ODnw1f6i9Nf3vx8+GxUHWw0kZjYBGiBY3EIELfO
QRpU6yqZgFMddSqfCI/4s9WyqlOAKmL47fBpVP0AlObAoko2hC2d9QEWLBvcZYyffGTSlvnoCFYb
SzhGr2+fdUfNOdbBy83v2KugQWOVvT9+bPS6dxu1ApULaAjwVC38MzTQ37E7bWCtYVWT4t2BfTuN
Xk2jmTBmIrbUEGzjkbHbLLi6Z0m6cpqy9ztQahT7UuHwqgO4ZV47KwooNPzJNLZAXwA+C0hj31L4
TTvOtgN3DLpJ/ROxlasgao6L2F2jjpQxxeSdYu01+YVaOmlgPuCD/0GIReZDP35Rqy65WppD+iGp
q+QKSdCa+NRRW2ujt6aYah/YCyB3b2TXxs26pY8gznzQ2XzU2XxZyz8XwNAEvWe+Up+JzpNL3nT0
s//81dGLH0+BYPs1hnGXuRM3vtPU+3efOhRuzB5lg7ZO/tVUxH6QATF/+UR3/tCJ7nzRRKF8Y67Z
hwi4VajWNvMDWNkx6G05vAwWKPkaStgYdDsgYtQySkkEb1ELjBL3bZ6CXD06rgvpmhJuwf814KCc
jEs52eu3KgtjgRw6SUMrNu4Z7q5j8G9j23C7/cpTb7/6CPIHmPHAaeWM6vqZDJcJVPzeGBieZ+wY
AqjOsB6CGoENwI8H6lb+1FjULIppTWF6LmgUpIFYoEUsZlFO36w1i4Y8lArZq7D4jbgQ11wGhB0o
OuZfDmPjV7E0/uff/8Pov3e7xsHTl/czw71nZMEyFyLz+v9ktrZ1FFtm+vtvyPpRl3zodruAstw2
MQWp+T5NwBxMLdQ0bc2sWaDVuJ1FfwUpp8wYWmkEIKw2GGJYD/STZAHSYZIXZg3VBBgppfw2pT6a
Q+G7qPRlBRdkVQ4mCowDi8I64VIhAujyRHHyeTFXMoXXKvmTKM0KZig1fakP/6Eq/99Z050F8/Mw
GEp7sE25v4Me3NBsh2uVqrsogIW2iiZxnOREj3fQXI9LleGMGxjVFIfvjNNp6SuBmrnBoozdGlTH
wfvYsNiuDi6CKLbpM+J0MMlxWLm7RkVeA51++9yYu/T+vip0g7MUSnSL3otWb62fO6naX6MdMzUn
cG+BzHiC6wYig+xv2759tes63xrtbr0Sp8Z1tt0baR6B0oivU0W5TA1l/K7G8t9iKFd9HzXtEug5
85eLlNSVgd/3u60clJCiyr4kawdaR1RcI5lqvi8UbX4WzEGqxRdWNF8pr14AzwGqgSLuOIkBHjmz
bxtbWETXwGwtZOO2TeKsD/yrNk0SFj67JP1pMJv4V8GNmnIWhcIHXTWmafe/fNr9r5qzpmSnF+fQ
V2Oa62ACVTQo7D4EMOxocJBMC7mPLk3j5Mo4T/I8mRu04G09vAKUqzWvAbl3C5ADH6afwgibiNWA
MDPVNmlP7A8Hv5gFNyIdqkHTN/Yms5v5YRfGgRI801plHTTdBrIdf7iK0J+IDdNImCHDj9QAVCi5
MXUIbTrFWJLFIsminDzjlgVKMIJh96GNNzsEELjbKZ6K73Zdbb8Vj7Bfe71bB3ADlSXsBPTSvYF9
S/kvQr+7oOBd0JAhpxHjispNDFOwXoljtGI+giADGwBoOCDj8gZtjqZzW/k3FYjrn9xCiSSV3thT
FLPi+q4U1NkchIhA5AxixlBs6lamUSh5/f8rfFLqrM9Aal6kwTxbqbeC4n3KoRsTpg8800gmmtaj
YjdAMAgQitqMp2AHQGngrUYs8qsk/VAJS4CS+suiNSax0jetf9XCDM3YxSIIa+pUpeqC1SJVUqoU
mgUGmj/gTKlsjwm4PgtkyzJ7/QduF/71QKHRbTfupaapy8qwKjFYr9C/pTrApcFCcTAn43enMVVW
AHz0jqk6wRiFv2U3htvQUKgNNrTbzWoqIFBZaAEWKGopgqlbfR0v5+cEmm6FbZLNCzzyLvaFc5tv
x2nY+moqdb6KjjffF8jpfd9qYzZh+HQmgni5sGTZa4yFsbqi/6xBha2eSiCkav4UZk/VymlrpWH5
NIj+TEE8tOyzwXB/1OLyd4yzc/PkxeD9dRfRDu934b4v7/fgfkfeP4D7gal58SkgoFCeu+msjx6c
wSD0wMDzg7ent9bp9THiwDYUMBrFN8FQmWKwcJLMZslVNtQCywag7sJILsksKl1E0KMjIZh8YFpq
syd+/BEmTF07xn5tdMtwUTeWLfl08Nw/+vnwtLA73h4/fek/e/Hm4HWzDVeSbY3ocYTtdF+LhWgS
LEifAS9s53jt1oeOQ78mUWy1M4j2ejR4+aFpl3yRGaKxIp2P3sEgsY0gM4DDDJuUSXxHWXPw0Git
NGW+pJFiqoTm7cFdHeZrreJOPU5Va0+KRfRuqyIg8ZhFAmambJ+j/xeIAO7GyRwsWCUFm5hTxm20
lW6sD8drkN2sNvlbCF1zkHAp3f/64+HBm2ftER9NGmx5Rq+1DKZMRLEmhjV3Kwvpr4i9fV1YTdnp
ejSt8wVxK1m/ml2gxS0cNjXQvABW5bFEYRSQD6hjeJWY1H7PrrMAKVcrEM5mSU56zLlpjox7xqAi
cqNSPMyDa/RQ0kCMbTJE6L4mLam9swj90iNo9tx8jUMqkeDZ4enB0SsXQWVFhc8flEawaVq4C3I6
q6z95vDk+M0p10Yp9AsySo2JA97Jm0zzW9ErBTAkGQ0aahYr3O0ATdNkxpi5s1+XWW71d1ACvu+a
HDTPEEQ0axtK4zo0bIoYzH+p/vrz4AOYFphrBHYFcE4f85BUuCrKW1l3U4wX4UM5+5XPoyK0guAY
1cUro1h/rVGi7HsEJyUIZUEUGj3gSChSgzQFBTr8uw6YMaJ1wFrDJc9oCSTyxAb23zwuHAfiZPsI
KMZpleKhvuS4mtFF7Adx6M9QM1frn/njKZKTLxWWr13vURkebQNAT7EMjUb+0oBWQWiSpNZAzWod
jlyFwtpBJwXzJRjb2cheOTjJwx7etsxah/0VOFw0tl/jhub7ngmMbb892HyU4UBrvdw6HGgfdWUV
/G+ELINYhp19pBifZLJ/DkuOfsGMg5cYah+LPxoBvgKyDWVzDSvv1lm57hnMwPZ0DKSDv3UFvmQo
vXVDQTXK4fAYOxFgPe4OoZ1V/PPrMOs2bjJH2SC9IIhQcRkKB4BQkoNUl2/FpvqMuisYZ/cLLAQ1
3aMYjFCF0jwT8gNp8YJGFgPKvwsfnROcxDHG/Ew/mfiBT6marRNaSQx3IoFm6ZohvNO1h7fIQnL+
XGC6ssPPMmAXJoKCZlVbB1Q+N5sJsbDcbr/NgbCCVtuxqzl+vYO9W2W5MpVBkgMttXa5c2uXKoPg
DG8IgHQTxYVHaFViAepoeMseiwwjxpZ5gmtt2qM7Zh3IBIC7Jh9Q65R78D7cMuYZ3YJ5czIw0t9/
WyRxCCwqzoxgMonG6LHH7xE6SNHoAGYx//03dEymv/9npjex8z40AHEzKJiZtw6mt2YwYF3OonFA
KQ7hEgc2X4KlJlpHgiZ/J8Kka6Qb30cry/RBs4xi3zeZVsrEcXgL6/YPzv/XzPubP6qP9fs/Bt3e
7m59/8fOXnez/+MfuP9jkiJj17Z8WKQUUswNBDp7LYr9GuR0zuiZk/uA1M8xPR9s6p9ODl8YEyHC
cxDxGDNDUglmxngWYY5ELmZiLvL0hhwfcofFbMa+8ExtkQjFx2WxM2Me5FN1n2TF1g4BmkauPWIb
q3aBAL1meTTOVuwLwW0grbs0VAmYNRfg6GMxzuPnzw/fdDpPXx0/fekRc58nwLWTOBp3WNPxpKvj
Lf1CN+XuEbCFt08PXh0+8z5xuAmjTUNrv7fnDPa7tmP1+vtd50EfX9L33Qd78Ha/26XvQ2tv0HV2
9gf25853xjF5cxMMoYCVF5Qbb8rFdI0D9K6SSfgBA75RrjJHzHcmbczBPBVoTL7Flm4KUYnKr4Ot
JWko0h90hy1YTpzxAvoZmhb5uQhyt8O55R7a3vDvejJ5fy0GykO9Jb0eNvR30hhr284gwCoY5xCH
PYXOM5Biy5R9OHnmGq9FkC2xEIWbBDT7LrgU2TSAkT14gtITgXi9h+l1jM3ZFICAuloJLI7eXSWu
gX6Lg1ev/KPXBy8O33p90B7gO2IzWGhUpFMEKDzKwkkyV8SXUZpQgA5kZKUF0zFNzHdKo4Vle57Z
N9nXsaMv3qKyZwoWLKb5X6HjAfTxZUzSbgbzRSiEYpyEArE4IJhFMY6Mpk4NmRkT9PmSdxZYcWKc
nBwApS1ubH27lVr7opoM1VMAOoPmrJbIeRfZQh80rwJ4MvynGsEgHwZmjYCzoWJOj5IBekJDUObl
hjDohFgG7Qtz5Iz3t1PMS8A+MwM0Z0NcB+N8doOLCetowFcA0nEDETGbirYxNHCPIyI67p1Ke4d0
okCugBzjOfRUwMI6Dc53hwbQ4zUSpoH7ktAJjQ/XSKUutcVghYajErQ9BNXOD7rmmTFEUCVd5obM
hkDHJ63kNTDUMJ+6Hd570ZgGB3PKaWCxt96n3pAzoE5ZmmfCfXN8enB66D/sOv1V33rAZHZWfew/
6H6WQJrj/rugYAdzWLorHK2e74aaX5TfGGGaLLIiV4Nc4SBIbidSZH7XwNwc488P9gG1gJlc3hjZ
WEBls4Joe/3tBz3jZZSgDYD4sLO/Pejez1i9PxmYiLYK2dHddwWdEu/u7SIB93dQlZO7B0/evjl4
jdYp6pOO9KXrvQ12qSvUmkF9xC6RS+bwfnt3735Wcosnvzx7cXjqvzw6xlg2USlCgTkpEsMPQDdE
VfgpmUzcTlkF5IBi/sPBrqMJhb3dz6rcyeEb/+To3wC33V5vt/NnYEHHx2+8QRd0TI2T1GPwHGdj
nCa2SfIMcDOQDlheLEBaFRBXzKeQFzhk6CIVC+Du+JABS8ryoisiZHhJthZwcp60cqShY55cknIf
JwH+XbT9PIIlyvJMmTlD6ALGePr0xBDBeMrFpUDC7RQlWmFjEvcAlrCm5zIBkzIsnYKp0abFLMfd
oiD9ZzNsADpZLrAO6A9gTsAKUrAD9ZJZVsgdmjpmkxjA0FFoJMuLKQkgZmc5YjmPDQ00HraLiCfR
AUDvdauSA0u0sCz0NbkdjKg2iH0fiH3X7NAAGx8fwsc9jROww72hbgyyH6+vj0jleHV86vW2pAMG
UbLz8vDk1BvAsN9OkWezEJE6DnI45IrA7X4wrlI0UiibHkvMkgtOIL6ScEIr74MRRmhlBTGRETLi
X94eeu4A8BP9COfLEKUjdlzmkVCqpsZcSJIgLqL4QE6TBx9I5FA2fwL9zKMy8xtejkXorZK/JYFV
ZHBHxr24thtlYXQR5VYzMghi1eJC9j0kSfp+5Uw9Ah7vLUu8shfq3YICto0co/5h6lxJr5JsH2pT
uzgYuGe1ADu9uje9V6d6W4KRc+uUnR/NHcoCo4SxSnaOgmiQlbKZoIkErDZlM63MgxSjYQhiksIF
fDFIQ4CQMRqMM3Ha2bcEg2FL6jvnPHlQLlcyxSIpdYYlRnbRKM8WE5QWN2pR5m4UT5Izc3HhZ8tz
lelkjrxep5Zgj6AANARTfEZJYNYUCDiRIACEToD0X0m9KUPWxRvABfE/UJuAE6VokLAlLxUYUgcI
Uq6aP3ozuGnPe0DQoqez4c7I89AL3ze1HTyIG6tyE6ieozlsoPWrR9NqUI5SZUSWzJaUGyQbI2+p
+Wgnw3a4U6fEptoawCB0YNVa5LlIXOL9EQw/mrZDyWwSirhrJck5v62x0mWSWyRx8qw7esQ3vVGj
eKOns+FwuzeS/fFDpTVkNWwkNdri12dUbCTX+6UQiyITL4wy5GEgWWB1LwVw3RhUR3TmkBpp9Nz+
7jXpCBmgDzJwSiZE7dYtaLwywXkUE10/9kBGExZcfd/veh7fT/m+MdCre4P793edKf3qNIBXbhIZ
l/v7SReW2tSQklRlogxn7qKRbSAbM6y5CKOAULePId6PaObCnNEKT6kiDk0+QVVmv3c/CwBa4FjU
R29vv/qJmLDXrb8E/bX+kihYZF49nQz198ZLcjN6tdB6GCw41OpIgd3IluEuVNqHKqVTGdKwXhZI
uT+oZbncLJCVeKWrwGX4VivW95bIao/d7s5g2J6vgHDEiPxu31HP24MVWyw+eohofFuUru2tnZXd
PnK7/f113UJjD/aLhrb6t3cLxbj8x602/7cC9ngGxr6eSjSRAXEHYH2RTx1CkWpuzAHtdyHVTsom
xO9EqvpsOFSMBrOwKoJcOiGUi0CgKh5lpP+hij+7aebRMJbSTx0ZkKXRy7bEjhrWwEweU9l7Pbe7
35Jx9JGWVqriEnDb1qClutz2129L066TDq0x13/E9d39XSJn7uGRWqrhira2vF4dU8uPwMNW4MzH
er01I8zEcPVEtA14tLWS6TcH5HHOxQWo6GOgarQGHRGjJyNUaBOKPIhmDRqXXAAb2KYGKuRdMg+l
qLQMjZkLNbFu3QvupPiJ3msxbPkoB79dzIbLrpiTFnYA/s9D2S7HVpkRFHi0uxZBxzdAg2pAzq8L
ceGgWHBgVNeg33h/BU33XjEbW9sLcaB8aqjBow8C/ZZ4TI+0feQmXraBlBbJPpJYoDGGqbPlXNBy
8M6oDTbQIulIpnEQk8Q3o8qJIfPMugwq66wn5Ok8GDgwlbyHycJlTujDXS8DRU6EFgHCPkMnsTsW
0cxyH+7eQ47PH2xQLKp1AWbexDQsUBEmGFD6VHKL+/dRHf+MJr9talQDn5h8TbMcQkrmgantl/1U
dnsfl3Do9iaf5QZa/P5n7urjZy5dn2dsU/dcC4bwCUb62TBrFDkx5aL788z7BICUjzbXQ0xQX/Be
voal+FXk6gNiivzQ0jxOwD95uEulAdJU0NyCuRZ7gGmmtMD2NklXxAL7M8OMbEkJLtuZzJbZtJYO
rUpVl//Sy5cgXaw6XMbJDCHTZSMQnhC7GL+p29p5DbQu5smAgKxtSP7e7U/o3QSdPMUTKVzFU4Bm
bq59XkALWWEn0Ot5Zn5/2TqvlZymZCuF5JTK3/Mgy1t2VVS9OK5xULhThgZm/jjVVDnHII92EN+U
3isk8tKBnkUgQDu8hVcUG2KAjwUyME4eHXKsy76dIn6+Wml0MNDSCPoLkXr4gTabwAPvaNAzOssk
J0/GcVwwFsPzKKcsnUbSk7c2dfsumdvnETFzOapynwVGnhubNjjNKif/M6Z+tR2UIXOYui37JDw+
6qoAGSWlr8g+RsfPVtXMQyOvGEZ1sGgxFaCzt1RyvS5wm3nOsHrvkJdP0aPDSYAOBXFwwTG/xilF
ASFCLgoXmkyPG8pAgFMiB2WPVbQukA4VpX5VZnLrsTOI3o41TWA0vu0V08c0X7Khd3v91kNmnsg1
OjqmvJXhqoxfHFxdJ0LORXuEv/Vkuirap1voFbuH3rKt/T66PHBQ33oFaje7aM13ngcX0dhhKpVE
SiBUXekOAhpEfXTUwLeezPSjUCw29q2eIYhOMWr7kach5R1HqKMx/2rmB3tnOLYzHTwRwWY4Ohvi
71E9+xihVzuSCmFf6FOMR9S4Q21v7/eHmHhY4DDvU2izSSu7GMiDMQkoh49w0tKY0ZqoHPDTekiu
S+Al5jAJ5tHs5luvymIaZFscdFdBZkXTMCgeTEfDVLkdorF9QQmsF30lsRZJDAwaKCxF5k+xZmDX
52B4mU4qFintbWgVQJX09MK9sITWChlzHIsiA0j5cilSQYYZpbxgFEGdLEhOdEf39pKjHN3xlAH2
hbIB3xFsSQcoAe7VAM76Q/M4QRBsIIw9qZfFH4gntqZAec3K6N6rM2zS5HVLllptctATjjazKyXB
7Q/ITtGYlOk+IGNvRO6osLQWkGDZ25S7FeapnG0KSK2acdfpagc8TZKqs9Ey95/0B0dSeOiiLlkU
MvPo5OTN8emxf/r0RMlNuAWYPz92et1By2km6JDd3xqMHHnX39GONmDwtZ4lCVbsJaoeLQuhUrEa
7iIQGACqhmsJ6KnmF5ItMKLFyVV9scIMKRoDhBxAogBgsXZNZ4EakW4BF/o/akYrjw+pDBy9AfoL
HNp20YjdMi0oUM7qinZCqjk5pEnWnCiFRYbod45bS1FuM4ZR+SGOU0vYoQnjPiTedauhqxZI0adb
LFzh9kdlgCaC7aOvq/RFSBrsjir+zxYkKOrXt83Ic7DKCTvA5fVTsYIo12rrr4E9OU2GUPGvQ6nH
FIeqDW7delnlqqNUoEWoSueLJPfMGOhYS/VbAz+2hZoJit+HZEtY1WpkrVb7Q5XMW9G42iRTfHmM
k77frzRArNqzTAq7OjJPUaBbPkfsIGUI1T6hH9GqXeaaHEyeOcPvkcedr25oVf4ktYLbNBlYpRTk
QguRhksMyS8rGZiybpsFODHL/M1POCqC69DtgtErczk/EVg+a6mbn2BllXWus4XPRfYoj8dp2M1s
O0swQG2+afaZgk6SwNqdJsiWPjH6bmuy7bO52rSUyM6/2uXYLRwmTAO565QIruGHY+m1iufgYRtD
ICo1fHS9yiRBGW0HvQDaRqLhI4Ep7v4vNTaj/GYwgjbibFk/S6tiN4HKoxkacjpQvvDUNSqsWjry
A5QdqQaqlc1V7gyG21lvbzhSpoL0cbc6YovgLBCTu/uokBKooTzaazmnToLkJ7EETJ0n52hZMWQq
detTJawGbS0EfIk+LsWKCVQ1JESYxhelVWkTVQFp2hYMqoRTPdQIVXOvqZ83tWbQj2mnVaURZ1II
zMYBvhHr/bXj/uBNzThY0zDXJR1JbVWhXE67+Z6TGVs+UKJZy3tO3SrTDCpDrZSkMbN3QEoYSnTx
zmjA9BVY4ki1wryRPqq4pzotXR6yuErVHOIGAhnlnqsEGUy0IyfvGClX5rAYvwCmzDgpRvaRomkg
9OQYcUOblyl3BVP5sjLnhuNvmErCrgaUUxjbWYiQncZ4PKp3fuPn44XU88joyDy2UzQk4dRiqZCh
Llpqkpwr6lGasGR6FX8MyAqPmB8/4q2/CEJ65wMGe5SxK2viIZBa04vMUwdW6HZBoa00YxSgCcyS
cTAzVPP6eX1RMLsl6DHn1DiH0zw9mbO7SBbIbmubR7KqNg2IIYdzNuxRQsJrs245TJx7XFNm/khj
QdXrDZsHPEMl5GI49haHCgXeyq1ClvmUNRsWySCsw99/A2jw/gfd3ULzk7qjPHuFT46va478kcvr
Mg19qpWlYwR9h8Yp/k2CIovY0VKKglmWrEsg00+fkktRmguoFVFaXcQmHQm1Imk2FZdRslTeWlcf
aJqTcskrr/CCkl8YrR/3mJqpgA4lNQT9TD9K0infL4qEgTIKE03I55zm29UW66ecchSOFW2FkFtU
XaGlfJLISahj3zLA+uFySMhuqd5Tl6RqU7eyH5sYHM2NOB25Tu01IUbZbl3TKWiaXe6dVa7H4qgg
/FsAtka8Vw2UQn5LeNQ6ALbSUH3COXFBsIDOdkblQttVw/5qW7Ggxz1Kn5bVCtOqbKU3erxXj4sR
xZ3yeQSS5oDMSAtXirKp7/i6RGuBZ0taGfeSFyCgv7vg8l9YaMbGLxtwH9e8KYrF1kLWWLA9BEtN
8Km+VaFdZbY13ywDxX7EFEOzUMdmyT9VgZDEASs4PvZgWM3j1rxq0lwJBjoe1nYugBfmeVqcyWVy
JrtDRwE5zcPYFOE0EKc45CKnaWlZetIFTKT4kXfWXUrLsNY7/QULx5S5D6bzsGc3GHRzkbSepYo2
3BltnZvvr8OeuSVfDYZVx6ykxNZprOtFuJjvQUe0s72w3dtzZH6nTBBsOXZTkg+bIOusjypr0xWm
tgLfGW8p9l/YILSDBETyjSPPWKVABm0kVjKBT0eYcmozs2s81KlmdJM4romqBl/GhyC+sSZne+wL
n5RiqIbsLNiVI5wx4nvK9W6FRg2+646ZZsqTSKULWHUuWuFOlVpGbXmQmBFh6WR22jpCCwTkaVdx
tVsDEahYbcjDc9OdacQgEFYVxpcbOvUSk3zs7QxXI0AtUvbkyY9wHZlO1+nv7sLP4p9t3z7SUMyC
G4+PSwEIbMvvdgWSLYyIIOH2aqdW4v5NeUCY1PvwbEKOL2NDJ09fUx41HqLOJ3LMo2vEKDzzBnR4
t1MjvcpCMsuu/A2cYRvbqZYPlmGUoCrZJG4u35IJdBu9SaiBDKY7x+12H+pe4yC88Xg3nsu/LFK+
nLMR/kd1KrFgZdwUigB6gTCchC01j3TX40dqwwFVo9Bny7nHCu8KHaP9YKPyu1c5QnAlbMhEaj+N
ZmVIRzqzOLCz2hav2Cxt9KWxU+UJV+Vbj3hCQCkL4aW56mQnxpz5cpZHvAfAonoNC6FdPWueqBmq
+r0HLS2wjobm4CNa0/bWKlxjuJIHNo2SNxLoBq5CFFNiBxC52b5ipbJKpyLhqL7HSCbZ3jS8bRqp
hy+l5m6uaAsL1uMIGPHCebTjdSM8+0HcsF5E4Xx0BvQq2hF8pwMW8eQUB5e0cb5zmNUb2JMVPT5v
heaw32vwhRal/I7xZEs/UbPZVwt+2RafwnRnvL8V50nMyI5Pa4geN0BaP2QMke3x7l1M3tM0WQAn
JEAE4zxrnIvLc50Af0fPV7Xj3Xt60pIaslzQN7igr02b1V21KTY12GXyCJGrttjSkvegja1aT9pm
H1tbktfmChTmTlrSR/nD47D19PyGa6T1T21Jp0/rUr2rLZV0/RT7bDuruavpfOoPzVAsr01nZ2iC
1Isy8/MZtzByTOkCFbFxmczaWa4+kuPaSMjvdAe84SQTSeEr/3xBC5tK8iIYAlZHLIIl+pNwkhmF
aMZTPGJ0BX6RFdSUV4UHXQogCQM+RRWPLF7ifkbVn2OkahCfcBr3HnY///d/rQJVne1/Cef9ZnNt
rs21uTbX5tpcm2tzba7Ntbk21+baXJtrc22uzbW5Ntfm2lyba3Ntrs21uTbX5tpcm2tzba7Ntbk2
1+baXJtrc22uzfU11/8CNGe43wCgAAA=
PG_FILES
cat > "$tmp/image/Dockerfile" <<DOCKER
FROM $base
COPY --chmod=644 *.py ./
DOCKER
docker build --pull=false --network none --iidfile "$tmp/.built" "$tmp/image"
built=$(cat "$tmp/.built")
docker run "${opts[@]}" --entrypoint python3 "$built" -B -m unittest test_edition test_extras test_menu test_window test_salon test_team test_resources
[[ $(docker run "${opts[@]}" --entrypoint python3 "$built" -Bc 'import menu,transport;print(hasattr(menu.Deck,"large"),transport.PAUSE,transport.SLOT)') == 'True 0.4 23' ]] || fail 'Nouveau transport absent.'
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
