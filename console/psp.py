"""More pictures a second from PSP games.

A PSP game shows 60 pictures a second as long as each one is drawn in less than a 60th of a second. One that takes longer
waits for the screen's next turn, and the game falls to 30: Spider-Man 3 spent two thirds of its time there. The emulated PSP
can be faster than a real one, and its drawing chip with it: at 666 MHz, twice the real one's best, what took up to two turns
takes one. A few games were written for 30, whatever the speed: a few of their instructions change (CODES)."""
from pathlib import Path

OPTIONS = {"ppsspp_locked_cpu_speed": "666MHz", "ppsspp_cheats": "enabled"}
SWITCH = Path("/tmp/pg-psp")    # with the word origine in it, the next game starts on the PSP's own speed, without the codes

# Known to the players: https://github.com/Saramagrean/CWCheat-Database-Plus- ("60 FPS"). A line in E reads the game's memory and
# lets the next lines work, so many, when it finds that value. Here nothing is written before the game's own instruction was
# found in its place: another version of the game is left alone.
LEGENDS = """E0020003 000555D0
200555D0 00000000
2024A7FC 3C043F00
E0040003 0000F380
E0010100 10441740
2000F380 14800003
E0010100 00441740
2000F380 16200003"""
CODES = {
    "ULES-00125": ("Burnout Legends", LEGENDS),
    "ULUS-10025": ("Burnout Legends", LEGENDS),
    "UCES-00001": ("WipEout Pure", """E001FFFB 0006509C
2006509C 00000000"""),
}
MARK = "# PortallRetro"


def code(number):
    title, lines = CODES[number]
    return "\n".join([MARK, f"_S {number}", f"_G {title}", "_C1 60 FPS"] +
                     ["_L 0x{} 0x{}".format(*line.split()) for line in lines.split("\n")]) + "\n"


def folders(saves):
    """Where the emulator looks for codes: it makes a folder Cheats beside its saves. RetroArch 1.20 gives each emulator a folder
    of its name inside ours; other versions may not."""
    found = [p for p in (saves/"Cheats", *saves.glob("*/Cheats"), *saves.glob("*/*/Cheats")) if p.is_dir()]
    return found or [saves/"PPSSPP/PSP/Cheats"]


def options(saves):
    """The emulator's options for the game about to start. A player's own file of codes stays as it is."""
    try:
        if SWITCH.read_text().strip() == "origine":
            return {}
    except OSError:
        pass
    for folder in folders(saves):
        for number in CODES:
            path = folder/(number.replace("-", "")+".ini")
            try:
                text = path.read_text(errors="replace") if path.exists() else ""
                if text.startswith(MARK) or "_L" not in text:       # the emulator itself makes an empty one for each game
                    folder.mkdir(parents=True, exist_ok=True)
                    path.write_text(code(number))
            except OSError as err:
                print("PSP •", path.name, err, flush=True)
    return dict(OPTIONS)
