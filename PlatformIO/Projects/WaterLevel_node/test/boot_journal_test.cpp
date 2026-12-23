#include <cassert>
#include <iostream>
#include "boot_journal.h"
int main(){
 BootJournal b;b.begin("test");b.start(1);assert(b.state.total==1);
 // A sleep wake reopens persisted storage without start(): no write or increment.
 int writes=Preferences::writes;BootJournal wake;wake.begin("test");assert(wake.state.total==1&&Preferences::writes==writes);
 // Offline power cycles preserve count but cannot invent wall-clock timestamps.
 for(unsigned i=2;i<=7;++i){BootJournal cycle;cycle.begin("test");cycle.start(i);}
 BootJournal restored;restored.begin("test");assert(restored.state.total==7&&restored.state.size==4);
 assert(restored.state.entries[0].count==4&&restored.state.entries[3].count==7);
 for(auto &e:restored.state.entries)assert(e.at==0);
 restored.resolve(7,1800000000,12000);assert(restored.state.entries[3].at==1799999988);
 writes=Preferences::writes;restored.resolve(7,1800000500,12000);assert(Preferences::writes==writes&&restored.state.entries[3].at==1799999988);
 JsonDocument packet;packet["v"]=2;packet["t"]="boot";packet["n"]=2;packet["b"]=4294967295u;packet["q"]=4294967295u;packet["u"]=9007199254740991ULL;packet["p"]=true;
 for(auto &e:restored.state.entries){e.id=UINT32_MAX;e.count=UINT32_MAX;e.at=0;}
 restored.encode(packet["j"].to<JsonArray>());assert(measureJson(packet)<=240);
 Preferences::fail=true;restored.start(8);assert(!restored.ok);
 std::cout<<"boot journal persistence, ring bounds, sleep exclusion, clock repair, failure reporting and packet bounds passed\n";
}
