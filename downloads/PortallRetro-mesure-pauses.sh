#!/bin/bash
# PortallRetro • compte les pauses d'image d'une partie en cours. Lecture seule : rien n'est modifié.
# bash PortallRetro-mesure-pauses.sh ADRESSE_IP_DU_P4 [secondes]
ip=${1:-}; duree=${2:-60}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ && $duree =~ ^[0-9]+$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [secondes]"; exit 1; }
P=$(docker inspect -f '{{.State.Pid}}' PortallRetro) || exit 1
[[ $P -gt 0 ]] || { echo 'Conteneur PortallRetro arrêté.'; exit 1; }
echo "Joue normalement : mesure de $duree secondes..."
nsenter -t "$P" -n bash -c 'e=$((SECONDS+$2)); while [ $SECONDS -lt $e ]; do echo "T $(date +%s%3N)"; ss -tinOH state established dst "$1"; sleep .04; done' mesure "$ip" "$duree" | awk '
function g(k){return match(L,"[ \t]" k ":[0-9.]+")?substr(L,RSTART+length(k)+2,RLENGTH-length(k)-2)+0:0}
function fin(d,w){d=t-a;if(d>=200&&p){n++;if(qn*2>sn)w="Tower occupe";else if(un*4>sn)w="Tab5 ne lit plus, ou Wi-Fi Tower vers Tab5";else if(z>=d*.6)w="reponse du Tab5 en retard ou perdue";else w="image non confirmee par le Tab5";C[w]++;Z+=d
if(n<=15)printf "  a %4.1f s : %4d ms, %s [recu %d, muet %d ms, desordre %d, lu %d/%d, bloque %d/%d]\n",(a-s)/1000,d,w,r-r9,z,o-o9,qn,sn,un,sn}p=0}
function un1(q,b,v){L=X;X="";m=0;if(L=="")return;split(L,F);q=F[1];b=g("bytes_sent");r=g("bytes_received");o=g("rcv_ooopack");if(r!=rl){rl=r;rt=t}
if(!s){s=t;o0=o;b0=b;f0=g("bytes_retrans")}else if(t>tl){v=(b-bl)/(t-tl);if(v<600){if(!p){p=1;a=tl;r9=rp;o9=op;qn=un=sn=z=0}sn++;qn+=(q>0);un+=(g("notsent")>0||g("unacked")>12);if(t-(rt>a?rt:a)>z)z=t-(rt>a?rt:a)}else if(p)fin()}
tl=t;bl=b;rp=r;op=o;fz=g("bytes_retrans")}
$1=="T"{un1();t=$2;next}
{L=$0;q=g("bytes_sent");if(q>m){m=q;X=$0}}
END{un1();if(!s){print "aucune connexion avec cet appareil : lance un jeu puis recommence";exit} fin();printf "%d pauses d image, %.1f s en tout\n",n,Z/1000;for(w in C)printf "  %s : %d\n",w,C[w]
printf "envoi %.1f Mbit/s, renvoye %d octets ; paquets du Tab5 arrives en desordre : %d\n",(bl-b0)*8/1000/(tl-s),fz-f0,o-o0}'
