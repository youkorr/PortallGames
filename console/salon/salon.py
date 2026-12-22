"""PortallGames catalogue 4, using the existing RetroArch service and PG2 client."""
from pathlib import Path
import os
import signal
import socket
import sys
import time
import app
import connect
from resources import select_core
from shelf import Shelf, save
import language as lang
from language import t
from players import Players, PAD
from covers import Covers, embedded
from deck import Deck
from transport import pump, render_size, logical_size, original_size, HD
from sound import SoundRetro


class Handover:
    """What one connection leaves to the next when the picture size changes (original_size)."""
    def __init__(self,session,view=None):
        self.game=session.move
        self.notice=session.notice
        # Buttons and fingers still down are not new presses for the next connection.
        self.mask,self.axes,self.contact=session.mask,session.axes,session.contact
        # The menu as it was, for the way back.
        self.view=session.view if not session.original else view


class Session(app.Session):
    def __init__(self, size, books, retro, panel, covers):
        super().__init__(size,books,retro)
        lang.select(books.cfg.get('language',os.getenv('PG_LANG','en')))
        self.players=Players()
        self.next_refresh=0
        self.view=Deck(size,covers)
        self.panel=panel
        self.size=size
        self.page=''
        self.option=self.choice=self.index=0
        self.covers=covers
        self.covers.enabled=bool(books.cfg.get('online'))
        self.generation=covers.generation
        self.dwell=time.monotonic()+.45
        self.original=self.full=False
        self.move=None

    def resume(self,before):
        self.mask,self.axes,self.contact=before.mask,before.axes,before.contact
        self.notice=before.notice
        if before.game:
            self.original=self.retro.exact=True
            self.full=self.size!=self.panel
            if not self.full:
                self.retro.core_options=HD[before.game.platform][1]
            self.pending=before.game
        elif before.view and before.view.size==self.size:
            self.view=before.view

    @property
    def leaving(self):
        """This connection has the wrong picture size for what comes next."""
        return bool(self.move) or (self.original and not self.game and not self.pending)

    def toggle(self,key):
        self.lib.toggle(key)
        self.covers.enabled=bool(self.lib.cfg.get('online'))
        self.notice=t('restart') if key=='small' else ''

    def pad(self,data):
        if not self.players.multi:
            self.players.legacy(data)
        if self.page=='pads':
            mask,*axes=PAD.unpack(data)
            if mask & 0x102 == 0x102 and self.mask & 0x102 != 0x102:
                self.action('back')
            self.mask,self.axes=mask,axes
            if time.monotonic()>=self.next_refresh:
                self.dirty=True
                self.next_refresh=time.monotonic()+.055
            return
        super().pad(data)

    def multiplayer(self,data):
        if not self.players.multi:
            print('PG2 • 4 ports RetroPad',flush=True)
        self.players.update(data,bool(self.game))
        self.pad(self.players.states[0])

    def keys(self):
        if self.game and not self.retro.paused:
            self.retro.keys(self.players.keys(self.touch,self.game.platform))

    def refresh(self):
        self.index=self.choice=self.option=0
        self.lib.action('refresh')
        self.covers.local.cache_clear()
        embedded.cache_clear()
        count=len(self.lib.unresolved)
        self.notice=f"{t('games')} · {len(self.lib.all)-1} + Comète"
        if count:
            self.notice+=f"   •   {t('pending')} · {count}"

    def open(self,page):
        self.page=page
        self.index=self.choice=self.option=0
        if page=='import':
            self.refresh()
        elif page=='language':
            self.option=lang.active

    def panel_action(self,event):
        settings=self.page=='settings'
        count=5 if settings else (4 if self.lib.unresolved else 1)
        if event=='back':
            old=self.page
            self.open('settings' if old in ('language','pads') else '')
            if old=='pads':
                self.option=1
            return
        if self.page=='pads':
            return
        if self.page=='language':
            if event in ('down','up','left','right'):
                self.option=(self.option+{'down':2,'up':-2,'left':-1,'right':1}[event])%len(lang.CODES)
                return
            if event.startswith('locale:'):
                self.option=int(event[7:])%len(lang.CODES)
            elif event!='play':
                return
            self.lib.cfg['language']=lang.CODES[self.option]
            save(self.lib.settings,self.lib.cfg)
            lang.select(self.lib.cfg['language'])
            self.open('settings')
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
            if self.option<2:
                self.open(('language','pads')[self.option])
            else:
                self.toggle(('small','online','audio')[self.option-2])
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
                self.notice=t('added')

    def action(self,event):
        if self.game or self.pending:
            super().action(event)
            return
        self.dirty=True
        self.notice=''
        self.dwell=time.monotonic()+.45
        if self.page:
            self.panel_action(event)
        elif event=='refresh':
            self.refresh()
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

            if self.pending:
                self.notice=t('starting')+' · '+self.pending.title

    def finish(self,notice=''):
        super().finish(t('error') if notice else '')

    def launch(self):
        self.retro.sound_enabled=bool(self.lib.cfg.get('audio'))
        try:
            if self.pending.platform in ('wii','gamecube'):
                import shutil
                free=shutil.disk_usage('/dev/shm').free
                if free<(97 if self.pending.platform=='wii' else 65)*1024**2:
                    print('Dolphin • /dev/shm',free,'bytes free • add --shm-size=512m',flush=True)
                    self.pending=None
                    self.notice=t('shm')
                    self.dirty=True
                    return
            self.pending,reason=select_core(self.pending,app.DATA,app.ROMS)
            if reason:
                print('PortallGames',self.pending.platform,reason,flush=True)
                self.pending=None
                self.notice=t(reason)
                self.dirty=True
                return
            if not self.original and original_size(self.pending.platform,self.panel):
                self.move,self.pending=self.pending,None
                return
            super().launch()
        except OSError as err:
            print('PortallGames launch',repr(err),flush=True)
            self.pending=None
            self.finish('error')
            return
        if not self.game:
            self.notice=t('missing')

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


def serve(sock,books,covers,before=None):
    """One connection. Returns a Handover when the app must be connected again at another size."""
    sock.settimeout(4)
    if sock.family==socket.AF_INET:
        sock.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    panel=logical_size(app.read(sock,7))
    size=render_size(panel,books.cfg.get('small',False))
    game=before and before.game
    if game:
        size=original_size(game.platform,panel) or size
    print('Launcher %d × %d • flux %d × %d' % (*panel,*size),flush=True)
    if not before:
        books.reload()
    retro=SoundRetro(app.DATA,size)
    try:
        session=Session(size,books,retro,panel,covers)
        if before:
            session.resume(before)
        pump(sock,session)
        return Handover(session,before and before.view)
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
    print('PortallGames • catalogue 4 •',len(books.all)-1,'jeu(x) + Comète',flush=True)
    while True:
        try:
            address=connect.discover(target)
            print('Connexion',*address,flush=True)
            before=None
            while True:
                with socket.create_connection(address,4) as sock:
                    before=serve(sock,books,covers,before)
        except (OSError,ValueError,EOFError) as err:
            print('En attente du P4',repr(err),flush=True)
            time.sleep(2)

if __name__=='__main__':
    signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    main()
