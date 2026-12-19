"""Resolve user-owned Xbox and Saturn BIOS files. Also usable on an existing Catalogue 4."""
import hashlib
import os
from pathlib import Path
import re
import subprocess
import sys

# Reference identifiers from libretro-super/dist/info/{xemu,mednafen_saturn}_libretro.info.
# These identify revisions. They do not authenticate files from unknown sources.
SPECS = {
    'xbox': (
        ('mcpx_1.0.bin', (512,), 'd49c52a4102f6df7bcf8d0617ac475ed', 'mcpx'),
        ('Complex_4627v1.03.bin', (262144,524288,1048576), None, 'xboxbios'),
    ),
    'saturn': (
        ('mpr-17933.bin', (524288,), '3240872c70984b6cbfda1586cab68dbe', 'US/EU'),
        ('sega_101.bin', (524288,), '85ec9ca47d8f6807718151cbcca8b964', 'JP'),
    ),
}


def key(name):
    # Windows can hide the existing suffix when a file is renamed.
    return re.sub(r'[ ._-]', '', re.sub(r'(\.bin)+$', '', name.lower()))


def entries(folder):
    if folder.is_symlink() or not folder.is_dir():
        return []
    try:
        return [p for p in folder.iterdir() if not p.name.startswith('.') and not p.is_symlink()]
    except OSError as err:
        print('PG BIOS • dossier illisible', repr(str(folder)), err.strerror)
        return []


def sources(platform, roms, system, verbose):
    """Look in BIOS folders and the platform folder. Never recurse through games."""
    names = {'xbox','xemu','microsoftxbox'} if platform=='xbox' else {'saturn','mednafensaturn','segasaturn'}
    roots = [system]
    if roms is not None:
        roots.extend(p for p in entries(roms) if key(p.name) in names | {'bios'} and p.is_dir())
    for root in roots:
        inside = entries(root)
        folders = [p for p in inside if key(p.name) in names | {'bios'} and p.is_dir()]
        for folder in folders:
            for child in entries(folder):
                if child.is_dir():
                    inside.extend(entries(child))
                else:
                    inside.append(child)
        for item in inside:
            if not item.is_file():
                continue
            if item.suffix.lower() in ('.bin', '.rom', '.bios'):
                yield item
            if verbose and key(item.parent.name) in names and item.suffix.lower() in ('.zip','.7z','.rar'):
                print('PG BIOS • archive non extraite', repr(str(item)))


def identify(path, sizes, digest):
    if not path.is_file() or not os.access(path, os.R_OK):
        return 'fichier illisible'
    size = path.stat().st_size
    if size not in sizes:
        return f'taille incorrecte ({size} octets, attendu {" ou ".join(map(str,sizes))})'
    if digest:
        with path.open('rb') as f:
            data = f.read(size+1)
        if hashlib.md5(data, usedforsecurity=False).hexdigest() != digest:
            return 'empreinte différente de la référence Libretro'
    return None


def ensure_bios(platform, data, roms, reference=None, *, write=True, verbose=False):
    """Only add missing links. Keep existing files, saves, EEPROM and HDD untouched."""
    system = data/'system'
    target = system/'xemu' if platform == 'xbox' else system
    if system.is_symlink() or target.is_symlink():
        raise OSError('Dossier système redirigé, opération refusée')
    if write:
        target.mkdir(parents=True, exist_ok=True)
    found = list(sources(platform, roms, system, verbose))
    if reference is not None:
        found.extend(sources(platform, None, reference/'system', False))
    if verbose:
        # Do not list the names of game tracks stored in /roms/saturn.
        files = [str(p) for p in found if p.is_relative_to(roms)
                 and 'bios' in (part.lower() for part in p.relative_to(roms).parts[:-1])]
        print('PG BIOS •', platform, '• fichiers visibles sous /roms/bios', files[:12])
    issues = []
    for name, sizes, digest, label in SPECS[platform]:
        dest = target/name
        prefix = f'PG BIOS • {platform} • {name}'
        if platform == 'saturn':
            prefix += ' ('+label+')'
        if dest.exists() or dest.is_symlink():
            try:
                problem = ('lien cassé vers '+repr(os.readlink(dest))
                           if not dest.exists() else identify(dest, sizes, digest))
            except OSError as err:
                problem = err.strerror
            if problem:
                print(prefix, '•', problem, '• destination conservée', dest)
                issues.append(label)
            elif verbose:
                print(prefix, '• déjà présent •', 'empreinte OK' if digest else 'taille OK, contenu non vérifié')
            continue
        candidates = []
        aliases = {key(name)}
        if label == 'xboxbios':
            aliases.add('complex4627')
        for path in found:
            named = key(path.stem) in aliases
            # A renamed BIOS may be identified by its published fingerprint.
            try:
                if not named and (not digest or path.stat().st_size not in sizes):
                    continue
                problem = identify(path, sizes, digest)
            except OSError as err:
                problem = err.strerror
            if not problem:
                candidates.append(path)
            elif named:
                print(prefix, '•', problem, repr(str(path)))
        if not candidates:
            print(prefix, '• aucune source reconnue • dossier conseillé', roms/'bios'/platform)
            issues.append(label)
            continue
        if len(candidates)>1 and not digest:
            print(prefix, '• plusieurs versions possibles, aucun choix automatique',
                  [str(p) for p in candidates[:4]])
            issues.append(label)
            continue
        src = candidates[0]
        if write:
            dest.symlink_to(src.absolute())
        if verbose:
            print(prefix, '•', 'relié' if write else 'disponible', repr(str(src)),
                  '•', 'empreinte OK' if digest else 'taille OK, contenu non vérifié')
    if platform == 'saturn':
        # A collection from a single region does not require the other region to boot.
        return 'saturnbios' if len(issues)==2 else None
    return issues[0] if issues else None


def vita_status(data, roms):
    root = data/'system/vita3k'
    for name, folder in [('firmware.pup','vs0/sys/external'), ('preinst.pup','pd0'),
                         ('font.pup','sa0/data/font/pvf')]:
        path = root/name
        if not path.exists() and not path.is_symlink():
            path = roms/'bios/psvita'/name
        status = ('PUP lisible' if path.is_file() and os.access(path, os.R_OK) and path.stat().st_size
                  else 'PUP absent, vide ou illisible')
        if path.is_symlink() and not path.exists():
            status = 'lien cassé'
        installed = entries(root/folder)
        print('PG Vita •', name, '•', status, '•', folder, '•', len(installed), 'élément(s)')


def game_status(game):
    """Read only format indicators. Do not extract content or inspect licence data."""
    path = game.path
    ext = path.suffix.lower()
    if not os.access(path, os.R_OK):
        return 'jeu illisible'
    if game.platform == 'saturn' and ext == '.cue':
        with path.open('rb') as f:
            text = f.read(262144).decode('utf-8-sig', 'replace')
        tracks = re.findall(r'(?im)^\s*FILE\s+(?:"([^"]+)"|(\S+))', text)
        if not tracks:
            return 'aucune piste FILE lisible dans le CUE'
        for number, (quoted, bare) in enumerate(tracks, 1):
            part = Path((quoted or bare).replace('\\','/'))
            track = path.parent/part
            if part.is_absolute() or '..' in part.parts or not track.resolve().is_relative_to(path.parent.resolve()):
                return f'piste {number} hors du dossier, à vérifier'
            if not track.is_file() or not track.stat().st_size or not os.access(track,os.R_OK):
                return f'piste {number} absente ou illisible, vérifier la casse du nom dans le CUE'
        return f'{len(tracks)} piste(s) trouvée(s)'
    if game.platform == 'xbox' and ext in ('.xiso','.iso'):
        with path.open('rb') as f:
            f.seek(32*2048)
            if f.read(20) == b'MICROSOFT*XBOX*MEDIA':
                return 'en-tête XISO détecté'
        return 'en-tête XISO non détecté au secteur 32, format à vérifier'
    if game.platform == 'psvita' and ext == '.bin':
        sfo = path.parent/'sce_sys/param.sfo'
        return 'param.sfo présent' if sfo.is_file() else 'sce_sys/param.sfo introuvable à côté du jeu'
    if game.platform == 'psvita' and ext in ('.vpk','.zip'):
        import zipfile
        try:
            with zipfile.ZipFile(path) as archive:
                names = {p.filename.lower() for p in archive.infolist()}
            if any((p=='eboot.bin' or p.endswith('/eboot.bin')) and
                   p[:-len('eboot.bin')]+'sce_sys/param.sfo' in names for p in names):
                return 'eboot.bin et param.sfo repérés'
            return 'paire eboot.bin et sce_sys/param.sfo non repérée, vérifier le jeu de base'
        except (zipfile.BadZipFile, NotImplementedError):
            return 'archive non lisible'
    return 'lisible, compatibilité à vérifier en jeu'


def audit(data, roms, write=False):
    from library import APP, SYSTEMS
    from shelf import Shelf
    print('PortallGames •', 'création des liens manquants uniquement' if write else 'lecture seule')
    if not data.is_dir() or not roms.is_dir():
        raise SystemExit('Vérifier les deux montages /data et /roms.')
    for platform in SPECS:
        try:
            ensure_bios(platform, data, roms, write=write, verbose=True)
        except OSError as err:
            print('PG BIOS •', platform, '• erreur', repr(err))
    vita_status(data, roms)
    try:
        shelf = Shelf(roms,data)
    except (OSError,ValueError) as err:
        print('PG • inventaire des jeux impossible',repr(err))
        return
    for platform in ('xbox','saturn','psvita'):
        name, core, _ = SYSTEMS[platform]
        games = [g for g in shelf.all if g.platform==platform]
        print('PG •', name, '•', len(games), 'jeu(x)')
        try:
            subprocess.run([sys.executable,'-B',str(APP/'probe.py'),core], timeout=18, check=True)
        except subprocess.SubprocessError:
            print('PG • chargement du cœur impossible', core)
        for n, game in enumerate(games[:5], 1):
            try:
                print('PG •', name, n, game.path.suffix.lower(), '•', game_status(game))
            except (OSError,ValueError,RuntimeError) as err:
                print('PG •', name, n, '• contrôle impossible', type(err).__name__)
    events = Path('/sys/fs/cgroup/memory.events')
    if events.is_file():
        for line in events.read_text().splitlines():
            if line.startswith('oom_kill '):
                print('PG mémoire • compteur du conteneur depuis sa création •',line)


if __name__ == '__main__':
    if sys.argv[1:] not in ([], ['bilan'], ['relier']):
        raise SystemExit('Utiliser bilan ou relier.')
    audit(Path('/data'), Path('/roms'), write=sys.argv[1:]==['relier'])
