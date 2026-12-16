#!/bin/bash
set -eu
cd "$(dirname "$0")"
src=$(realpath "$1")
test "$(git -C "$src" rev-parse HEAD)" = 32688c5bb34904707c28fc1f9ad1559b01d4753d
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
mkdir -p "$dir/roms/nes"
cp ../nes/Comete.nes "$dir/roms/nes/"
curl -fsSL https://deb.debian.org/debian/pool/main/libr/libretro-nestopia/libretro-nestopia_1.53.0+20250119.git5b56b6b-1_amd64.deb -o "$dir/core.deb"
echo "ce1c9c85bc3c46c8547ece3bb988c53059e72ab3458bbecfaa87474070987fd4  $dir/core.deb" | sha256sum -c -
dpkg-deb -x "$dir/core.deb" "$dir"
ln -s usr/lib/x86_64-linux-gnu/libretro/nestopia_libretro.so "$dir/"
cp preview.c "$dir/"
sed -e 's@/usr/lib/libretro@.@g' -e 's@fceumm_libretro@nestopia_libretro@g' -e 's|/opt/roms|./roms|g' -e 's|/usr/share/fonts/launcher.ttf|/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf|' -e 's|fonts/dejavu/|fonts/truetype/dejavu/|' "$src/launcher/launcher.c" > "$dir/launcher.c"
build() {
 gcc -O2 -DSCREEN_WIDTH=1024 -DSCREEN_HEIGHT=600 -I"$src/launcher" "$1" "$src/launcher/gfx_accel.c" $(pkg-config --cflags --libs SDL2_ttf SDL2_image sdl2 libdrm freetype2 zlib) -lpthread -lm -o "$2"
}
build "$src/launcher/launcher.c" "$dir/launcher"
file "$dir/launcher"
build "$dir/preview.c" "$dir/test"
(cd "$dir" && ./test)
cp "$dir/preview.png" .
