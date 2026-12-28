set -eu
cd "$(dirname "$0")"
target=$(mktemp -d)
trap 'rm -rf -- "$target"' EXIT
cp ../{app,frames,ui,retro,smoke}.py ../../auto/connect.py ../../client/icon.png "$target/"
tar -xOf ../../downloads/PortallGames-1-preview1-Unraid.tgz one/Comete.nes > "$target/Comete.nes"
python3 -B prepare.py "$target"
export PYTHONPATH=$target
export PYTHONDONTWRITEBYTECODE=1
"$@"
