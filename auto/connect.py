"""Debian gateway for trusted private LANs. No port scans or cached leases."""
import ipaddress
import os
import re
import socket
import time
from contextlib import ExitStack

NETWORKS = tuple(map(ipaddress.ip_network, ('192.168.0.0/16','172.16.0.0/12','10.0.0.0/8')))

def endpoint(ip, port):
    addr = ipaddress.IPv4Address(ip)
    if not any(addr in subnet for subnet in NETWORKS) or not 5010 <= int(port) <= 5019:
        raise ValueError('Adresse LAN privée et port 5010 à 5019 requis')
    return str(addr), int(port)

def parse(data, source, panel):
    msg = re.fullmatch(rb'PG1 PAD ([0-9A-F]{8}) (501[1-9])', data)
    if msg and msg[1] == panel.encode():
        return endpoint(source, msg[2])

def config(value):
    if re.fullmatch('[0-9A-F]{8}', value) and value != '00000000':
        return value
    if ':' in value:
        return endpoint(*value.rsplit(':',1))
    raise ValueError('ID écran de 8 caractères ou IP:port requis')

def discover(panel):
    if isinstance(panel,tuple):
        return panel
    print('Attente PortallAuto',panel,'UDP 15062',flush=True)
    with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
        sock.bind(('',15062))
        sock.settimeout(15)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            data, (host,_) = sock.recvfrom(128)
            try:
                match = parse(data,host,panel)
            except ValueError:
                continue
            if match:
                return match
        raise TimeoutError('Annonce introuvable')

def main():
    panel=config(os.environ['PG_SCREEN'].upper())
    pad=not isinstance(panel,tuple) or panel[1]!=5010
    os.environ.update(PG_PAD=str(int(pad)),PG_DEBIAN='1')
    import bridge
    if os.getenv('PG_CHECK')=='1':
        assert bridge.DEBIAN and bridge.PAD==pad
        return
    while True:
        stage='Découverte locale'
        try:
            target=discover(panel)
            print('Écran',*target,'manette' if pad else 'clavier',flush=True)
            with ExitStack() as stack:
                def connect(addr):
                    return stack.enter_context(socket.create_connection(addr,3))
                stage='VNC Debian 5995'
                v=connect(('127.0.0.1',5995))
                channel=None
                stage='Écran %s:%d'%target
                p=connect(target)
                mode=os.getenv('PG_INPUT','keyboard')
                if pad and mode!='keyboard':
                    stage='Manette Debian 15061'
                    try:
                        channel=connect(('127.0.0.1',15061))
                        channel.settimeout(0.5)
                    except OSError as err:
                        if mode=='virtio': raise
                        print('15061 indisponible, clavier VNC',err,flush=True)
                if pad:
                    print('Commandes', 'virtio' if channel else 'clavier VNC',flush=True)
                stage='Session Debian'
                bridge.session(v,p,channel)
        except (EOFError,OSError,ValueError) as err:
            print(stage,repr(err),flush=True)
            time.sleep(2)

if __name__=='__main__':
    main()
