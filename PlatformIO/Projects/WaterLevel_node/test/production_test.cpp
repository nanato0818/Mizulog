#include <cassert>
#include <cstring>
#include <iostream>
#include "water_protocol.h"
int main(){
  using namespace Water;
  // Node identity and per-sensor routing cannot contaminate another tank.
  assert(tankFor(1,1)==1 && tankFor(1,2)==2 && tankFor(2,1)==3);
  assert(!tankFor(2,2) && !tankFor(0,1) && !tankFor(3,1));
  Calibration linear;linear.count=2;linear.points[0]={100,100};linear.points[1]={1000,0};float percent=0;
  assert(linear.valid() && linear.convert(550,percent) && percent==50);
  assert(linear.convert(100,percent) && percent==100);
  assert(linear.convert(1000,percent) && percent==0);
  assert(!linear.convert(29,percent) && !linear.convert(1001,percent) && !linear.convert(NAN,percent));
  Calibration curve;curve.count=3;curve.points[0]={100,100};curve.points[1]={500,70};curve.points[2]={1000,0};
  assert(curve.valid() && curve.convert(750,percent) && percent==35);
  curve.points[1].mm=100;assert(!curve.valid());
  curve.points[1].mm=500;curve.points[1].percent=101;assert(!curve.valid());
  assert(!Calibration().convert(550,percent));
  const int64_t now=1800000000;
  assert(acceptableTime(now,now) && acceptableTime(now-86400,now));
  assert(!acceptableTime(now-86401,now) && !acceptableTime(now+301,now) && !acceptableTime(0,0));
  assert(retryDelay(0)==5000 && retryDelay(3)==40000 && retryDelay(100)==300000);
  char ack[64];makeAck(ack,sizeof(ack),2,123,4);assert(!strcmp(ack,"A:2:123:4"));
  int64_t anchored=0;
  assert(resolveReceiveEpoch(0,123,123,10000,610000,now,anchored) && anchored==now-600);
  assert(!resolveReceiveEpoch(0,123,456,10000,610000,now,anchored));
  assert(!resolveReceiveEpoch(0,123,123,10000,9000,now,anchored));
  assert(resolveReceiveEpoch(now-600,123,456,10000,9000,now,anchored) && anchored==now-600);
  const char *accepted="{\"accepted\":true}";
  const char *duplicate="{\"accepted\":true,\"duplicate\":true}";
  assert(acceptedResponse(201,accepted,strlen(accepted)));
  assert(acceptedResponse(200,duplicate,strlen(duplicate)));
  assert(!acceptedResponse(403,accepted,strlen(accepted)));
  assert(!acceptedResponse(200,"{}",2) && !acceptedResponse(200,"OK",2));
  // Full maximum-size packet (two sensors) fits SX1262's payload and our cap.
  JsonDocument packet;
  auto err=deserializeJson(packet,R"({"v":1,"n":1,"b":4294967295,"q":4294967295,"f":"2.1","x":[4294967295,4294967295,600,1,-1,3],"e":[4294967295,4294967295],"s":[{"i":1,"ok":true,"d":4500,"a":10000,"k":5,"r":4470},{"i":2,"ok":true,"d":4500,"a":10000,"k":5,"r":4470}]})");
  assert(!err && validPacket(packet.as<JsonVariantConst>()) && measureJson(packet)<=MAX_PACKET);
  packet["s"][0]["ok"]=false;packet["s"][0]["d"]=nullptr;
  assert(validPacket(packet.as<JsonVariantConst>())); // Missing sensor 1 cannot reject sensor 2.
  packet["s"][1]["i"]=1;assert(!validPacket(packet.as<JsonVariantConst>())); // repeated sensor
  packet["s"][1]["i"]=2;packet["s"][1]["d"]="500";assert(!validPacket(packet.as<JsonVariantConst>()));
  packet["s"][1]["d"]=500;packet["s"][1]["a"]=10001;assert(!validPacket(packet.as<JsonVariantConst>()));
  packet["s"][1]["a"]=0;packet["n"]=2;assert(!validPacket(packet.as<JsonVariantConst>())); // node2 cannot send 2 sensors
  packet["n"]=1;packet["v"]=2;assert(!validPacket(packet.as<JsonVariantConst>()));
  packet["v"]=1;packet["q"]=0;assert(!validPacket(packet.as<JsonVariantConst>()));
  // Example payloads for the actual AWS handler integration check.
  for(unsigned tank=1;tank<=3;++tank){
    JsonDocument body;body["tankId"]=std::string("tank-")+std::to_string(tank);body["percent"]=50.0;
    body["distanceMm"]=550;body["measuredAt"]=now;body["source"]="sensor";
    serializeJson(body,std::cout);std::cout<<'\n';
  }
  std::cerr<<"production model/protocol tests passed\n";
}
