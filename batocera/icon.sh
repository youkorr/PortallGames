#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
vm=Portall-Batocera
dir=/boot/config/plugins/dynamix.vm.manager/templates/images
[[ -d /boot/config && -f /etc/unraid-version ]] || { echo "Unraid requis"; exit 1; }
echo '7e768dcdb0197c586b086c498a74215553970e864e5d081f15dbd7e2e760ff21  portallgames.png' | sha256sum -c -
mkdir -p "$dir"
if [[ -f "$dir/portallgames.png" ]] && [[ $(sha256sum "$dir/portallgames.png" | cut -d" " -f1) == bbbab9fc8e83a1c5d7b698db4694c7e3161a5de632b4a0b0cce085aee3dde329 ]]; then
  cp -n "$dir/portallgames.png" "$dir/portallgames.png.old"
  cp portallgames.png "$dir/portallgames.png"
fi
if [[ -e "$dir/portallgames.png" ]]; then
  cmp -s portallgames.png "$dir/portallgames.png" || { echo "Icône personnalisée conservée"; exit 1; }
else
  cp portallgames.png "$dir/portallgames.png"
fi
[[ ${1:-} == --copy-only ]] && exit 0
apply_icon(){
  local scope=$1 xml
  shift
  xml=$(virsh dumpxml "$vm" "$@") || return 1
  if grep -q 'vmtemplate' <<<"$xml"; then
    echo "$scope : métadonnées existantes conservées"
    return 0
  fi
  virsh metadata "$vm" --uri http://unraid --key vmtemplate --set '<vmtemplate name="Linux" icon="portallgames.png" os="linux"/>' "$scope"
}
apply_icon --config --inactive
id=$(virsh domid "$vm" 2>/dev/null || true)
if [[ $id =~ ^[0-9]+$ ]]; then apply_icon --live; fi
virsh dumpxml "$vm" --inactive | grep vmtemplate
