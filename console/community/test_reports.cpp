#include <cassert>
#include <cstdio>
#include <cstdint>
#define PAPP_MAX_PLAYERS 4
struct papp_gamepad_t {
    uint16_t vid,pid;
    uint32_t buttons;
    int16_t lx,ly,rx,ry;
    uint16_t lt,rt;
};
static unsigned mask=15;
static bool papp_input_gamepad(int i,papp_gamepad_t *p) {
    if (!(mask&(1u<<i))) return false;
    *p={uint16_t(0x410+i),uint16_t(i+1),1u<<i,int16_t(101+i),int16_t(401+i),
        int16_t(-222-i),int16_t(i+7),uint16_t(1000+i*2),uint16_t(2000+i*2)};
    if (i==2) { p->vid=0x0955; p->pid=0x7214; }
    return true;
}
#include "../../client/team.h"
int main() {
    uint8_t bytes[PG_REPORT_SIZE], header[16]={};
    assert(fread(header,1,16,stdin)==16 && pg_team_request(header));
    header[3]=0;
    assert(!pg_team_request(header));
    assert(pg_report(bytes,false)==17 && bytes[0]=='J' && bytes[1]==1);
    for (mask=15; mask; mask--) {
        assert(pg_report(bytes,true)==82 && bytes[0]=='K' && bytes[1]==mask);
        assert(fwrite(bytes,1,82,stdout)==82);
    }
}
