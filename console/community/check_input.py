"""Cross-language contract test from the PAPP report builder to retro_input_state_t."""
import subprocess
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'salon'))
from players import OFFER,Players,EMPTY

with tempfile.TemporaryDirectory() as work:
    folder=Path(work)
    for cc,src,out in [('g++','test_reports.cpp','p4'),('gcc','test_core.c','core')]:
        subprocess.run([cc,'-Wall','-Wextra','-Werror',str(Path(__file__).with_name(src)),
            '-o',str(folder/out),'-ldl'],check=True)
    raw=subprocess.check_output([str(folder/'p4')],input=OFFER)
    pads=Players()
    pads.update(raw[1:82],False)
    assert pads.ids[2]==(0x955,0x7214) and pads.ports==list(range(4))
    with tempfile.TemporaryFile() as f:
        f.write(pads.keys(0,'psp'))
        f.seek(0)
        subprocess.run([str(folder/'core')],stdin=f,check=True)
    for index in range(1,15):
        packet=raw[82*index+1:82*(index+1)]
        pads.update(packet,True)
        for i in range(4):
            assert (pads.states[i]!=EMPTY)==bool(packet[0]&(1<<i))
    pads.update(bytes(81),True)
    assert pads.keys(0,'nes')==bytes(64)
    print('All four ports, player order, sticks, triggers and disconnects OK')
