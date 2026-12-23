#include <cassert>
#include "level_policy.h"
#include "water_protocol.h"
int main(){using namespace Water;
 Calibration c;c.count=2;c.points[0]={30,100};c.points[1]={459,0};
 assert(convertBounded(c,473).percent==0&&convertBounded(c,473).kind==LevelKind::EmptyClamped);
 assert(convertBounded(c,459).kind==LevelKind::Measured);
 assert(!convertBounded(c,29).known()&&!convertBounded(c,NAN).known()&&!convertBounded(Calibration(),400).known());
 assert(convertBounded(c,25,25).known());
 assert(!convertBounded(c,24,25).known());
 const int64_t t=1800000000;
 // A first explicit failure needs no approach history (also after parent restart).
 const auto first=failureFullUntil(false,c,t,30);
 assert(first==t+180 && failureFullActive(t,first,t));
 // Regression: a single 90 mm reading must not block the next reported failure.
 assert(convertBounded(c,90).kind==LevelKind::Measured);
 assert(failureFullUntil(true,c,t+30,30)==0);
 const auto again=failureFullUntil(false,c,t+60,30);
 assert(again==t+240 && failureFullActive(t+60,again,t+90));
 // Silence/late upload/queue retry cannot keep the last estimate alive.
 assert(failureFullActive(t,first,t+179));
 assert(!failureFullActive(t,first,t+180));
 assert(!failureFullActive(t,first,t+600));
 assert(!failureFullActive(t,first,t+86400));
 // No clock, missing calibration, impossible/future deadlines cannot yield 100%.
 assert(failureFullUntil(false,c,0,30)==0);
 assert(failureFullUntil(false,Calibration(),t,30)==0);
 assert(!failureFullActive(0,t+180,t));
 assert(!failureFullActive(t+1,t+181,t));
 assert(!failureFullActive(t,0,t));
 assert(!failureFullActive(t,t+7201,t));
 assert(failureFullLifetime(600)==1890);
 assert(failureFullLifetime(86400)==7200);
 assert(failureFullLifetime(0)==180);
 assert(failureFullLifetime(UINT32_MAX)==180);
 // Explicit failure is a real validated packet, not a missing/malformed packet.
 JsonDocument packet;
 assert(!validPacket(packet.as<JsonVariantConst>()));
 deserializeJson(packet,R"({"v":1,"n":2,"b":7,"q":1,"s":[{"i":1,"ok":false,"d":null}]})");
 assert(validPacket(packet.as<JsonVariantConst>()));
 packet["s"][0]["d"]=15;
 assert(!validPacket(packet.as<JsonVariantConst>()));
}
