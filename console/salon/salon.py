"""PortallGames catalogue 2, using the existing RetroArch service and PG2 client."""
from pathlib import Path
import os
import signal
import socket
import sys
import time
import app
import connect
from shelf import Shelf
from covers import Covers, embedded
from deck import Deck
from transport import pump, render_size, logical_size
from sound import SoundRetro


class Session(app.Session):
    def __init__(self, size, books, retro, panel, covers):
        super().__init__(size,books,retro)
        self.view=Deck(size,covers)
        self.panel=panel
        self.size=size
        self.page=''
        self.option=self.choice=self.index=0
        self.covers=covers
        self.covers.enabled=bool(books.cfg.get('online'))
        self.generation=covers.generation
        self.dwell=time.monotonic()+.45

    def toggle(self,key):
        self.lib.toggle(key)
        self.covers.enabled=bool(self.lib.cfg.get('online'))
        self.notice={'online':'Choisis un jeu pour afficher sa jaquette.',
                     'audio':'Le réglage audio prendra effet au lancement du jeu.',
                     'small':'Ferme puis rouvre la PAPP pour appliquer le profil.'}[key]

    def refresh(self):
        self.index=self.choice=self.option=0
        self.lib.action('refresh')
        self.covers.local.cache_clear()
        embedded.cache_clear()
        count=len(self.lib.unresolved)
        self.notice=f'{len(self.lib.all)-1} jeu(x) + Comète'
        if count:
            self.notice+=f'   •   {count} à classer dans Ajouter'

    def open(self,page):
        self.page=page
        self.index=self.choice=self.option=0
        if page=='import':
            self.refresh()

    def panel_action(self,event):
        settings=self.page=='settings'
        count=3 if settings else (4 if self.lib.unresolved else 1)
        if event=='back':
            self.open('')
            return
        if event in ('up','down'):
            self.option=(self.option+(1 if event=='down' else -1))%count
            return
        if event.startswith('option:'):
            self.option=int(event[7:])%count
            event='right' if self.option else 'play'
        if event=='associate':
            self.option=3
            event='play'
        if event not in ('play','left','right'):
            return
        if settings:
            self.toggle(('small','online','audio')[self.option])
            return
        if self.option==0:
            self.refresh()
        elif self.lib.unresolved:
            step=-1 if event=='left' else 1
            if self.option==1:
                self.index=(self.index+step)%len(self.lib.unresolved)
                self.choice=0
            elif self.option==2:
                self.choice=(self.choice+step)%len(self.lib.unresolved[self.index][1])
            elif self.option==3 and event=='play':
                system=self.lib.unresolved[self.index][1][self.choice]
                self.lib.assign(self.index,system)
                self.open('')
                self.notice='Jeu ajouté à la bibliothèque.'

    def action(self,event):
        if self.game or self.pending:
            super().action(event)
            return
        self.dirty=True
        self.notice=''
        self.dwell=time.monotonic()+.45
        if event=='refresh':
            self.refresh()
        elif self.page:
            self.panel_action(event)
        elif event in ('import','settings'):
            self.open(event)
        elif event in ('left','right'):
            self.lib.action('prev' if event=='left' else 'next')
        elif event in ('prev','next'):
            self.lib.action('left' if event=='prev' else 'right')
        elif event in ('up','down') and self.lib.games:
            slots=self.view.slots
            start=self.lib.pos//slots
            pages=(len(self.lib.games)+slots-1)//slots
            page=(start+(-1 if event=='up' else 1))%pages
            self.lib.pos=min(page*slots+self.lib.pos%slots,len(self.lib.games)-1)
        elif event in ('page_back','page_next'):
            self.action('up' if event=='page_back' else 'down')
        else:
            super().action(event)

    def launch(self):
        self.retro.sound_enabled=bool(self.lib.cfg.get('audio'))
        super().launch()

    def tick(self):
        super().tick()
        if self.game or self.page or self.pending:
            return
        if self.generation!=self.covers.generation:
            self.generation=self.covers.generation
            self.dirty=True
        if self.covers.enabled and time.monotonic()>=self.dwell:
            self.dwell=time.monotonic()+3
            self.covers.request(self.lib.current)

    def render(self):
        if self.game:
            return super().render()
        self.dirty=False
        return self.view.home(self.lib,self)


def serve(sock,books,covers):
    sock.settimeout(4)
    if sock.family==socket.AF_INET:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    panel=logical_size(app.read(sock,7))
    size=render_size(panel,books.cfg.get('small',False))
    print('Launcher %d × %d • flux %d × %d' % (*panel,*size),flush=True)
    books.reload()
    retro=SoundRetro(app.DATA,size)
    try:
        pump(sock,Session(size,books,retro,panel,covers))
    finally:
        retro.close()


def main():
    os.umask(0o077)
    for folder in ('/tmp/.X11-unix',os.environ['HOME'],os.environ['XDG_RUNTIME_DIR']):
        Path(folder).mkdir(mode=0o700,parents=True,exist_ok=True)
    # Handle these keys only in the library. RetroArch receives the original mask.
    app.ACTIONS[8]='settings'
    app.ACTIONS[9]='import'
    if '--check' in sys.argv:
        from test_stream import check
        check()
        return
    target=connect.config(os.environ['PG_SCREEN'].upper())
    books=Shelf(app.ROMS,app.DATA)
    covers=Covers(app.DATA)
    print('PortallGames • catalogue 2 •',len(books.all)-1,'jeu(x) + Comète',flush=True)
    while True:
        try:
            address=connect.discover(target)
            print('Connexion',*address,flush=True)
            with socket.create_connection(address,4) as sock:
                serve(sock,books,covers)
        except (OSError,ValueError,EOFError) as err:
            print('En attente du P4',repr(err),flush=True)
            time.sleep(2)

if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    main()
