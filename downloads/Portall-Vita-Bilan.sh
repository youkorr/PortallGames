#!/bin/bash
# PortallGames • bilan PS Vita en lecture seule.
# Lit l'en-tête des fichiers .pkg, les dossiers installés par Vita3K, l'espace
# libre et les dernières lignes Vita du journal. Ne lit, n'affiche et ne copie
# aucune licence. Ne modifie rien. Quitter le jeu, laisser le conteneur démarré.
set -euo pipefail
box=${1:-PortallGames-Plus}
[ "$(docker inspect -f '{{.State.Running}}' "$box" 2>/dev/null)" = true ] ||
  { echo "Le conteneur $box n'est pas démarré : le démarrer puis relancer."; exit 1; }
echo "Image active : $(docker inspect -f '{{.Config.Image}}' "$box")"
echo "== Logiciel système Vita"
docker exec -u 99:100 "$box" python3 -Bu /opt/pg/bios.py bilan 2>&1 | grep -i 'vita' || echo "(aucune ligne Vita dans le bilan)"
echo "== Fichiers PKG"
docker exec -i -u 99:100 "$box" python3 -I - /roms /data <<'PY'
"""Read-only PS Vita PKG survey: header fields, installed folders and free space.

Never reads, prints or copies a license file. Only reports whether files of
known license names exist next to each PKG or in Vita3K.
"""
import os
import shutil
import struct
import sys
from pathlib import Path

CONTENT = {0x06: "PS1", 0x07: "PSP", 0x0E: "PSP mini", 0x0F: "PSP NeoGeo",
           0x15: "jeu ou application PS Vita", 0x16: "DLC PS Vita", 0x18: "PSM", 0x1F: "thème PS Vita"}
DRM = {0x1: "licence réseau requise", 0x2: "licence locale requise", 0x3: "sans licence (DRM-free)",
       0x4: "PSP", 0xD: "gratuit, licence possible", 0xE: "PSM"}
CATEGORY = {"gd": "jeu (installation de base)", "gp": "MISE À JOUR (nécessite le jeu de base)",
            "ac": "contenu additionnel", "gdc": "application", "gpc": "mise à jour d'application"}
LICENSE_NAMES = (".rif", ".zrif", "work.bin")


def sfo(data):
    if data[:4] != b"\0PSF":
        return {}
    keys, values, count = struct.unpack_from("<III", data, 8)
    out = {}
    for i in range(count):
        koff, fmt, length, _, doff = struct.unpack_from("<HHIII", data, 20 + 16 * i)
        key = data[keys + koff:].split(b"\0", 1)[0].decode("latin-1")
        raw = data[values + doff:values + doff + length]
        out[key] = struct.unpack("<I", raw[:4])[0] if fmt == 0x0404 else raw.rstrip(b"\0").decode("utf-8", "replace")
    return out


def survey(path):
    with path.open("rb") as f:
        head = f.read(0x100)
        if len(head) < 0x100 or head[:4] != b"\x7fPKG":
            return None, "en-tête PKG absent : ce n'est pas un fichier PKG"
        meta_offset, meta_count = struct.unpack_from(">II", head, 8)
        total, = struct.unpack_from(">Q", head, 0x18)
        content_id = head[0x30:0x30 + 36].split(b"\0", 1)[0].decode("ascii", "replace")
        f.seek(meta_offset)
        block = f.read(min(0x2000, max(0, total - meta_offset)))
        info = {"content_id": content_id, "total": total}
        pos = 0
        for _ in range(meta_count):
            if pos + 8 > len(block):
                break
            kind, size = struct.unpack_from(">II", block, pos)
            body = block[pos + 8:pos + 8 + size]
            if kind == 1 and len(body) >= 4:
                info["drm"] = struct.unpack(">I", body[:4])[0]
            elif kind == 2 and len(body) >= 4:
                info["content"] = struct.unpack(">I", body[:4])[0]
            elif kind == 14 and len(body) >= 8:
                info["sfo"] = struct.unpack(">II", body[:8])
            pos += 8 + size
        if "sfo" in info:
            off, size = info["sfo"]
            if 0 < size <= 0x10000:
                f.seek(off)
                info["param"] = sfo(f.read(size))
        return info, None


def installed(root, title):
    found = []
    for area, label in (("app", "jeu installé"), ("patch", "mise à jour installée"),
                        ("addcont", "DLC installé"), ("license/app", "dossier de licence installé")):
        for depth in ("", "*/", "*/*/"):
            for hit in root.glob(f"{depth}ux0/{area}/{title}"):
                found.append(f"{label} ({sum(1 for _ in hit.rglob('*'))} éléments)")
    return found


def main(roms, data):
    vita = data / "system/vita3k"
    pkgs = sorted(p for p in (roms / "psvita").rglob("*") if p.is_file() and p.suffix.lower() == ".pkg")
    if not pkgs:
        print("Aucun fichier .pkg sous", roms / "psvita")
    for n, pkg in enumerate(pkgs, 1):
        print(f"\n== PKG {n} • {pkg.relative_to(roms)} • {pkg.stat().st_size} octets")
        info, error = survey(pkg)
        if error:
            print("  ", error)
            continue
        param = info.get("param", {})
        title_id = param.get("TITLE_ID") or info["content_id"][7:16]
        print("   Identifiant :", info["content_id"], "• TITLE_ID", title_id)
        if param.get("TITLE"):
            print("   Titre :", param["TITLE"], "• version", param.get("APP_VER", "?"))
        print("   Contenu :", CONTENT.get(info.get("content"), f"inconnu ({info.get('content')})"))
        cat = param.get("CATEGORY")
        print("   Catégorie :", CATEGORY.get(cat, cat or "non indiquée"))
        drm = info.get("drm")
        print("   Protection :", DRM.get(drm, f"inconnue ({drm})"))
        if info["total"] != pkg.stat().st_size:
            print(f"   ATTENTION • taille annoncée {info['total']} octets, fichier {pkg.stat().st_size} : copie incomplète ?")
        near = [p.name for p in pkg.parent.iterdir() if p.is_file() and p.name.lower().endswith(LICENSE_NAMES)]
        print("   Fichier de licence à côté :", ", ".join(near) if near else "aucun (.rif, .zrif, work.bin)")
        for line in installed(vita, title_id) or ["rien d'installé pour ce TITLE_ID dans Vita3K"]:
            print("   Vita3K :", line)
    for label, path in (("/data", data), ("/tmp", Path("/tmp"))):
        usage = shutil.disk_usage(path)
        print(f"\nEspace libre {label} : {usage.free // 2**20} Mio sur {usage.total // 2**20} Mio")


if __name__ == "__main__":
    main(Path(sys.argv[1] if len(sys.argv) > 1 else "/roms"), Path(sys.argv[2] if len(sys.argv) > 2 else "/data"))
PY
echo
echo "== Dernières lignes Vita du journal (lignes de licence retirées)"
docker logs --tail 4000 "$box" 2>&1 |
  grep -iE 'vita|psvita|pkg|ensure_game|install' |
  grep -viE 'zrif|\.rif|work\.bin|licen|password|klicensee' |
  sed -E 's/PG_SCREEN=[A-Za-z0-9]{8}/PG_SCREEN=********/g' | tail -n 40
echo "== Fin du bilan • rien n'a été modifié"
