#include <cassert>
#include "radio_health.h"
int main(){
 using namespace Water;
 assert(ackTurnaroundWait(100,100)==30);assert(ackTurnaroundWait(100,120)==10);
 assert(ackTurnaroundWait(100,130)==0);assert(ackTurnaroundWait(100,1000)==0);
 assert(ackTurnaroundWait(0xfffffff0u,4)==10);
 RadioFaultPolicy p;
 for(int i=0;i<100;++i)assert(!p.readResult(false,true));
 assert(!p.readResult(false,false));assert(!p.readResult(false,false));assert(p.readResult(false,false));
 p.clear();assert(!p.readResult(false,false));assert(!p.readResult(true,false));assert(!p.readResult(false,false));assert(!p.readResult(false,false));
 p.clear();assert(!p.busyStuck(true,100));assert(!p.busyStuck(true,3099));assert(p.busyStuck(true,3100));
 assert(!p.busyStuck(false,3200));assert(!p.busyStuck(true,4000));assert(!p.busyStuck(true,6999));
 p.clear();assert(!p.busyStuck(true,0xfffffff0u));assert(!p.busyStuck(true,100));assert(p.busyStuck(true,3000));
 p.clear();for(unsigned t=0;t<86400000;t+=600000)assert(!p.busyStuck(false,t));
}
