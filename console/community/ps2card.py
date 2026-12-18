"""Small PS2 ELF diagnostic. Clear the first frame buffer with a green GS sprite."""
import struct
def ps2():
    start=0x100000
    code=[0x24040000,0x24050002,0x24060001,0x24030002,0x0000000c] # SetGsCrt
    def load(reg,v):
        code.extend([0x3c000000 | reg<<16 | (v>>16 & 65535), 0x34000000 | reg<<21 |reg<<16 | (v&65535)])
    def word(v,off):
        load(9,v)
        code.append(0xad090000|off)
    load(8,0x12000000)
    word(0xff61,0)
    word(10<<9,0x70)
    word(0,0x74)
    word(652|(50<<12)|(3<<23),0x80)
    word(2559|(447<<12),0x84)
    word(0x0000ff00,0xe0)
    packet=[(1,0x1a),(10<<16,0x4c),(280|(1<<32),0x4e),(0,0x18),
            ((639<<16)|(447<<48),0x40),(0,0x47),(0,0x46),
            (6,0x00),(0x3f8000008000ff00,1),(0,5),((640<<4)|(448<<20),5),(0,0x61)]
    buf=struct.pack('<QQ',0x8000|len(packet)|(1<<60),14)+b''.join(struct.pack('<QQ',*q) for q in packet)
    load(8,0x1000a000)
    loop=len(code)
    word(start+0x200,0x10)
    word(len(buf)//16,0x20)
    word(0x101,0)
    load(9,0x100000)
    code.extend([0x2529ffff,0x1520fffe,0])
    code.extend([0x08000000|((start>>2)+loop),0])
    text=struct.pack('<%dI'%len(code),*code).ljust(512,b'\0')+buf
    header=struct.pack('<16sHHIIIIIHHHHHH',b'\x7fELF\1\1\1',2,8,1,start,52,0,0x20924001,52,32,1,40,0,0)
    segment=struct.pack('<8I',1,0x1000,start,start,len(text),len(text),7,0x1000)
    return (header+segment).ljust(4096,b'\0')+text
