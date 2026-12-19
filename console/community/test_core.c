#include <assert.h>
#define PG_VITA_OPTIONS_V1
#include "pad.c"

static bool options_cb(unsigned cmd, void *data) {
    if (!data || cmd==999) return false;
    *(unsigned *)data = cmd==52 ? 2 : 7;
    return true;
}

int main(void) {
    frontend=options_cb;
    unsigned value=0;
    assert(vita_environment(52,&value) && value==1);
    assert(vita_environment(52,&value) && value==1);
    assert(vita_environment(39,&value) && value==7);
    assert(!vita_environment(999,&value));
    assert(!vita_environment(52,NULL));
    fd=STDIN_FILENO;
    poll_pad();
    const int buttons[]={0,8,1,9};
    for (unsigned i=0;i<4;i++) {
        assert(pad_state(i,1,0,buttons[i])==1);
        assert(pad_state(i,1,0,256)==1<<buttons[i]);
        assert(pad_state(i,5,0,0)==101+(int)i);
        assert(pad_state(i,5,0,1)==401+(int)i);
        assert(pad_state(i,5,1,0)==-222-(int)i);
        assert(pad_state(i,5,1,1)==7+(int)i);
        assert(pad_state(i,5,2,12)==500+(int)i);
        assert(pad_state(i,5,2,13)==1000+(int)i);
    }
    assert(pad_state(4,1,0,256)==0);
    fd=-1;
    return 0;
}
