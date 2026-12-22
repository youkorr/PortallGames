"""The app against the PortallRetro container that runs on this machine: the menu, then the real Comète demo.

HOST_IP=<LAN address> python3 -B real.py HOST WIDTH HEIGHT PREFIX. PG_SCREEN must be 12131415."""
import subprocess
import sys
import time
from PIL import Image, ImageChops

host, w, h, prefix = sys.argv[1:5]
app = subprocess.Popen([host, w, h, '0', prefix], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)


def ask(word):
    app.stdin.write(word + '\n')
    app.stdin.flush()
    return app.stdout.readline().split()


def picture(name):
    ask(name)
    return Image.open(f'{prefix}{name}.ppm').convert('RGB')


def wait(test, seconds, what):
    stop = time.monotonic() + seconds
    while not test():
        assert time.monotonic() < stop, what
        time.sleep(.2)


time.sleep(1)
wait(lambda: int(ask('count')[1]) > 0, 45, 'the server did not find the screen')
time.sleep(1.5)
menu = picture('menu')
ask('a')
time.sleep(8)
first, start = int(ask('count')[1]), time.monotonic()
one = picture('game')
time.sleep(4)
rate = (int(ask('count')[1]) - first) / (time.monotonic() - start)
two = picture('game2')
assert ImageChops.difference(menu, one).getbbox(), 'the game did not start'
assert ImageChops.difference(one, two).getbbox(), 'the game does not move'
assert rate > 8, f'{rate:.1f} pictures/s'
left = ask('home')
app.stdin.close()
assert app.wait(15) == 0, 'the app ended with an error'
print(f'OK {w}x{h}: {rate:.0f} pictures/s, game {one.size[0]}x{one.size[1]}, HOME in {left[1]} ms')
