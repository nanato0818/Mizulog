#include <cassert>
#include <iostream>
#include "diagnostic_protocol.h"
int main(){
 JsonDocument p;auto err=deserializeJson(p,R"({"v":1,"t":"diag","n":1,"b":4294967295,"q":4294967295,"z":[2,1,65535,4294967295,4294967295,4294967295,4294967295,4294967295,4294967295,4294967295],"c":[4294967295,4294967295,4294967295]})");
 p["mv"]=4300; // Maximum accepted 1S measurement must fit alongside worst-case counters.
 assert(!err&&Water::validSensorDiagnostic(p.as<JsonVariantConst>()));std::cerr<<"Max diagnostic bytes "<<measureJson(p)<<'\n';assert(measureJson(p)<=Water::MAX_PACKET);
 assert(!Water::validPacket(p.as<JsonVariantConst>()));
 p["z"][2]=10;assert(Water::validSensorDiagnostic(p.as<JsonVariantConst>()));
 p["s"][0]["i"]=1;p["s"][0]["ok"]=true;p["s"][0]["d"]=10;p["s"][0]["a"]=0;p["s"][0]["k"]=5;p["s"][0]["r"]=0;
 p["n"]=2;p["z"][0]=1;assert(!Water::validPacket(p.as<JsonVariantConst>()));
 p.remove("s");p["z"][2]=nullptr;assert(!Water::validSensorDiagnostic(p.as<JsonVariantConst>()));
 p["z"][3]=nullptr;assert(Water::validSensorDiagnostic(p.as<JsonVariantConst>()));
 p["z"][1]=6;assert(!Water::validSensorDiagnostic(p.as<JsonVariantConst>()));p["z"][1]=3;
 p["z"][0]=2;assert(!Water::validSensorDiagnostic(p.as<JsonVariantConst>()));p["z"][0]=1;
 p["c"][0]=-1;assert(!Water::validSensorDiagnostic(p.as<JsonVariantConst>()));
}
