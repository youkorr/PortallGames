#!/bin/bash
# PortallRetro • trouve pourquoi l'image s'arrête pendant une partie : Wi-Fi coupé, réponse perdue ou application
# bloquée. Lecture seule, sans PIN : rien n'est modifié.
# bash PortallRetro-cause-pauses.sh ADRESSE_IP_DU_P4 [secondes]
export LC_ALL=C
ip=${1:-}; duree=${2:-300}
[[ $ip =~ ^[0-9]+(\.[0-9]+){3}$ && $duree =~ ^[0-9]+$ ]] || { echo "bash $0 ADRESSE_IP_DU_P4 [secondes]"; exit 1; }
P=$(docker inspect -f '{{.State.Pid}}' PortallRetro) || exit 1
[[ $P -gt 0 ]] || { echo 'Conteneur PortallRetro arrêté.'; exit 1; }
W=$(mktemp -d /tmp/pg-cause.XXXXXX) || exit 1
debut=$(date +%s)
echo "Joue normalement pendant $duree secondes. Ne ferme pas cette fenêtre."
ping -n -D -i 0.1 -w "$duree" "$ip" > "$W/ping" 2>&1 &
nsenter -t "$P" -n bash -c 'e=$((SECONDS+$2)); while [ $SECONDS -lt $e ]; do echo "T $(date +%s%3N)"; ss -tinOH state established dst "$1"; sleep .04; done' mesure "$ip" "$duree" | awk '
function g(k){return match(L,"[ \t]" k ":[0-9.]+")?substr(L,RSTART+length(k)+2,RLENGTH-length(k)-2)+0:0}
function fin(){if(p&&tl-a>=200)printf "P %.0f %.0f %d %d %d\n",a,tl,o9n-o9,z,(un*4>sn||qn*2>sn);p=0}
function un1(q,b,v){L=X;X="";m=0;if(L==""){if(p)p=0;s=0;return}split(L,F);q=F[1];b=g("bytes_sent");r=g("bytes_received");o=g("rcv_ooopack");N++;if(r!=rl){rl=r;rt=t}
if(s&&b<bl){p=0;s=0}
if(!s){s=1;f0=g("bytes_retrans");o0=o}else if(t>tl){v=(b-bl)/(t-tl);if(v<300){if(!p){p=1;a=tl;o9=op;qn=un=sn=z=0}sn++;qn+=(q>0);un+=(g("notsent")>0||g("unacked")>12);o9n=o;x=t-(rt>a?rt:a);if(x>z)z=x}else if(p){o9n=o;tl=t;fin()}}
OO+=(o>op&&s2)?o-op:0;s2=1;tl=t;bl=b;op=o}
$1=="T"{if(t)un1();t=$2;T++;next}
{L=$0;q=g("bytes_sent");if(q>m){m=q;X=$0}}
END{un1();fin();printf "S %d %d %d\n",N,T,OO}' > "$W/image"
wait
awk '
FILENAME==ARGV[1]{if(/icmp_seq=/&&match($0,/time=[0-9.]+/)){rtt=substr($0,RSTART+5,RLENGTH-5)+0;x=substr($1,2)*1000;n++;e[n]=x-rtt;if(rtt>pire)pire=rtt}else if(/packets transmitted/)bilan=$0;next}
$1=="S"{vu=$2;tot=$3;des=$4;next}
{d=$3-$2;k=0;for(i=1;i<=n;i++)if(e[i]>=$2&&e[i]<=$3)k++;att=d/100;if(att<1)att=1
if($6)w="Tower n arrive pas a envoyer : Wi-Fi Tower vers P4";else if(k<att*.4)w="Wi-Fi du P4 coupe ou tres charge";else if($4>0)w="reponses du P4 perdues en route";else if($5>=d*.6)w="application du P4 muette, Wi-Fi vivant";else w="le P4 repond, mais aucune image ne passe"
c++;C[w]++;D+=d;s=int($2/1000);if(c<=40)printf "%d %4d ms  %s [ping %d/%d, desordre %d, muet %d ms]\n",s,d,w,k,att,$4,$5}
END{printf "Z %d pauses, %.1f s en tout\n",c,D/1000;for(w in C)printf "Z   %d fois : %s\n",C[w],w
printf "Z paquets du P4 en desordre : %d ; partie visible %d %% du temps\n",des,tot?vu*100/tot:0
printf "Z ping : %s ; le plus lent %.0f ms\n",bilan?bilan:"aucune reponse",pire}' "$W/ping" "$W/image" > "$W/tout"
echo; echo '--- Pauses (40 au plus)'
grep -v '^Z' "$W/tout" | while read -r s l; do printf '%(%H:%M:%S)T  %s\n' "$s" "$l"; done
echo '--- Total'; sed -n 's/^Z //p' "$W/tout"
echo '--- Journal de Tower'
docker logs -t --since "$debut" PortallRetro 2>&1 | sed -E 's/\b[0-9A-Fa-f]{8}\b/****/g' | awk '
{h=substr($1,12,8);$1=""}
/ En jeu /{v=$5+0;n++;f+=v;if(n==1||v<m){m=v;hm=h}for(i=6;i<=NF;i++)if($i=="Kio"){k+=$(i-1);break}next}
/Connexion|marrage|En attente|PG arr/{if(++c<=12)print h " UTC" substr($0,1,110)}
END{if(n)printf "%d releves en jeu : %.1f images/s en moyenne, minimum %.1f a %s UTC, %.0f Kio par image\n",n,f/n,m,hm,k/n;else print "aucun releve en jeu"}'
