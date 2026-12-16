#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
src=$(realpath "$1")
sha256sum_file=$PWD/gil.sha256
(cd "$src" && sha256sum -c "$sha256sum_file")
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
repo=$PWD
out=$PWD/out
mkdir -p "$out"
cd "$dir"
curl -fsSL https://deb.debian.org/debian/pool/main/libr/libretro-nestopia/libretro-nestopia_1.53.0+20250119.git5b56b6b-1_amd64.deb -o "$dir/core.deb"
echo "ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4  $dir/core.deb" | sha256sum -c -
dpkg-deb -x "$dir/core.deb" "$dir"
curl -fsSL https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.37.0-6+b9_amd64.deb -o pkg.deb
echo '598a3fd92bdafc34cd81196b2952ad36e910e47a4ecf162f8ce5e8e262598e53  pkg.deb' | sha256sum -c -
dpkg-deb -x pkg.deb k
curl -fsSL https://deb.debian.org/debian/pool/main/l/linux-signed-amd64/linux-image-6.12.117+deb13-amd64_6.12.117-1_amd64.deb -o pkg.deb
echo 'ca712d36790184f6ac125ce2b20ea4e2202ae6bb7817b7de268f1f0115ccda73  pkg.deb' | sha256sum -c -
dpkg-deb -x pkg.deb k
rm -f pkg.deb
curl -fsSL https://deb.debian.org/debian/pool/main/r/retroarch/retroarch_1.20.0+dfsg-2+b1_amd64.deb -o ra.deb
echo '84462a71f6a3d05bace89e943d2c1c3b879156f3e8d08ad005037ed3083c5825  ra.deb' | sha256sum -c -
dpkg-deb -x ra.deb ra
mkdir -p root/{bin,dev,sys,proc,tmp,opt/roms/nes,usr/lib/libretro,usr/share/fonts/dejavu,lib64}
cp k/usr/bin/busybox root/bin/
ln -sf busybox root/bin/sh
cp "$repo"/../nes/Comete.nes root/opt/roms/nes/
cp usr/lib/*/libretro/nestopia_libretro.so root/usr/lib/libretro/
cp /usr/share/fonts/truetype/dejavu/DejaVuSans.ttf root/usr/share/fonts/dejavu/
ln -sf dejavu/DejaVuSans.ttf root/usr/share/fonts/launcher.ttf
sed -e 's/fceumm_libretro/nestopia_libretro/g' -e '/#define HAS_KEY/a\    if (HAS_KEY(KEY_ENTER)) return DEV_PAD;' -e '/switch (code) {/a\    case KEY_DOWN:return BTN_DOWN_MASK; case KEY_UP:return BTN_UP_MASK; case KEY_ENTER:return BTN_A_MASK; case KEY_ESC:return BTN_B_MASK;' "$src"/launcher/launcher.c >launcher.c
gcc -O2 -DSCREEN_WIDTH=1024 -DSCREEN_HEIGHT=600 -I"$src/launcher" launcher.c "$src/launcher/gfx_accel.c" $(pkg-config --cflags --libs SDL2_ttf SDL2_image sdl2 libdrm freetype2 zlib) -lpthread -lm -o pg
cp pg root/bin/
mkdir -p root/usr/bin root/root
cp "$repo"/game.sh root/usr/bin/retroarch
chmod +x root/usr/bin/retroarch
cp "$repo"/retroarch.cfg root/
cp ra/usr/bin/retroarch root/bin/ra
gcc -O2 -shared -fPIC -DSCREEN_WIDTH=1024 -DSCREEN_HEIGHT=600 -I. -I"$src/launcher" "$repo/console.c" "$src/launcher/gfx_accel.c" $(pkg-config --cflags --libs SDL2_ttf SDL2_image sdl2 libdrm freetype2 zlib) -lpthread -lm -ldl -o root/console.so
ldd root/bin/ra >libs
if grep "not found" libs; then exit 1; fi
cat libs | awk '/=> \//{print $3}' | sort -u | xargs cp -L -t root/usr/lib/

ldd pg root/usr/lib/libretro/*.so |awk '/=> \//{print $3}'|sort -u|xargs cp -L -t root/usr/lib/
cp -L /lib64/ld-linux-x86-64.so.2 root/lib64/
for m in drm drm_kms_helper drm_shmem_helper virtio_dma_buf virtio-gpu ttm drm_ttm_helper drm_vram_helper bochs evdev;do xzcat $(find k/usr/lib/modules -name "$m.ko.xz") >root/$m.ko;done
cat >root/init <<'INIT'
#!/bin/sh
/bin/busybox --install -s /bin
mount -t devtmpfs devtmpfs /dev
mount -t sysfs sysfs /sys
mount -t proc proc /proc
for m in drm drm_kms_helper drm_shmem_helper virtio_dma_buf virtio-gpu ttm drm_ttm_helper drm_vram_helper bochs evdev; do insmod /$m.ko; done
export RETROOPI_CONNECTOR=Virtual-1 HOME=/tmp
sleep 1
/bin/pg
poweroff -f
INIT
chmod +x root/init
(cd root; find . | cpio -o -H newc --owner=0:0 |gzip -1 >../ram.gz)
cp k/boot/vmlinuz* "$out/linux"
mv ram.gz "$out/initrd.gz"
