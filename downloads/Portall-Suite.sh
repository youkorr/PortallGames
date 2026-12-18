#!/bin/bash
# SPDX-License-Identifier: MIT
# PortallGames / Unraid. Lire console/salon/README.md avant le retrait.
set -euo pipefail
export LC_ALL=C
umask 077
app=PortallGames-Plus
base=portall-games:1.0-catalogue1
next=portall-games:1.0-catalogue2
folder=/mnt/user/appdata/portall-games
fail(){ echo "$*" >&2; exit 1; }
[[ -f /etc/unraid-version && -d $folder && ! -L $folder ]] || fail 'Installation Unraid PortallGames requise.'
docker info >/dev/null
# Only retire historical instances once the standalone replacement is running.
check_plus(){
    local live
    live=$(docker container inspect -f '{{.State.Running}} {{.Config.Image}}' "$app")
    [[ $live == "true $base" || $live == "true $next" ]] ||
        fail 'PortallGames-Plus doit être démarré avec le catalogue 1 ou 2.'
}
candidates=(portall-games-{auto,batocera,debian,lakka,gpu,one})
machines=(Portall-Batocera Portall-RetroArch Portall-Debian Portall-Debian-Plus)
declare -A containers=() domains=()
old_container(){
    local name=$1 meta id label
    meta=$(docker container inspect "$name") || return 1
    case "$name" in
        portall-games-one) label=one-preview1 ;;
        portall-games-gpu) label=one-preview2 ;;
        portall-games-auto) label=auto07 ;;
        portall-games-debian) label=pg-debian-01 ;;
        portall-games-batocera|portall-games-lakka) label="" ;;
        *) return 1 ;;
    esac
    id=$(jq -er --arg n "/$name" --arg l "$label" '
      .[0] | select(.Name==$n and .State.Status=="exited" and .State.Running==false
       and .HostConfig.ReadonlyRootfs==true and .HostConfig.Privileged==false
       and (if $l=="" then any(.Config.Env[]?; startswith("PANEL=")) else
            .Config.Labels["org.portall.owner"]==$l end)) | .Id' <<<"$meta") || return 1
    [[ $id =~ ^[0-9a-f]{64}$ ]] || return 1
    if [[ -z $label ]]; then
        local image
        image=$(docker image inspect -f '{{.Id}}' portall-games:0.3.1) || return 1
        [[ $image == sha256:* && $(jq -r '.[0].Image' <<<"$meta") == "$image" ]] || return 1
    fi
    echo "$id"
}
old_vm(){
    local name=$1 file uid disks
    case "$name" in
        Portall-Batocera) file=batocera.img ;;
        Portall-RetroArch) file=lakka.img ;;
        Portall-Debian|Portall-Debian-Plus) file=debian.qcow2 ;;
        *) return 1 ;;
    esac
    uid=$(virsh domuuid "$name") || return 1
    [[ $uid =~ ^[a-fA-F0-9-]{36}$ && $(virsh domstate "$uid") == 'shut off' ]] || return 1
    disks=$(virsh domblklist "$uid" --inactive) || return 1
    awk -v file="/mnt/user/domains/$name/$file" '$2==file{ok=1} END{exit !ok}' <<<"$disks" || return 1
    echo "$uid"
}
inventory(){
    check_plus
    command -v jq >/dev/null
    local name id
    echo 'Conservés : PortallGames-Plus, tous les disques, images, volumes, partages et données.'
    for name in "${candidates[@]}"; do
        if id=$(old_container "$name"); then
            containers[$name]=$id
            echo "Retrait prévu du conteneur arrêté $name"
        else echo "Ignoré (absent, actif ou différent) $name"; fi
    done
    virsh list --all --name >/dev/null
    for name in "${machines[@]}"; do
        if id=$(old_vm "$name"); then
            domains[$name]=$id
            echo "Retrait prévu de la définition de VM éteinte $name"
        else echo "Ignorée (absente, active ou différente) $name"; fi
    done
}
retire(){
    inventory
    if (( ${#containers[@]} + ${#domains[@]} == 0 )); then echo 'Rien à retirer.'; return; fi
    local save name
    save=$(mktemp -d "$folder/retrait-XXXXXXXX")
    echo "Sauvegarde des définitions et métadonnées dans $save"
    # Back up all definitions before any mutation. Do not execute data from inspect.
    for name in "${!containers[@]}"; do
        docker container inspect "${containers[$name]}" >"$save/$name.json"
        jq -e 'length==1' "$save/$name.json" >/dev/null
    done
    for name in "${!domains[@]}"; do
        virsh dumpxml --inactive "${domains[$name]}" >"$save/$name.xml"
        grep -Fq "<uuid>${domains[$name]}</uuid>" "$save/$name.xml"
    done
    check_plus
    for name in "${!containers[@]}"; do
        [[ $(old_container "$name") == "${containers[$name]}" ]] || fail "État modifié pour $name"
        docker container rm "${containers[$name]}"
        echo "Conteneur retiré $name" | tee -a "$save/journal"
    done
    for name in "${!domains[@]}"; do
        [[ $(old_vm "$name") == "${domains[$name]}" ]] || fail "État modifié pour $name"
        virsh dumpxml --inactive "${domains[$name]}" | cmp - "$save/$name.xml"
        virsh undefine "${domains[$name]}"
        echo "VM retirée, disque conservé $name" | tee -a "$save/journal"
    done
    check_plus
}

# BEGIN INSTALL
unpack(){
base64 -d <<'PG_FILES' | tar xzf - -C "$tmp"
H4sIAAAAAAAC/+2923LjWJIgWM/6ChSrowCIIETwpssEolshKSJVGRHSSMqqrFGyOCAAUsggCRYA
SlRGhVm/TJvN29qa7e7sPrXtw1rnfsCa7exj/El9yfrlADi4kIqs6soemwllhgTg3P348ePux4/7
aei+96NJMPN/8Tf7acPPoNejv/BT/tvu7HezZ/6+v9+zfqG0f/Ez/KzixImgyV/8j/lzfPVaeXl8
fWYvwyhxZrPW1Jn78ZFltluuAx/C6cq3dl5dXbxV/u4DZvy487uLq69Pz6+UvXCZ7C2nO2+OX569
UcJoaoo6zPBh4Ud2I4bii1a709g5ubj8vdJquXfz0LMBFZRdc/momHs731yfXSmHh0dWu71z9u7m
6veXF+fvbpTbxvIxuQsX3YbRaL1cwW/R2B7VCYUbw51ffPn5639SeP4t29i+/q1er9Mur/9et/dl
/f8cP41G45JX7Wtc+Eq26JWOoaziYDFVkjtf8ddBnODLlZ9E4XHk3imxH90Hrq84C0+5fN1R3Fng
LxITKtyZROFcWTrJ3SwYK8EcyYJyCa874jmM06c4mC6cWfaGm1GSvT1m2ZJg7qfPznKZPrrhYuG7
CbcX3/mzSdraNb7wdze896M4TTihN0Px52Pf83yP83i++z7NcQrP/DWJnEVM30TScjVfGkrkLzw/
GsXBD76hAKwC15nRm+hHuAKIpP3AF4LZzs6OO3PiWLn24zgIFxqMwxTP+tGOAj+eP1FGo2ARJKOR
FsMADIUbGYfh+xgbhnoMAOzCnxliXKIo/sSrpR9puplXgYW5LBXV86xQuXkf+A82jpYzivqKeagt
m34XE7CITYMu5Z/6tqoWPwLphkHa9OzehYA0/BwAHNd2u5iZu2Hzn7ok018445nv2TCymUbDM93J
1Jz6iaaGi1mw8FW9NIypDxuSQ70QleRfijm9B382sxHfzHm4CJNwEbia3jR7/Z1sjpJwOp35PEPv
/Ud5CrAKQHpTZMHUp8eQlXpqGNAfBN6HNP1IPQFwxkGsrBbK9/5KWYarSHEmk8C98yMldpTvnT+u
/CTxTdXIqir8qM7KC0Ko6Y2vRJ9+nM5gAhX6piwR0SNH8ScTH5bdSpk5C9efwyJXvBU2t7nSeA4E
BSp95UdzH5YN9DAKV/eRD3Uol8eXl6Kny+UsgA5GygxyRSGwoab68RagNsyhHfmTyI/vCEplUDMG
VRBLIFy7Oi+OiymaKipV62dnFsKSNl0HoDhyZ74DqyrLlxKODckuLPjEnvmLfFZXC2gqnN37Xv10
TtQPhfwAOr1lfUQIa2tdaQLNmn/6l8TPV1Uw4XaOCuCX6mxCpfDlz//4f8LvD5T3o/LpnxWiQABu
Dwibcvx9uEr8SM1BHS5FPwxcx2Vg09rGX3/ZHECnqQZbZdqo1vQ+nWs97xPRnpGYN+qbfw8oWOhc
gltTbOe9tNX0o1qamS72I01U/FnsK1qPv1Wmi5MtXR4CNQ71jx33fd0ICISqhFf4A9R3FS0q1SjB
QtHU1VI1VA9YZlWvrY/AqEkvTc2Se0JFuastS9ef0Tg/p3kTOZ8kfgiSO6A4VPXRtj4Ei0Sjgrf7
R8O6drhHahRM7xI1gymX5g6qy5nzqNbBE/AydAMHsHxzB7p1rdXXqMA6YPBSuqHO/EkCf7hvpUFW
4ZMiSE1fBGXXBI0zUlpsCEqq30pdHupPNpQPz25vXRHZuGf12FoqnPhLu1VAFAKBwOlC3nI/rKMK
WZdWupY/N7EV/dmT1K5IY5lItIuTOSt3onO0tbgmvWzvxm3e3+GtVZqRartdYmhTmBH21PTkEZqc
20+3dit1c1g/ICL5MTLCEmQNbmEDCGuJTHlbUX8DDIGDNP7Tj0j7YecdB+NZECZ3n/4FNl1TIvzb
yGsKIFQMgJQv9gJgDWCBlHBOMKCiNq5o2wJgjiuIkkf7Jlr5tbtjmZncwqDVkJV0n/+JKws3kZoi
hb2oNDwqLJF1sckZ+U6kb9ounqhpG+mqMDbAtN2rG1a9uvDXibq5ISpriFxPtMPVSu1ww9yO6OrG
hqQtj1ZbVjsrn4otz8JEbO0osJj0XiJ1sI3la3EZxnt71Vw4pbGtFYgENac3KTPsnZuKAbHBJppa
kZ7CKFIOQX9G1deDDDpkz4OFhll2qYWmnPaMPhk1HWtZW+YKKhsRE2Lw88ZZS2cMuyvPV1aBmDSe
D6nB2P+c5Z3RkJmzWrj1bDpJnyYJxqMnJB+xieoVqVZULzUI5OF9pTmRm9L0J2gYijpbCdqG/TqX
HX9py2JD/r1mGiQRtL5MtUgNZUy7UBQjaRGVSeILO6eXNf3ZQEe71ZyirciHTSNOpDlbRVERBVgz
Up4TGfh18M0mTRTX6/aHVw7g4065YEYV7sK5n/XMoA7s7Oxgn1BNBUmh+16oQgp6E/xuEoWe+7BT
aj1uHLuMKRNnHswebZsVU+bxq9H5u7MbCd1EcfwLDIQm8p1fXl5d3FyMbk4uDfEJHkfvLk7P3hz/
3hDLmnUrsgKJdEKR73jc332xDEjXImmdNNYAlVQfgh8lQImCywh5dvUNLR0Q+555yqf/DX+jYDiZ
rdbZF1V5pmi7XO8utqEbkB7fEfZxZdxc5M9C6B9/onVt5zou6v/p8c2xQVVQniR6zOGFCjQeW6oF
K+uoDO6DmCSuYhIsYGhSNUxP3FkY+1o6z3MHSKyY1TA2V3Mnfq+1w/b+vqgEVvoknAEMmYDuJfPl
nvmtZbVWi2CtGiGupvsgChe36lcXb8/UYeHTt6evR1ffvLs5f3s2Oj2/UocSgqNqU+O6dXP+HhBW
m4cesLjhfrsNA8JVEhMkDdKjjsL3Elx/pXwFy3fmo54V6PB7/zFWQKZ4xG6i6hUQOnKiR1NSvUa+
6wf3fkzpIey2CCAFR2xSlTgNxyc35xfvrm8PhmVhWE49HGbieIr4Kp7T+LgvQAeADTWdaHqfD5Y1
o0AIRnECqDpPNZ1UJhe28U1ayRIlha0U8NUWulugLotJMNVkWF++Hl2fXJ2dvVOH5mpJtEFCQZt0
u4RqVxdvr40U5ziLUB+ymlcrponlUNB340qQdN74rtJezOjOuhhDrehiKsvj4S6AOcT3HFYF3CfQ
ex7wnHE2eC+IqcMaA6XILIvunmDeNawV1dgV5SuNpz8oywstuunC7CT+SDRFGmdRugdcV0zZ6mSs
enKZ8wVr118minZxfRZFYWT81pmtfH48u3hFD1S9H0VHdcM5WyhOksCK8FGLeNlTYd0vIw2y6xuH
RbtUPPP9pdaB9R6gmnwB0zcaASMzGuHSH40Ej88nCib/0cTb9fnrm7Ort8bMmY89R9kdHSFiA1QT
rS1wi+nH/3CHinjy8Tc+/nvi/K/b6fYr53+dbvvL+d/PdP53gzxkku4zQiDjDcNUjmewsfiLFRDW
MAIOGUhKrMCOpsR38NtjioPbUBKuYGeaO8v8BHACbEcCbH52+DaLViNSm6cHeBE0Fs53OPvl+Zs0
4/kceHOD/5xGzoN4vFjG4ulVMEv8iMutgrTYb4EVNGCXXyQGiCNjOiVDSiMypiNMz+Z+f31z9vZ6
Z+fd+euvbhRbUX/VPmxPLE/duTx+d/aGvlgHnV53rO68Pb/mLOOe2/MO8cM7/jDoTPqepe787qvz
mzP6MhlMDicTdef1xZtT/jBxx4MDrPbN2c3N2TV8vCWio0GTY6vXOwQp7ldWv+87B/i0b01cD1WK
v+q6BwdOH586vZ6136F8bWvc66u6kVZhHbQnPUo67PX6h218mkzG7j4VPHB7h/tUWe+wMx50qTLL
OugeylV0Owf9MbczaB+6XIVzeOhRFf2Bf0h97HZ7vf0B9WLc6UKjeRVtFyA1oaTeoL/f4yombYeq
6MBADvYp9bC/P6CeWVbnsGdhFcOdnX/IkEObO2tieYEZR87uATbhpYNswGI1HwOPdST4pksg2QlK
P4nSWQMCAu/kLwkZ74Ap+iFcEC57gTMNkT9KIicAXIznYQg460wSPCID1hsQndmm+P2jMQ88I14t
jIkTGQsffk0jZG/tdOpuuQ+sy3Odxb0T24SR5sJ/0NSr1y9VQ4MJaRvwT2wtnp0hsom/NC4neOjF
1OZlYF7RH23QtZpipLlkNR1r97jT6kdlIWj8CEvSRAS/89ec6dY6GuZc7yw07gLDtQy3Q6yv1ja6
g7YhRqsbGr4B2qRjhy/4hmNASDAAdKlhrJTYU+j31Neo/pLm4b2tPbZmob6n3QX4t5Domagxx348
GgSqR91IVsuZr1FTmtPUxi1H332vU1OOMcbGfgiWGoLBtXSD/nZ0Xc9HOco71Om3pe6sjUcbgGwi
kJEDaRvW/uEh1FH41rPaErdKBVhrq91aBv7XMbqS7tgzQXoOliB/aOtWZDzCv3UT/jaBi1F/5R5O
ukAABEe6NtxHI7KtTr8PgO8bnY6V8to8zQXNv1Szi1W7WLeLlbtUO07QpsxNq0v5W30q0ey1qVCr
Y2GvYL32nba6uXSnx6V7XBq6S6X3O1S613H39wulncilkt2DfSw4OMBy/NLc7+kItv22MQlmMxvI
5MBzfaArD4GX3NkDvYBNMEfGDziBt9pB+8DotvtGH9DQAu7AgG4bXXzp9feNQ3jH577VM4DcwMvw
qIRby3D2CAteu9Wg1tYPkHvd7Ld3f4CXTm9XvONrk57p7xAG2O+5k2zSyqiKHVw3O4dUjdXFaoje
Gz+U80t40eFG4TcUpRY7WUEuVlSyISQ8aWHBxEeldQU44z2+sPpM2R6fdXvPvce9Patb5eSB8Yc9
XNIdUf8iOsbTot2o5T3ueo/67q7Zrx8zzKxHWOc94sSmz7qhaIjKMC8tzUOc3NvrGdbgMHs7kJbl
94aLAwIOYo56Lqi2RFllwrIEMfl2WMQMCRxApqzDbtsY9EtQeaRB9ff7zUFn9/sWKlsHQFaccQyz
YHVgaeu7uKJB0oc655ppHRhmf19vpTSAGzgwDvb1kgyWgAy4ROUg4YAuo3+KaJCneatZh4LmG1qr
w09Dwy2iOVUBOAd/HvWUpkFxA/4Rza5M9uPj88fq1JaQPKsS/7Zg0T8+Ng8O8K0Fa+exCfAaEsix
xu+B2rDGV8C/pnYJ57le3Ae6epFqHe3UdQcYi54xIDBYHZwrfhzsp8DZ7w0EcIjtKgIoIBpAxNbo
Gf1heZqhtuZgN9gNahHW6rT3cUuhP81gd587Hux2y9RmxbSGOrvfzzqL3awSlBQaiFIrHgVWO9i0
hBFukWigDajQA6LVPSAoWDCw7j4sHXwDnssAFgqIJL51O31jv2scPkXQIiJg0d5ehyee9xzchfjT
0EDOVP/pdQxlwiR4C2ZUzMgntSN0GTrZRwAwy3Plx858SQzUm+N3J//h4jrVxrlRuNSCOesBj+Qq
U0benIDwLXIYcz+5CwWbVFOrwVw8fLE1E3ZQs9fX05YIiUdLJwbaEpDY4ESJQXPgeMEqVfQ+GHc2
JJiZyRpqy2TO7Q3wbZBJrPASw4aZdZOa8r1R5LsJEIwZsTBt46FlGXct5EqoQd7wgEKK9UJNcP+w
Z7xgqUIxAjyE8RBeqCAvAitnfdu48DCDuQo821b/wfPnYXr+1IxXcyptJkEy801/4Yaer+n6s27a
CCJxrFEyUBvehY0ofMjgA9JdbHPxGICfCOVduEpSkswaLspI2w9qySBZf47VSDpxm7IAyi01iacq
l0YpDWifQdoe1GBDddPkToubqqI2Kd9te6g/p56Wzi+adpan3Ax0KCXYcUawKOeRnOe2ZQ2hlj//
4/+lyvCGlMxOkywjUaLcaJ0pm00+YYapf46RI+Jo1aQSdZX2w96d8lyxzM5BqSKWQDRUNDPzDE+7
d3sPup6du2AFwtKJswAh24UKdSLOlWMazF5zXiS3BAKatn+AAsMCCBdsOFIONLEo2y3Cvpue4XKm
ki0pHfF2azqMDXWpmYGhyY20h7CvHwCvAfK5Lp1A3UFDwoItBJ4g1iukGQkzpxUHubbXu3lnoYG9
vczQFd5KG9GjnNcq5LWKebFZ1FUa2sxIjMgY08YvxolK39gMEn8ea3p1nweAzJ7b6+cRH/A9tx+f
j49qTS4fA3/mUTuS5dzMeWRY7EJDcflQlicFt6heERFKp3JUDdcgW+WtYv9fo3Kqp1z7e1903DMI
dONwbST+OgHKZQPrhgfQ9z4fCRqTqc371lF52RBwb7GCoQ01SOxKlZBjCyBSkFInYHuYe59xkHRB
+QBIr6R5YkvCgnraN+ZoyuUnU6JxhjqfqziS286whX8QhdvSoGFz4EFPqzJ+xThVmxr1p8jyWvCd
9DTWgI3WM2bBWKoaqU0wNwsEB955p+Kj1HAaGlqnSxxK9qVAMR5e2IedfnaKXqUdKbi0/X2jB4xD
4fRFBU5IyFFFpf/afgCh1SrOKGKFZ2SGNbCRWvsgWVmIYsBQqU0lM2nFHsvd3GYpJ4tsTcsCobVP
tQ5ADNUN1OHptf3IDtWAb2jtD7Az0Oku9+XP/8f/DoOTpNxH22r3ayhcL7eDm8PG/gA8WR3hfmgN
dJEkQJ5+h+Fjyk7B8M/ar2uLyDUIzVBK6x0clCvrwnihqhKzHBiJMy6JcOpbP0bz5LVqqK+c+zAK
AArq1acfcVHEql4iZWvXhrE1tQCYpF3sX41VpVitExVaO/oQfFSHtrZ2W5ib2NRW58BYu83sHWRx
vR7R1i7pk5wxzAgBAYo8B06fBwn8eLrIA9smU30YHiWhildaqliu1dPLElleqk4uq2ERYRQdlMI6
HRwAP/Z1EHGYT5eWaxRKi3WKy9VIwiXQjCQJ5/LKJRUKrFV6aPVynuDOR8srm0u0oLBk/QyEgrdg
JDTTfFxoPJWzoDobl9/jMXmsvAsXgorRp/xgE3mSDLvklValAOOpTdIAMb/Md3I3S6J2fAfkSnDk
yK060WiKHLVPJgyqnkkhxTpM2sw1cbK3OEIkR/UEsg5tg5Qdi9agre92zK4ucyZVA6d/vZ6GCa6T
1mH7r+p1v6fvWuZ+odfy7KCNM85QZRTjKUhXeECiSYcl5mvYa+PAWbycrSKgA6VBQTEe0XiGzPN4
apTV2lArcbwst4MQJm3rWWk3BPIcA0ejbSqOBx2d/V5X1eGTQbD8KcOD2mEwdiZGopoLj26pmJg2
WBIC0kCQ23qKl4JmInQp267ZA6ktzTjYJtUWFGuwO2FxQY/zmqWK9wclw1dJSoVR8yAMd93iJzOt
0LC6pd6K7ol8An8op8xVFYRghCvQGaQdnZ68qfY70n4kiIR1MCi2CMWavXzrDRaT0FZPP/3ntxeK
sqco786uyY5wWiOIwgyT2XJqtdHESyh7eCGoOTXxPqAZryaTYI26rjTPTpWAI/3GZg1rQESyxBwg
tzViGsiz3W9vnIe+BCRgHru9Yk5cdoArUoF2v6/LcH2I7dIsd0si7TJ50elvFWmnLJbrL/Ke72LN
u+ZhyeR/mbTsTmH7/d6Ii5svC/KiSmQ680pZntc3MGCo5bEOmssEkKf5/S50tAkE0UDlo8SDwa4z
DxI7r7SwNkuTjoPGVbqF7aNWLTx/OE6SyFn6ygxvmQLHkDirNWx8aJfuslGNCXzbgUHb8OZeyCwY
3+2ANgQug0gKnNvhfvqO+6z65//1/8FyvwlXyBh2rBI2TZx7m4aFYMadfUIMTeLHtU1CKrbY7Fjt
Qqud/W6x1f/yn2iZQH5hX/vn//JP0PwBG+gRX1lIF8q3jB2IkyhYFpl3Q75q+JAxAPnCgG1nRnfP
chvi0vUnRHjKZuSStwSLIIoTOzeizrLs5o/V9QqcMsxxDwb9Ur5fQMNH7CgwWVrGMKZ8OSTZtiWA
lPOQhnVYKxpkzT4gS8gN4w067nTT+kgU5wMN8qPKJCTj66K5dL6DJuz2PvGIlPtFPkjBKw4KnE0p
z1G9mL82nAjWIet/ZTNtGI/653/8f2FkmmSxDTLDoIMJ/1Uta35LqMdKBFxPwMKv8RcOHoQNas/o
Snw7yQDEUnQPEFA40t0OyDSwcSCHYRmEDXqZ0yfz6BK1EYh0S7hxRL+bVLp8WrG2sRni0Ev6eboO
YPNtIZBXihZxif3Y7B5skwhgdEcfuGEhFxhOYlCl8NC02qW9dhK6q9gWBewUnXeeZtQr1aJKgMT/
TGagugWu/qoz6O73LdXollKs0hlS4EqMN+p4i8Ztd6v5mBlPyEnXJPFPzv9wpUUtsaFRR1vrFtAh
kDg3cxtAPKgFQJk+jqtfYBzEZSablMe8edO6BBoifdKf25ZYofQV6G6CB2mVPZyqeyDUy/p3SNsr
7Y1Wp6rufYQdq2kN9M+YH9hIaGYspPJWM37AN8B7Y798llTcgpqoM0pAANPxWpUBvajsd/FD67Ai
6qXq9srOUF2nWWM8bJAyocHeodgIcNdBgp9Ll5u72sGSB7CF5Pr8lA8qoVllECnIO53y/dlUm0bG
8SiblPRAdapZx/NsymsWr+1WKXG3Y9BQhfYFmhXaAVKFeV5O2+l6eQwrxqql7fJGy0QTFRz7bVQT
EbkHtpqIKOS98pNwhZqeQ/lMls/qum3jsAcl6C8ZL3i9Tt+HeZDy0tnRg7YwGMbQadcom9gICmX1
283FrtUukqlxuLaxKaAa1BTM22FX30zJsju2QAgjbaEXtZJbNZP7JTLE85JeWRSXa5FWyCMszFGf
lk4HpomH27GqiwBBvKn8Q6vfT2sgKDGr9k7aWdGWZ2vrqBkjMKebctqs1e4V2EzAmQ3sZLcLyxcV
bKc+eRVIwoVyeWIowrkAcONAZPFezzIK7j/9qMjaxpy9LFPLB5C51St/FkTMnrJqKwKp50fYOXw0
d1fQp0KAjkTo7rxc73dROI/ZyYHjJitnFsTIyqp//qf/D2o/Tj9FaoXAbFNL8g0RYOrZDCm2y/dM
CQX4ommlIA7JMkjiIrZB/SYJsA80usns07+4d/BAPhiW7BHAWaEDBvcOROl0qDCGCS+2D1JjyGHt
KR9SLlO67vsRHQ7815pbqdgb4HGO6Yo3tPXpn5XVAlVKCyiJlompFwvn3neVP//T/wT//meYUrYp
pWldkJMWlhWoFAEY+qY2hRnnrYCTAIy4cju8bQ9BCq3vl0xu8vvngGR9o3eAFAce+qgiQBt84Cfm
6KjCyfsNVL64ELvly8VlDVM+N3g7d63EOAGzVRz4qyhHMRja5cxxaeDim3LyzZniJwgRREacxiWI
UPDHX8T+fAwrGlFfhs4yXhtK7OD5AR5zbp6WlbvK5lxyEoG9QATBqUrdiCh0+ABt0b1iH92OXL57
jVP1m8vXaM8///R/z2m2CHkyLCm6tKjpi1gMwXQRRnUroUgEDo1+u5ux/aLQx3QMWqyL+86R48J+
gNagmQmyFyBpZVJQ1O3X0Ww6XU7ptqX+hMydrVcpi/Ssg0P59J/dyFlka422bUDej3g/q/DNgm+K
0Ksoyiu8xZVmEGeVchlxJPkxF62r1ysEAbwkByzKfeB9+jGkVYlWUQTHTz8CVq3IjwNDNqUVPvtg
wuspiHPQm8DzM9GudDdNF4zAOycJyoZ26aoQiIZ4DVVMybHClY+315ASIIrD/oXm54CZr4Pkq9VY
0d4EY/ZvZCqMzOgKx1/ch4+ffsReHeNp3Kcf/bjasdTRjugZEPzYyXJXewjL5RpgAIie3anDC0R+
HDsBNHSdfPoRYBUqvQPl/Vc/mMo1oFzgKy9hv0zI6higF3/6ccYXchZogLwi5zeXPamj1W6KW7Gi
lyfhagm5Nuy13R6sDlRBvAEopi598LrPghxm4QUfGGXaMN33WSGtByaD98b8RCK9VFnLN37OyX66
MspecoJ5xWhaqqPMzVfspwPJMULtMWbKIW27x6/J7PC2a89YQpylZseodTu5uA+7QYin4520fJqX
emD1DmoO6w7QqKjT6WygOaweyjRDkLXd/5zdJ2foUIeMKudWH5lqsQuQhFOvmsmXVsRKGtgAZRVN
jVyziafHVq1em5o38K2ZvjUHaGz82zCIlHnGiFV0dimf3+nBwHsDlA34iXj9drfdc1S9ig3sUWID
JWZ4tJC5lHMjr1oU3aA1WavMTiM2YFtd7cAX/i8KczxR5qPpWPktMIl4OTX98jKXcAoqrAKQq3N8
h5YttpoyUVk7VOkb2DSulAuUK5JYfDtmzah4+73C6jnx+q3EvmZ1NKGOS7TbUJ8cK/UGEJyOmp8f
DITlaWVEyGsNKkYisKzF6VlmXbP5iIbOZpkOiFv5+CgOBOZfnIVu8v95RwTx39L/pzXoVvz/9jpf
/H/+XPf/rmBva/GNc+KRgW1hRaCQqOiYB8TqhzB6D9vCPamI9zwncQxl4d/zhXq8dYVOgoE38z/L
B+j3wJBk1wCzC4HQ7BKdUdde2ENp21De8Ecjvb9n4CWuhXD2ABKkRlKzgv1LbVvpjqKo2XwHtXg3
PlYJ1byCT5r6oBooGdgkMfOFffjgA5kUZmZ0pRlEnpzYYv9ND/0ZMCTQEnYn8waAZqgoeeP5/xJl
OeqVzr0kDYxGitWCtW8E7PpqrEWq9vdH38W732m3f9D0YfM7/U/4dnv7hyG8DPXm30FvVfhHNQhO
QCcbLPgg7H2DOByhI4IJug11w8izUT0k2hOTzm4GxqxyUs6vLw4HQKFZQoI9wI9hfkNljsp+dP0K
DfjrJGL3LzTHYnflBlJ7Ecni0ox9/71mDXY77d6BdBB77ym2MmFPF8Uk1H7fe7dH+0Pll7YyVr9b
t62TUyAS+KBiFzDZ6hwcWd12nqcN/w7UWuciHz5K2wr10+Y6+oMj61AYdgqVN2fQledKt4dtoQae
v912+kPl10qnYpknqqe9xsaTZ7qJN6JLeaK+W6t9ZPWGMGezIIGZV/OLFFB/G1qj0s9tpdMf7KLJ
5KZWBEARZLv1TXWOBnJD4gIhIGgO8NwcGbAcZxmSRP0BPLYlW+8A+oZwkdYS/iwgG366DYbyxMFn
KF66wgJZtQAYAuhy09IJEXa23lKiitIJCJoL5UVdF0j/CsPJPU6gEW3WryMomPdNjPMWs9x2u0fd
bpMfO8OhMHYfq/9O1UF0Tk80hjiZuJrygTRtZSGvVlGrtN54JrIVZyik3xS9FtMtcBDG9gRijYXj
s38dzKKebGzjL8QrUUsBrwQ0PIBOMHlkqpcBQDIBMWfhAwIal7BqAvTUSu+QmOT0m8qy47torBI9
nhxJhm+ORFO6nQJFwcRbWFWdgyGiaPHCrNr3LPfQd7r1XiEV9SEI1GptB0eAPTW1uZ1u93DS9TbV
hqc67mos8c64KeEazCh2oe9j9fL6cvT6+O0Z+WOhzPU1L+OlWi7Z/cyS3UJJ3IdAXnfvNIC09vcg
bf8BNqCXFxc3Hfhrw85TwHaqmfQUY5X3ZPPk3StVN4DP7x70dH1Tq53C3Qua7sxJNvl4EVv9ZvfY
URgmha2+9gKGlKt08SD1A8t0A6Qjlf3h4+aubnbjwrqKyRTKERuALpFirVAlIeIIDVg0veI8BZmO
d2HyCnde8piysXpp9+IjZHIU6SOup7mwSQCNs5qhoo04txim6MNHveyEjTw3cTWzWdnRdxgT8a91
cq3UeLmGlslRM5RCYpP1BvEAvhsK8015IWTNCiAyskIFF2JZLw06gI1lxoV2DFadZBDg17JaKvPh
ayvSjVJ2sMn64myvY2cCN8DA5o6AnBnO36NyR66ZgAWezZTOPqDWmP08QeeDhTtboc84ZQ6gD1q4
DEAIfgTWLzZ3SsfIcZU7wh9OsomDZeAgruqFTQ3Tb6dkoTHFhSyqE8ZYRD8lcyx1j1Y7pQ2lw855
iBOF6Li5KjurqmgYgqSXLq0AE+57eT/x4kqEJEu6bMTfY6JkQl9ZvtlSWU7y7rAgqwPJMbGpEmtL
iVBv/DgHsf8987uIeGkCgr/0FbUyGjLI5DWt/lCh9pY0L1VEsbLRoti16rqPBciz2PfLqWrAbx//
LBf4O0FLH3UxCclbI7kFTeboBNON0O0ioryq/8QOptIZYMd7mqb3hjYyRkbyuPRjumQkBKT0fpHU
ScqT3vMb1o0GgZi2wIw/D24cLNAX6XJNnk1n6O9j7eOL66KfD3eFCvupF2waTmEFAktl/bRBCxMV
u0gNiehk6FM7O6KgcAstRrahi2kb6YkiCBpCQBBf9EwrWmR0/tqGi6Qru3jOAm3atv7TIEaTn1aF
EnQOKIMPmEUXDSGXiqUDomWpKbF5Ccdfm3xE101tuufgvDENoV7RvmILG/jpkZJatZquE/tIZzXg
IYg06eh67RZJU4mWCzP3ogG52CDSa3Z1TmXzLS/PwufbWtWtpeSdGck+umcWMJN9FxAo+fQvq1c6
ry+d1FcwQ5Qs8UoOHtrnLtbIGxwe8OLuE86hzWCcsf0VJuE2m2ncpbm5z9yPS6c448JmKbMTtWwE
7TNakFoVFk0Kc4DrvPVgL21SvcB0F27ESV6plRq31OwOF3etrW6eS/38qV6PeUha9txUSn6AJc/H
FiDqM7q1mrnz5ZEa1k/3rPuz6P/EBcK/qQL4Cf1vv7ffL+t/B1/iP/1s+t8LojzOTAEkbAHO8uG0
uIczC8P3q6UJvKviROMgIX3sN1dvYiH3MQ17ILNI1mqQl2B0YUo64WCxXCXwhOw06QyFLvfOiVEz
/LmO4oLwSYUytLvyazTK1DTQt4qKWY4txY7kohkZCzsRnRmJWsOkmCxGmGYYr4KZN0LFhB8Zylc3
N5dXPqtQ2a0rfLziEtvd3F0s45o4VkIpIEncOztXZ5cX6ELOC1zgeuKljTYJj6PW6BKkj+uErgGP
yEAN9wbY5ON1XRYRvAfE8NoKOlSyW5vWFWUXIJ2p79AJ28ILIU/2eIZ3o/FaFkYLGvFxAiqsywWu
kfA9VYyamo4LBZGRGb0MH6HS6ditTRqdhLMwogxOfYZj7x4jGqWD8TYM5vQaKlkMevWpgx6kPgRB
IfV3QSBqhZRVOWn0jcqyLSqCKl07Qe2Qocz9qeNFeM9dvYZHSHyLf07xE+YEfIvx2m3qzAQgJ6JS
ZPnpowAjvUfvR+fn56Jy1yvU3Do5xQnBDyenolq2HsuyXdMrHpWg419g0pIs6TT9IkY29Z0oSySA
v4YvabVTC8h8Xu3rFr5DyTWa1KpvAzcK43CSQNq38EUkdAftatoIvmYwmAOs3qK+C2jTeOGHtvrq
5Tsf4XocuY7nj8Slc8DbcIrJ1+++xqmELK99FHppZd2qXS9Wh/Wz3QVk2Hl7/K3dJ0U9/RI6T88n
pyuR81DS+DoPSBjpfAHSXkDpJ1SdfMZNus4gNF/iqj+/oMIGWt076FlBvXz3GriW31yevVZ19ucb
uUWf65HL94N28YkvDiovlIMRwBr/YaeQU8FU0t2+sAa7aLmffajV22VdpZmErHS7YOEEM418g+xn
bg/rnP7462AyEnH10IFE5Op4gxN2moTtgDK3Pqg+I985JR2yLPPnygBUfZQ0AdmnohrguV2YgM/Q
LUvjEHMs1MxQUdMiR0Q1zis7wntlGi+M7lMYc9xt5GNJvk+xtf30JkJ66wJZznjJ6p68eFGtDnlK
SvX0IOTRzhXNQmmbaZgrZk1UoCrpoX0oIGF+xkj5qoIpaSV8crmCzZyfWCahrTJWz08u3rXpbYOi
gObeFgCX9c3ceKpn1A2YhQ0yMVmEoDH4xsvENVNMJbbBHvaJEljF8Ul7PTgodiScTOzSeYpAHbyV
UDizkRqEUspzpb3utNs11sPFkBRS81Cs2e2UHWcDi2aLNvtWKXXpzOyaExPpQBRy6L+0u51UreYs
HjWqU/+snrm4A8f2LTv31O5fvIiVXytdPAfs9/f2uhZhCF1w1doG3Uyqn0nMdk/ZSuCEDtJpX2eY
wzP3JMdu/dpGt2N09JKei/t22x7aWscy+ApLEQRVG0W86dLt6Hrl5l9glFxkbALS2sbT0G7nWU/f
PWgGz3q7nUoeWKF7e1bnADJg5p7+7KCq1ZmbwFcvg7U/Y8eEhhjP+NdWf6g/kb9pySVevOjVximT
7K9g4AjFOsdv786Or87IbDT1M/Y+LnoyW4Y2bay0ZAurSS+ejC5DxLOKk7OjuigCxOlI1A9vnaem
FuoIdkZFzZ1QLsS9RuSYCXswyIKmFYsb9Eu6dZU/NlVFO1tFQKF1tfT5m+tjveDwRKwcUkS+6PA2
i8MTim2y1TjafgSOWe3MGOT217t7R//x+Yu//+67PzWGMDIYXVHNyc6f1LskWcZHe3toJjuFvWU1
XsV+hLVjsD83nO/NhKF0K9uz4z21iYBvqnvMQ+6ReQywx2tUwUMqCUA0HCN2JhiPS2+qJqq1s8O6
d2Eq8mg18o90eheJlJEcS4YdSBm7u+8f9HrGSPBXQlEuI5csl/moIEvlJuwHaczYBS+FJrZlUU2T
Oi25K4W6qogi4bS+JbgD7eciCjJt5kLu06BSgw2IY/uD+g1MSut4iga0RwVvSHuW2VY/4gUtikVj
c5gGWIHLmuOSebo1YnqRHandBp/eA7NFXz6tzGBJYR3WbsVJKXwzsS+/tHvtXs3GgErMDFk4Msem
E93yUS7peOnEzcakPZX1VWpdDhF6pSbEiqQMZO2ETcoC89/jb80qZYJl82gDj1HWbc4D4DxgBj9u
jC1cUpGmoa6KsYtYpUpaCZvRO7+qmdwJF2A5ipM3bf/RFgoTM75zOv2BViSksHzVZko49dz/I7D9
ay+YIhLqtT7FGHJ7yEnBqsaTq8JZrLRKS10SRFseZ0rp0iBbVW+V4mOmmUdIf1bELYIM9aB41CfN
S7a7GG39RTms1VONIF+T7wa4kEfMTwM2JXKbE/kszOTDPZMP/Exx4mf+5hIlM+Ztn2w5AyJjRF3A
UUaVTI9l3tCTCBnDps5omulHsHoAzIuaACpSRXy4qtXgvOl4Xul+er3lQ7qKkKUYLcIHJyjfaxeU
g1fZq1WtQ0lqEgPgOFHabIZ5PJ5yILG6EDvpKbpd7Nm0sHy3nTqXsfgnnsLi5f7izlR7tB24eaDD
rQ3Js5pjfW3WJ81a0aJVWuVGxaB1slkaSuZLm+NabThT3QrXEoRMOmyaCHWF8Ue8UZA82odtfWtJ
6DgGBNK254KeZpxfXRilQo3lSGKbKlwtSLGApAWWXHU32RLer2lXz7Tr7+KUdpbbKbmqrIbkG7Tb
dQexZ/QHVfV1+/LnVl6qW4rUlN7FwyPPIF5CAdIno+0AkEUXDaw4CNPGuE0bwb2JANTmyxZ14sTv
Rx5smWkUyA1ql5SKsKfMbPcyJC+ZVe1KvcRRQ7Rli5jbzZtGaaso7RFi55C3iiEecZfW/fBzLGdI
UVLWl+385cqQWkXIE6G/rh8XibPmZxYRT308oI44zN/LcD7m0GCfEaegMsrU4LagSZOFt1S/R9q1
0eLzopX9hV2WBZP/Hu7/oA3iv+n9n3av3+tU7v/0v5z//lznv2frpR8FeOTmzFCvEvkhBlPC09v0
lrOKGwyIVWjtSHeRFdgW39Op8DfXL5ETz684w370zQJkPi+/BuSGM3GqnN/DR6KeHsGGcfrEx8/Z
WxKt8rfqSW52cktajbRqipOZyZuXJ2/TeFGdtjKPlXCiCBtaVhi2MPKvs0hH7iTZ7e1jDD79kEbb
jBR0vwTlZ54yhq3lvbDynERkpXo44I2Ukmz+uNvbqZdzyyLu0sGQjbFNUMG9bOYvZG8SFZmxdBc4
XI7YGiWXEs7wXasYPEOetuxkLvM6LZ2y1FRcvcEt7DUJLSrOyylJ8FCSb/4YRPRJMAnZoq0dFjyD
M6fq2ZCLtCeUB14uRlenv7v6Ez29u3j38s3Fydf8dvLm4uzbs5N6MG2Vl/BDvbT0pKSEdkJlQV+A
tXxYhOfz16dvRsffnJ5fnF6d//bsylaB4XmvGvj59Pz6a0p6df7mzEafQGwDVUk7f2ere55/v/eD
H4VFAV2YSkvgH68mNurGnShyHrVy/IVM2pGmFg/SUFyq6HV4MZr8R7sVEzQ0bul/s93DGzPVDR16
AGiB56UY1TXrIxQ1xIWAShHuHIVdXU3SyNW0krZwzWLRpLaNfCAA5W+P8uLDDQcKIAop5aySIiZc
lsEKYm6Fea6V40WvWBny8DzDmacPUyPnwS4MDLqBLvVqMZBObtO3polxZqA5eLDaNWtelklSnQoh
rW3VBmk9Jhp/2aMr30BBgVAUPFuotSx/qlgiqk2j0NTnX718+RX8nKsGxtcx2vRfx+gdwE5vpIfi
z59Dt5vwlM8BR3feEEp8o7JEQuu4ogKQ1/b3IYV7LZzWxWbeKGDrxsI1JDidspRMZvdY8tjY9DsL
O44O+or6wS0aUaN0HF+54ZJnKlmC4jzaMIGaXkv0S0o9BqHo272dV2HmZVKVoSo4R3eu5tb/hXGx
SeQHtUQC1SPVW83nj+rHyni4lZIuSAo1UXbPVowiwak1AKjOTg6K6kqv6ryy3kFm2VlqjXArNZqG
J/9vm/8TthhR8jeUAZ66/7/f7hX5f6vd7Q++8P8/E/9/HaBDELzADqBY0I2my9cd5muN7Ho4qu6U
ie976MQlNXQHgYEPvJQEmIQ5ULhH2chzLplnljl7J0F5wo038PrI2otn2N93dk6Q7SvtwDunZzfH
529sseFc0x/ccvrnwCVdnxy/OTu1P+RBaI60A9iBYOeheG8HbWO/gx8pvY+uJTUMRorpR9qg1zaQ
V/kojrXDaeA6M7Ig0u782SzMotBeh/NcUIrpGJuEFV/BBxCEQL6JEEakeULxA9NiPAchP0SmfAOd
q7btfVIX09vtUXdo22MV5kQtee3kca8WSN9GKAjh4L9SDSpndIuRWp6XomgBWE26nbBiK/vCrt2N
sR5u1LgzHvRaAwHohHyDs1QjjyWz5wIsihh+NGyDfIIV7broU+UMmLLnV4jZL9rz1BlaJXulpduj
o5Y1FO3xS6E2uipFyFKpiz/fUrahmO+vMcgwVYYiYRCjE/JYWTgY8cdULtClAuxGIC87boIRu/pr
5fLyOI00rICI7EcP6CIyi0tXGCBa4GEcuhc2ICJhwcOzThuDNhJG8HOlow+7vb29vnFHf3YqwMuE
YSf1f/SkSPpHe1CKNUYmH34hQqe48vdQ/Uhbeel80/GcpWA8Yt8NF14lbJRoIovgJnKVjSvkvLBY
OqVD5+RxiYvVzomMOfdRxi8WLIs7otgLs93tbVBZ/5H47n6HvZX9sRwehq6WiGqeA09+sLkamOX9
A1FNs1PDaqagqPAsfCNfgDGBXMbYnwYLwwXgriLfM/j01zPYw7Lh+QkaepRBLSYDK2hRBdVIcDSH
9RdXpTmmKrYpzDMkyS60Sa1m3RavovOtbDScd8OYJG4PEJ270sr7VhgRZHje36rZdx8B2GmHDFTV
G2ivY0Cv0O+JjdFad7PRFF0Jz2PkP+N6ZXEBEQENKecuGj3n18cO+7a4G0fd0G9x8zRdP5hp5mF/
l24fUoIO9KtUloS2iXrG7tlQZvuQ59/DkR+Z1uSjcnzy9V5M6f/+A6PeR85d7uBC3yM/JFTqaxAF
1RIiT1QBptE8tj/A4MWrzkUQdmkKPovPAMTv/SRNQNiKhJrqse+jy8M+5QboUMZ6uRMP8GczjSap
NAH3NtselgfohjMcYrtNxzTwlkbj3eVa9DqpWMjD5P6OD96emZ0JfaPL39kb8UrZm5OgAZaUvER/
mhlDQJ/nsfrsvnZwG1davqxyoZPkJfRJFIfApMV8kiFAImKNM9p4K9+eoQE/v+LjaAmSLbFZQsjB
tYohV4El8HORd7KMbdro0cxR39l0Li/aNgHksgoQ1ShyG9nm/9BK+/DCIps5TTQvgow8tMQ7bPkv
BnrdNckbtpsSFyVhsmL01ByhD+dFLNvZog8rO+0gGaSkgUzSj6RPZrHSK2t5sHRZ2ykDKKMKAOJ2
8dYhZqynp1QF7s4lnUQNtGU7eAlEWtp3L4iSR4Ig+eoS4HthQ3/K5ijB3M5HjFxTqfWUCFemTHQZ
hGrqHWx4mA/dUTKWGTge84/sRzINhHho1bjNvPfr3F5TzfwH2d8mOnnyLLUpPvWOhiW7dtodaruJ
KwF1XR6SCC5fGodAc427/ozEAYBY7Yaa1tACQaLeiIDnWIybbT7ESoiwqCf5ak9T0mmUTmb1Cioh
nFHXNyK5TMMOAnLoRRC3Sx4ZYYHXwYRHKisFCT3LKJVie7YEscIXdinWfAHAm3V/GN2snf+n6093
1fOBtbY5JBqAoCXS9QJ45U4TDEyr5NVj7pB/OtTcobvbAPjwH/yYiTTWgPpNvsCY+rObB2usTths
mjsljC1MK5OKguLrqG6dFPMLvVRBoZTJJJi/hnN8CpEFuICzpCfDbLcP63TUBZ0+Kr6FQp9KVVX6
lfN5tEZkUQ81+7jRWIVmMB3k1d9UbmMLbIdSpeKDGmyobEcZmor6b0r1LyqdKoftRRC86G8wUC3c
sr+JwiX6m6fgcm5SdgWdDmUCWAIIUhpOf3ehV7ssLsFcoVT9VhXXkxhvy3BCFH2CqQcmJkYmdUZ6
B1tUVEvXqhsTM8/VhBy2b9W6+x0TYzcty5oXoXoojV+kkTq61g4FakIXrTjMDRYodW4P0AE/c0yw
tXvAgzmzTz/WXJ9hkNRJXjxpnF5ddwKkhcg7OEnS96Xj1m9XvimkMoGwnymSbXEJUAXBlWBkSDkX
LIirBKqo/nUaZqB6yQiotu/M/2Ya4CfsP/atQb+s/x0MOl/0vz+b/YcfuYhtqJfkCCZsQ3EcuXeK
C8y9Z1Da3F+sOBL5HWNhdnjAtqgOW9zh+iRNcitYyDYgC+FZxZyscFVkpiB8Pn8ZhjPoibtKwujJ
u/5BmKmNQ9wINyiRN970r9zBp98nd+EylrXOouN44yDNztcXam7qk8c6/p6DJfNGkKkkhZDmC5jL
ulC6+OEZxBrI91vIJZ2SqdGjez9zDGlvUqvW+L3NbINPhYPXR42MgJP50qiZA82i1CV8yikTnjOy
WTCUkkIIA/0/Pb45pjsaOwXnZjZ78uPLG9CD5FE1ip742PcOuo5bLT1yEDOn6MIEEj7AZJBIsmWE
sV5jN/L9hc0YYPKfpRNEWinI02pRtm0gwHAtVXK+0aCZCmiiceq1wdjAzkn1GhdibKd78WqDxyTe
PeI8aAKvDBuBjre/5kGiQfclz7nuXJIpxc7kSZ9wwCwglIa8CBe8OKGKlHvwdqo2GFXrevwZGe+D
hWe4c89YG4/Gg3FnEAfqFc8gCix/zhTQPFW5vJTlgJptG8SDn2p57zyi0b1dboc79uKF1d7SnDWo
b40i3yTCxo3EatTF27YmLBaYb2NBkJqHtO5Br10/te68zhh866hEBzSCt4A1tt8lsWm3eMZfuapa
9hmQdrJyyX5Ds8KBvm0XwmnIvrXmOFftQ94GkF5tWCs0FxvEQhcP6IgNFpP1a5C5u0YfD9/ahtVp
41APNt0FTpH3J9rZFzuEjLi+s/kKXGFBYfSKuRO/16shP8nmgFh7zABibQ3fuRUU5727Dp20/UYV
cdV2EaH/w9nVhV6kY+iFe6Yhv1b2UpWEy6ph/2HN4i5neo5Fay8XChpShwLYA4zAss14/EntnIh2
JJhYxRmjPlQtDpjVb9WmgPgaY4z5MvXTG80i8NFut9vZI821IeIe7Xb2+3t7g3a7/gBz+sI6PCBc
Hr+wxHFb9NyS1jNvFTSFJain05qI+5paJa7mtokvHLDu0tatf8aFJWTBNk4O4qlV44VhQ/Zks0Hb
drRpJc/3zf36+ae7WJtaFFSGd3w0q0ULtFtx6WK4LXt1rjHIiJhkeNT1X9oaK5Y2VZOzeKYXTCY+
sE6uryFA2QwKmxiPw/XmfmtA0F+0gRpL20NKjeg7EcTaacE1/fLi5qtq3bysGderqeSJ11nSFf+/
hNLiboxodqMaFvy33s2gR6vkcTcDIa6RJmREb/o1pBE70W93jM5gsGkMwpFjMD9iHy3p6q2v7HBw
aHStnwqPtBvdfvvzurFl1qFr+ZzXurrczLkxo4bWDuh2Wd9w57k+d3q/W46IwAdMF1/T+dAJh0M3
GIboTh7S+YEjAglOH+Ph4Caa4qChXp7gngocnnySxBKHe+fjSQwPJRM/cuMYEZdc+q2Xs6YmMxy3
J/slTotSy9EkxB1C8qXcUS6+Lh7cfQm789+O/R/pf8jp+d/MAPAJ+z/Yottl/U9vf/+L/ufnsv9D
SVuZBGvSylDMl4XP0X7wqmMU3INUzhf32dW/ZOH3GX4Zt+tkMIAg4qBwsSjegNtw36eVvUWlMrbg
3tVrbzbraQz2R7NT1aNcszb4JypyZDNAQ1brGGRalXoqCWJ3JOCpZXaCaXwd9P8dOBnA+YwhWJBt
GBqPOcBvLR6F+01ydmWWbX/IGwtdWuBNYDJzprLpCXpXli6BdLvNzCVN0bc8uj/CJHyW9Cs5DzEC
oh4CIwHyGuYxOtzsZ+W12iWTdGqx0x/a1N/i526He1K8bJ5GbBna+L0SHy71ZwzSQC7zcumK66YO
8C6wdamwT6o6X0gfG+RFT3ghmk/tMfIDJIVpeeQcCZCdthTJiP0+wYzQReA0ypFRjlmEtqac1IQN
1JDCFel1J8h55v7AENMNZdoUn5MaAF63vuA+dyArlLl1w9Cv24selIsKV23/zsIA63TwDfDR8dgW
hnPIufHLsKgbJF9cIpKSPrTht2yLSNrB7GYErkYtW/A38OvEiX3JWxBg/jdV6/w5yLrbVJplKzfv
ZOY7i9USNZZkKQPPpUwFrWbJ3UEW1MDOsu6pGPBbrWYRDmhKhZku2UJVmNWyuaNSKZN0diZdcR+R
mY9kCEhbNxOmMpTyGA175CtQr3StlGPvDEPYkstA3aTDcOFgbayGM0+tL0dlOjWFigSwvjCajYui
wo3jCKmHXGdtuTQ4uXvnVboKAgBFDN/UYXaaPvORXkUJFKfsmmwZNBYK66yUsXHGSCg8Q2cW2u00
c8WTR9cQga+Hxi3NgSF+L/xYHW6pqyayumHV5r9CISPWpDvt1CR5fwdRWJ2OnYLVU5qGwZ6X8Vrd
1ok8Rm02sicLbYacNBjjdtvgN880OTjgidaN4lQXV4SbLzTZn1g4t6W634Sw3XIk6dSzG+GcnP+z
UJr0HVsGXhueRh6x5HBO6lU9mN+FyTlZ6kuxYgxyti+7KKstCuWo+medNjUAf591DnjozzqH7JDi
qaoEUUr9Qk2rlFI0FuPpeYGQsf3NlpmvUL3UmRPHfRX7d32H0ot0KF1WPLvCAhdew8ws1orBO9KI
9vqqm8dB2zg4AF5hiqoV4V534idlq4KnYbIhV1x3/ZAaECAZuXi9wBuFC9cfURycz6p3U67PgLOV
wpnHnldS9YHZNfb3ATjjGRofMCdFq0VygMIOTvSfPt2dtBvcSnlto96msrRL7j6tshJeoikT9QQI
PxEO5UPw0URaXN5E1hs2j+MVLJvaHRK7VgqZRHH3mC/MFCySAiW7aGRo8G5ggnjkZEhid5vkeLPT
a5c9wXzmRkWgt4WsQ5pTihaOEhVQUXqXJqLq13RJDmPQgQ1sXMxqUNwfDhhS57o3u7w/3eTOp4AF
md0pT3v98RbddTLvA/+B483X+hmmS7+GNjMSIzLGFP9IlEmD0IswSBuOYWFBJramzZqRnitJtc7u
A0xC0hzruaYUPt7pW1xBFfdR9J/H/biDrmu31NAQ+Ohb6vHQ4GlBgBmUVqo6TqOCcPT0TYlYfsQx
THae6NEYw5gYolPxLEzirZXWNbup0nZ1M14kUTiLtzGo3/urz1lWn8ub4fllvup2/pplkENC4H5d
Et+EPOrUJgKQQjdwEv+nM1tZpMi6eifOfe33EgZsZC6rUWnyOvLlvXm08hEBaZZ/ItuMO7VGBSmQ
oErWHhvYYlJG55nJt59KRzAbdpjaAiF6I/G37klcAkAbsjXwhww1P5bxeum4AKK6nYh18/56CQIp
7wAy3c/umsKzTPrhk4Fp9QK6vJnJG0p6nRUrSzeKfMso7xlVZJAvtX7G8SSfOzxBCqoWSaTzFxD5
yYX5JKLc8nYhSFbS0RC+W08m8j8JeZflWxc4h6Ocm+i3y+zEUlydM9v99hZkWpp/NPqdv6he6/CJ
evcP8FQnwBuc7IHPttXRCO3cRyNhuZtrUh3iNDfpf0WI9b+pB7An9P/dbtX/1/7gy/3/n0v//4bs
wlA8a5EC+uribX56Zyrv6EoEBkCJliA2KQ6dApBLdRCLnDRyHZ4VOIobAo+c2Xwi+SdtX27smX1K
DwAwgO6TZwiRv7PzK+UVeR5RWi/Sa9cKRzGch94KxGfFcfHU1vfQOdl05nNEVhExxdwR0TAxqC6t
kMYyXjaOFK1xeX3ZMOB1GcfLJT4BxVdc+LccLxuCHkPmNWfOwyBRITdejwB00dz38N2987CY4q78
rCgIGVT03dk1ZoHXJFwGjnjOssVpPgqKpKQhZzDbGNNA+ImAS3gcQSoNCmRDTIwnrhLP3aye6Zhq
QZfiysvwEbPAbj9GUxt6Hks53UJWhSImVQvIdTvFEiKEEuabY6LBebKhe2LoYjDKKYHA8+P5ak6l
MEeaOwt5RGUwKJFC4Y6oVo53NFrOVvFouqYGPQW+KuNgkdcgxUHiSuiDwjGQNtQTz/MupLGL8lFi
3KINBafTfKCDXnGg8I5dhKmEJCqDrBmNeNBTfoB/95AlLd4tw6nLgHJ+cO64ecihwL+14rqB4q6D
Qo+RTcx6jPGjCMjhbHkXEJZOXfT/HirR/Q/K1P0hK/sQBFTsd/C3WOJhPIk3FVmlZZRvCOX9+YqK
rBzlYeXBv7USLddZiSxYFBXLAkVhkcnsMX3EheN6AS4cZerlw+MQVLwu+BHB6nsLZ+IvRnH2CctR
Ha6XlaUgUFT0FfrqeUket3xaUZwEDz8ES2X/B2mtYmQongs/hMnfmhtDTjGaHb89o445jNWlfMu4
UyYeSiclH52M5GD38S8M5Yc4lEp3K6W7WCiC4t20NDIKhbWAMbOoHMbJwlxrMVGYey0aLOTuDtpZ
AQVfqNAicEa+N/Wzov66sGIB4OlybZ2cblgqYnryaaUQYDytHP5r0+KkNfZx5/jyEig3HdKMyBn7
aKSbQqdMHqBIy7qz8w/ZBqPBpvKDn/r340MnXB+CPwq8Izy83EndFR7xhkOvQgbLM5B+ll/Z8fAS
9aZR8pgfVhGFqWidhRsR3nqEd19R+xCvp22oDbfRigc6pEb2prosdB/cGKURPkzAn3IvEIR7gE6O
14C/dKDK59UUfZyUydxaGpVc+PRAzlV4EFe0kaHA/2JTrYsyXYyIC7VgxdAe11C5wSxidnG48Lo4
309cRsTOIfMQLLhoNJ2FY62x26h4YphRXzBKzIx8teBxUzHauhQMAM+H5DDkDbOhC/EuIrEOaqFD
pPhzPBqn996g9Wos8TQAcMqoiKjcCg9sCyy2NUUBdbh0MTA69eGJuOibKuUpxIC7RJPYWjYbUzYe
TDeREmUZKPbNaklu1DBgfePs5cXFjfny/F3jL2o9JVaZMX4+Gy86G7pl2w0TSVexUyLxlzbwJBNn
NUsoz2d2iqgCYpUI1dPQ/v7ou3j3O+32D5o+bH6n/wnfbm//8N0Q3oZ68++QosE/ngTZ5CK/CCNH
6saTHhiaTiWMbBFykGwRSyjFE47YLWxN+DwcSMkyjIMkJodExNuvYNTjYLoKV3GBSyZ/nagdizN3
VHSinS7No7oFxzmAvyplkdBdRD0qrqMazJbRM8PZz5wGdLJub1hchYxzPAxiyjZhqpYRNHRqX0vO
OL4NLVDKky7PYV24NNEALQGLEA2LivX9oYFrwsCtEH/Dtmk0kNMxGsgtGQ0k6PAH8e9jjsNPLNUq
zqRQFzgjugR7jVFGEy6LTme0z4/DvlPfaoNsuAG1xSZzEs79BI+N4lTMMegj2rU2RC2pDT5WlpmF
vGF9xKb4QIRzhlIXJoj2Gd5uKjHicZViGexaqvFAwbNRypmq/ih+e8XxKlus5xuj7CuJ7FE2YC5O
IvYAWzTx/FGYgVAZOtdO8OBVr1GOlXtEVd02ss+NoV4Xn0X0U+Tm90bJQxca/dnS3l8X810KgN6u
ADXxi74004DyRWudtBYarHxG2DAhtaHLecUBAEGDgOWt5ks8e3cTLRty6iapCB+kkXyhQAKBfIAt
hwnJOiR1Xwxok8NZBAcs6hqNasYtTXPTjwzAFOAeFk72MevwsOghQG6lUw1vgw18oJqOlJp2Pm7r
Fj7cvh9yNM6slEASvBGH3yjXcFuMernStN2SE1xCFPbXQX7s0q9G7rWNDx5aVnq0W8P78knIBlY6
r+Q2rX2YzRJ3L3OwIvmQBdFJoAzHJ64Qj2xpp8FAKBwHzhyFhZNmMAccfgVuJitxe9S1ym7wcFHo
m9CpUwPi8mrbsuLEmQyPik4Ti5hLn4hhivwJyEp3jboDgZwM5EYlRdzM6wHsbeSBjMRMHW0hW2jb
hW5BA3eUX78YiYu+t3ItBMFaP3gFCEodwnPpxmrJmosHEHzznhEibARuhpcwxZpVhBTVxCiESKo8
K6Puxp6k+p1l5N+XpY+8QVvpFRukYqLB3sbK0Q84ifwYxbm2dibYWvZcHRqXLYyt+zT+5T0p8HHQ
xNGWfuBdECqEvpr0v7iVKHw42gjLja0Ul8uXOx7bfoSns3/D+C/WoDvoVuK/wKcv5z8/z/nPxcLP
bnncBxH5/0gPWJCi4j3dRbh4nKPQSMz0HcgEeF8B/YDMHLrutUTnWshuyrdDXBKZ8JjoRAr18uSF
Ed8FrNwUEiaYLpxZ/d0SEMKBm3D9/HCp1gNI/SWS15EzFklCQkiTQaTZ2Xl39s3N1fEbIDpsnmIN
sojHwvWzNg89P/dnjG9Edt3lqlFhY5Aph4XnRO5dY1goIqRFrYFHATOk+f501kIYy4Sw4h6o8RYL
w/8RXahGS+fFYtVIFQJQRxs9GOGMTYIIJmx3FaPR5K5y9voNlLsPXN8kd2l3Id7eQ1OIWBljQB8s
c3r1Vpl4ojJEisxBjBorUAEf3PuRMgaBMYJKhCNxusSCFYCYM0vvqu4UALEXLpO93zLevX6zB0Ly
3v10Fq1Ird+8x98tT8CBtMQtl7fZcE2HWzIgeUZWFLNP2BIsMBLqMvDwXpPn2w0KpOJFwR6nn1qd
gxSwkm9y1vqS4RhMeRizII41FGJW41fzenR+ffLVlQgwQ3HIckyQhpqHgSXdA3GUHGKxsYd4u/cB
uvlxb+I19DqtSuU+OGoooHMTT2gJykHPMAbkuzB5ha7paq6xVnQpwaQ4Hqw/Gw1NevolAhgibucj
xi+1rm8zk9wCEMSV1NQ4jHwnKM4ab59lscHTe1PHMzyKjcL7ABE8mAYJ0acoDSjFDlzRnxCbmJD3
QuW0hRQJdV6ZQiuz0M+WGJ4AG3S0WzYnNdCzQzGkO3bv9qgzrCq6nDE5/9WVFyAh9vrtds29fRih
8ifUCj1/jjY8BxSPD2HYZoYM6AmwbMjQYMMvlLYu3zKCyQ+mUzqGL/cIOZ8C159mxc4M2uXOFDsy
aAYFXYxsBNR4Tr4pGobC07OLzen51E2CKccdkQUq5NZjSdlC73jcUAhXnGcV91L4+CamsxpDqYng
/Cvl8vqSb8PF7IORfDr6HKXQVK6hMr6dSIiaRSd4eX5xLb5TqZBLIY1jvOBzG7nHfFQsJW6OKy36
Y6e1QPHLy+vry8uGTCQ4V02kLJEgXX8R2jOubk/UZYh1NmJlLF90knrBgyWoo6IE10k4onP0yG5M
cQvhTxQJfp1kSessZbKazYQ3pQZggN+oNULjvA/BAmQk36spJHLcx48L1wZZEfAaP0bRCKj5LMTI
PGSon+WfODHiw4MTeSMKzGk3LLNd3/o88IKs6wtoO2svnmPcuazBzV2HpkD4dGKkEqU+8/UE38u7
TQaG5Q7zx7QXsTfrZB/DVYJjgLzkKAiXTeBG4fIuXPhZNcXKC3Cq63awwAjL8nzxF2eVAE1OYBiV
mjnD9+EjkL8SuDa3wJWM7sIEFcGNyE2iWVYX4C38mq9g7YZQlx+7znJDf/+4gqwUQHOUPABDkXeL
6cUI1/woXFCdeSLSBtxkyoOpRQMgf9m4wh8AuFDBKoaNfuYspisMhdrASeErc/lyaeyhtrG2Sl5t
Ul7+YBCFoqNmKQmJFqcQt1tJqmsAp4tGTkZUQN8BzdsElAi/TUKOYfs5w0/Pd7kYMtEwslUc7cV3
QEL30uQ9TEY8IwpTAENNZs7VKOwEjQbfUZmoHwAnPgJxaXyg2zIfG98tVNYl+o9G7gBJUKH03CTd
KCaBP/M0OXBT3VbzArcZVLRwRtwK6Sk7FiB2c+OhAG9D5SBZqQGyIO4lxRxe0LCVgp8r1iywBJEq
OVNByE7v2ywW8FwXAMyD79WbqRSIu6SaAMDFmhAo9HI16PcEasqZxVyz4pM2/Sfcfk2PTJnNzCqp
u+K6hlwn5snpmzcanpB8a1lmHJqDRvlYAGW9Ys4kTmqzrs1vL5b+4pQBaMIWxtKgrdyemO7IBRwc
LYdbywAlwTLUoDu6DwNvtKwU+Bqg+Ti/CeEvOlmtNMTFDKpiNQsX0+GTVRTbXaHEVynzCv2ZyI2l
CScY92vTqLkzwypQzW/xBvQr570PnaDYndsHAqSEn7IHMbb8PIb25rIa/VcYs/Xm5FL5VjhAJKOL
1XgWuMpv352YyvEquQsjXB0c2SlOfXsu/aglfOhCYTcM3wd+7hobaNxddtTDaAeMDH5tFPIU73g0
UovsBqx4JhXjRkMvvWy2iE9zvT2/ab09fn1+0jq5uPj6/KxlSZUIfYKZhO/9xSgT3/VCYFJ/cR9E
4eK28e3xNzdfXVyd3/y+MaQjtEjDfkuBNA0lG2mVfEj0ItNGmJd0J6owDGjofjJm4ZaLTEjItejT
IsSLQz6JwIm7FN8ALf2kvC80WjzRmAc3lUnjw8PH9Ye7j+sOmSC2aA6MfCBDfPbQAZHcw/PLsyd9
hUvjM7kKqOtW/BtUPYfXOH5rnH76cY7OFKa+QgCQQkOQU/oS3RXt0Ckp3t+gs3Cyeyh3loubQUwi
olYbIUJEAdcaxxO8XJx2ohDgvkzGhNlV4whRVDTi+Ugmqhf9aW+oIWRaVpPJnqDls145eChWsb3j
rvvpX2Ll0z8rM/XTj+RDj1R2/qxRH+GxfNq1vTVGaiYc0gWfybS6tDO1C16xach55VNcISdme7Ho
T9nzlYQWgh80yZJcGDL4y0jL473T7mXkCxBwflPcFGkz37oaMx0eUAKQtIAYaI3L16Ors3enZ1do
rbFcNYgruW20WkA0xyExrvDCAxTrCwav49c34j0biC69U5DfoVEKYHFvk/CWUyJDOT2/vnxz/Hs7
Qx6QwXeLIToNBXp5eXw6enVqZ9fCgRWhw+1FCGhWuk+E3mZHEy+2q1kN6KT74NmbLm5tY00I4Six
4lJwp+iWtv5UN9PAmlP4pa3F6s+HLtVD3BPjNrHgUm0AvSUhX83oKG/hgiJJK+icTzCR4cOisFFS
KDfUFuTOsFFuUVhMUqahj/rUKFxNWUea6tDTndUs3gh+JJsprQ27nd8z8I81JvMibJiVQBp/NThP
xfTR8yXyUuJZtGxFG9hUXezaWi5DLof1MBwMpa3Xczx5/voQrUolRutmjjc9DU9XaXZ8m67UZTib
oQlWnHvjl1Hxlza3Vnc+KGpAt4gjPjPQ+I95ff76+ubiEltn4YVAnyeeXLy7qTuxTNFfCCY5ra2G
kM0LaJInPSZ3oZvZ1YizCjn2ByZTZAh4KA2/OMpfKW/8RMJMIoFC/SZ08DBJcQDUmhWiYoDVgWXL
oEg/2cARrfdmvr/UTKuvbylbGuZG/6U0rgcnyL0gdmo9L0rkOuUf1ksQc2rcDYNIPcdwCL6GJTZu
AEWDkNro0tXIv2lI6afC/qaYXN1R5QUkSwbyOqrNXydpyk0JErkNHnK+Da2U2Kw0ZnEN9nubE0mm
FK6VsjBkpWk52smmP0/hugpg34ggn48YVMX7ANdOTbVfDAK+/Hz5+fLz5efLz5efX/z/ioZYNQAY
AQA=
PG_FILES
}
prepare(){
    check_plus
    local mode node gid renderer
    docker image inspect "$base" >/dev/null || fail "Image locale requise $base"
    mode=$(docker container inspect -f '{{range .Config.Env}}{{println .}}{{end}}' "$app" | sed -n 's/^PG_RENDER=//p')
    [[ $mode == intel || $mode == cpu ]] || fail 'Rendu inconnu, choisir intel ou cpu dans le modèle.'
    local opts=(--rm --init --network none --read-only --memory=2g --cpus=2 --pids-limit=192
        --cap-drop=ALL --security-opt=no-new-privileges
        --tmpfs /tmp:rw,nosuid,nodev,size=256m,mode=1777
        --tmpfs /data:rw,nosuid,nodev,size=64m,mode=1777)
    if [[ $mode == intel ]]; then
        node=/dev/dri/renderD128
        [[ -c $node && $(cat /sys/class/drm/renderD128/device/vendor) == 0x8086 ]] ||
            fail 'GPU Intel renderD128 absent.'
        gid=$(stat -c %g "$node")
        opts+=(--device "$node:$node:rw" --group-add "$gid")
    fi
    if docker image inspect "$next" >/dev/null 2>&1; then
        [[ $(docker image inspect -f '{{index .Config.Labels "org.portall.owner"}}' "$next") == salon-02 ]] ||
            fail "Étiquette déjà utilisée par une autre image $next"
    fi
    tmp=$(mktemp -d "$folder/.build-salon.XXXXXXXX")
    trap 'rm -rf -- "$tmp"' EXIT
    unpack
    echo 'Construction locale sans téléchargement de cœurs'
    docker build --network=none --pull=false -t "$next" "$tmp"
    echo 'Contrôle des 20 modules et des menus sans montage de tes données'
    docker run "${opts[@]}" --entrypoint python3 "$next" -B probe.py | tee "$tmp/probe.log"
    [[ $(grep -c '^OK pad/' "$tmp/probe.log") == 20 ]] || fail 'Catalogue incomplet.'
    docker run "${opts[@]}" --entrypoint python3 "$next" -B -m unittest test_salon
    echo 'Test du jeu Comète sur deux écrans simulés'
    if ! docker run "${opts[@]}" -e PG_RENDER="$mode" "$next" --check >"$tmp/check.log" 2>&1; then
        tail -65 "$tmp/check.log"
        fail 'Échec du test. Conserver le catalogue actuel.'
    fi
    grep -E '^OK •|^Autotest|^DRM OK|\[GL\]: Vendor:' "$tmp/check.log" || true
    grep -Fq 'Autotest catalogue 2 OK' "$tmp/check.log" || fail 'Test incomplet.'
    if [[ $mode == intel ]]; then
        renderer=$(grep -F '[GL]: Vendor:' "$tmp/check.log" | tail -1)
        [[ $renderer =~ Renderer:.*[Ii]ntel && $(grep -c '^DRM OK' "$tmp/check.log") == 2 ]] ||
            fail 'Rendu Intel non confirmé.'
    fi
    echo 'Catalogue 2 prêt. PortallGames-Plus reste sur son image actuelle.'
    echo "Dans Unraid, modifier le référentiel de $app en $next et appliquer."
}
case ${1:-bilan} in
    bilan) inventory ;;
    nettoyer) retire ;;
    preparer) prepare ;;
    *) fail 'Choisir bilan, nettoyer ou preparer.' ;;
esac
