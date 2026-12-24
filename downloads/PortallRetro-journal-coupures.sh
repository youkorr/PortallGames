#!/bin/bash
# PortallRetro • pendant une partie, note sur la même horloge les pauses d'image et ce que le P4 dit de la clé
# Bluetooth, de la manette, du Wi-Fi et de l'alimentation. Lecture seule : rien n'est modifié.
# bash PortallRetro-journal-coupures.sh ADRESSE_IP_DU_P4 [secondes]
ip=${1:-}; duree=${2:-600}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ && $duree =~ ^[0-9]+$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [secondes]"; exit 1; }
P=$(docker inspect -f '{{.State.Pid}}' PortallRetro) && image=$(docker inspect -f '{{.Image}}' PortallRetro) || exit 1
[[ $P -gt 0 ]] || { echo 'Conteneur PortallRetro arrêté.'; exit 1; }
W=$(mktemp -d /tmp/pg-journal.XXXXXX) || exit 1
# seul ce sous-dossier est montré au conteneur, dont l'utilisateur n'est pas root : il doit pouvoir le lire
mkdir "$W/outil" || exit 1
curl -fsSL -o "$W/outil/papp_dev.py" https://raw.githubusercontent.com/youkorr/ESP32_P4_Launcher/da46a6325e8eb0ea3c1f3e81730e2180b8bf9d64/tools/papp_dev.py &&
  echo "ccca24a811b59e77df4f67c5db6fb2e1176c323970373a2ad9399e8727fc87eb  $W/outil/papp_dev.py" | sha256sum -c --status || { echo "Outil DevLink introuvable ou différent : rien n'est lancé."; exit 1; }
chmod 755 "$W/outil"; chmod 644 "$W/outil/papp_dev.py"
read -rsp 'PIN DevLink du P4 (rien ne s affiche) : ' PAPP_DEVLINK_TOKEN; echo; export PAPP_DEVLINK_TOKEN
D(){ docker run --rm --network host -e PAPP_DEVLINK_TOKEN -v "$W/outil:/w:ro" --entrypoint python3 "$image" -u /w/papp_dev.py --host "$ip" "$@" 2>&1; }
etat(){ tr -cd '[:print:]\n' | grep -E '"(launcher|reset_reason|uptime_ms)"' | tr -d ' "' | tr '\n' ' '; }
avant=$(D info)
grep -q '"launcher"' <<<"$avant" || { echo "Le P4 ne répond pas à DevLink : $(tail -n 1 <<<"$avant" | tr -cd '[:print:]' | cut -c1-160)"; exit 1; }
echo "Début : $(etat <<<"$avant")"
echo "Joue normalement pendant $duree secondes. Ne ferme pas cette fenêtre."
D log --seconds "$duree" | while IFS= read -r l; do
  t=${EPOCHREALTIME/[.,]/}; t=${t%???}
  case $l in
    *lx_bt_usb*gone*|*'dongle went away'*|*'restarted by itself'*) k='CLE      disparue de la prise USB, ou redémarrée';;
    *lx_bt_usb*'Bluetooth controller'*) k='CLE      reconnue';;
    *lx_bt_usb*'transfer'*|*lx_bt_usb*'did not come back'*|*lx_bt_usb*'no reply'*) k='CLE      erreur d échange USB';;
    *ENUM:*|*HUB:*|*USBH:*|*'root port'*) k='USB      erreur ou remise à zéro de la prise';;
    *lx_bt_pad*'disconnected (reason'*) k="MANETTE  perdue ($(grep -oE 'reason [0-9a-fx]+' <<<"$l"))";;
    *lx_bt_pad*'connected:'*|*lx_bt_pad*'HID over GATT ready'*) k='MANETTE  connectée';;
    *lx_net*'disconnected, reason'*) k="WIFI     perdu ($(grep -oE 'reason [0-9]+, rssi -?[0-9]+' <<<"$l"))";;
    *lx_net*'joined'*) k='WIFI     retrouvé';;
    *bsp_power*battery*) k='COURANT  la détection de batterie a changé';;
    error:*) k='P4       DevLink coupé';;
    *) continue;;
  esac
  echo "$t $k"
done > "$W/tab5" &
nsenter -t "$P" -n bash -c 'e=$((SECONDS+$2)); while [ $SECONDS -lt $e ]; do echo "T $(date +%s%3N)"; ss -tinOH state established dst "$1"; sleep .04; done' mesure "$ip" "$duree" | awk '
function g(k){return match(L,"[ \t]" k ":[0-9.]+")?substr(L,RSTART+length(k)+2,RLENGTH-length(k)-2)+0:0}
function fin(d,w){d=t-a;if(d>=200&&p){if(qn*2>sn)w="Tower occupe";else if(un*4>sn)w="le P4 ne lit plus, ou Wi-Fi Tower vers P4";else if(z>=d*.6)w="reponse du P4 en retard ou perdue";else w="image non confirmee par le P4"
printf "%.0f PAUSE    %d ms, %s\n",a,d,w}p=0}
function un1(q,b,v){L=X;X="";m=0;if(L=="")return;split(L,F);q=F[1];b=g("bytes_sent");r=g("bytes_received");if(r!=rl){rl=r;rt=t}
if(b<bl){s=0;p=0}
if(!s)s=t;else if(t>tl){v=(b-bl)/(t-tl);if(v<600){if(!p){p=1;a=tl;qn=un=sn=z=0}sn++;qn+=(q>0);un+=(g("notsent")>0||g("unacked")>12);if(t-(rt>a?rt:a)>z)z=t-(rt>a?rt:a)}else if(p)fin()}
tl=t;bl=b;vu=1}
$1=="T"{un1();t=$2;next}
{L=$0;q=g("bytes_sent");if(q>m){m=q;X=$0}}
END{un1();fin();if(!vu)printf "%.0f PAUSE    aucune partie en cours : mesure impossible\n",t}' > "$W/pauses"
wait
echo; echo '--- Chronologie (80 lignes au plus)'
sort -n "$W/tab5" "$W/pauses" > "$W/tout"
head -n 80 "$W/tout" | while read -r t k; do printf '%(%H:%M:%S)T.%03d  %s\n' "$((t/1000))" "$((t%1000))" "$k"; done
n(){ grep -cE "$1" "$W/tout"; }
echo '--- Total'
echo "pauses d'image : $(n 'PAUSE +[0-9]+ ms') • clé disparue : $(n 'CLE +disparue') • erreurs USB : $(n 'CLE +erreur|USB ') • manette perdue : $(n 'MANETTE +perdue') • Wi-Fi perdu : $(n 'WIFI +perdu')"
echo "Fin : $(D info | etat)"
unset PAPP_DEVLINK_TOKEN
