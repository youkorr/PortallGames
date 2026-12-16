// Local diagnostic only. Read Local Version Information (HCI 0x1001).
static int probe(const papp_if_usbh_t *u, uint8_t addr) {
  int error=0;
  auto dev=u->open(addr,&error);
  if(!dev) return -1;
  uint8_t cfg[512]{};
  int len=u->config_descriptor(dev,cfg,sizeof cfg);
  int iface=-1,result=-2;
  for(int i=0;len<=512 && i+2<=len && cfg[i]>=2 && i+cfg[i]<=len;i+=cfg[i]){
    auto p=cfg+i;
    if(p[1]==4){
      iface=(p[0]>=9 && p[3]==0 && p[5]==224 && p[6]==1 && p[7]==1)?p[2]:-1;
    }else if(iface>=0 && p[1]==5 && p[0]>=7 && (p[2]&128) && (p[3]&3)==3){
      result=-3;
      if(u->claim(dev,iface,0)<0) break;
      uint8_t cmd[]={1,16,0};
      result=-4;
      if(u->control(dev,0x20,0,0,0,cmd,sizeof cmd,350)==3){
        uint8_t event[256]{};
        result=-5;
        int n=u->transfer(dev,p[2],event,sizeof event,600);
        if(n>=14 && event[0]==14 && event[1]==12 && event[3]==1 &&
           event[4]==16 && event[5]==0) result=event[6];
      }
      u->release(dev,iface);
      break;
    }
  }
  u->close(dev);
  return result;
}
