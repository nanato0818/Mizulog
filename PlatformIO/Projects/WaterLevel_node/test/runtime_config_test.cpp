#include <cassert>
#include <string>
#include "runtime_config.h"
#include "field_debug.h"
#include "runtime_auth.h"
int main(){
 Water::RuntimeConfig base;assert(base.valid()&&!base.sleep&&base.periodSec==30&&base.revision==0);
 Water::RuntimeConfig next;next.revision=1;next.sleep=true;next.periodSec=600;
 assert(Water::newerConfig(next,base));assert(!Water::newerConfig(base,next));assert(!Water::newerConfig(next,next));
 assert(Water::sleepMillis(next,7000)==593000);assert(Water::sleepMillis(next,700000)==1000);
 next.awakeSec=590;assert(!next.valid());next.awakeSec=0;
 for(unsigned p:{0u,29u,86401u}){next.periodSec=p;assert(!next.valid());}next.periodSec=600;
 uint8_t key[32]{};char mac[33],body[160],parsedMac[33];
 const char *message="A:1:123:456|C:1:600:1:0";runtimeMac(key,message,mac);
 // Independent known HMAC-SHA256 vector (32 zero bytes, this exact payload).
 assert(std::string(mac)=="011131d5cd4c39152e1979b7bf72a059");
 std::string reply=std::string(message)+"|"+mac;
 Water::RuntimeConfig parsed;
 assert(Water::configBody(reply.c_str(),1,123,456,parsed,body,sizeof(body),parsedMac));assert(parsed.same(next));assert(runtimeVerified(key,body,parsedMac));
 assert(!Water::configBody(reply.c_str(),2,123,456,parsed,body,sizeof(body),parsedMac));
 assert(!Water::configBody(reply.c_str(),1,999,456,parsed,body,sizeof(body),parsedMac));
 assert(!Water::configBody(reply.c_str(),1,123,457,parsed,body,sizeof(body),parsedMac));
 assert(!Water::configBody((reply+"x").c_str(),1,123,456,parsed,body,sizeof(body),parsedMac));
 reply[reply.find("600")]='7';assert(Water::configBody(reply.c_str(),1,123,456,parsed,body,sizeof(body),parsedMac));assert(!runtimeVerified(key,body,parsedMac));
 key[0]=1;assert(!runtimeVerified(key,message,mac));
 using Water::debugAction;using Water::DebugAction;
 assert(debugAction(0,0,1000,1,900)==DebugAction::Start);
 assert(debugAction(1,901000,1200,1,900)==DebugAction::Ignore);
 assert(debugAction(1,901000,1200,2,900)==DebugAction::Ignore);
 assert(debugAction(1,901000,1200,1,0)==DebugAction::Stop);
 assert(debugAction(1,0,0,1,900)==DebugAction::Ignore); // reboot after start
 assert(debugAction(1,901000,901000,1,900)==DebugAction::Ignore);
 assert(debugAction(1,0,1000,2,0)==DebugAction::CancelPending);
 assert(debugAction(1,0,1000,2,901)==DebugAction::Ignore);
 return 0;
}
