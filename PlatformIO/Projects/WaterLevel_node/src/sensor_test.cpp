// Local UART test only: no LoRa packets, Wi-Fi or deep sleep.
// A02YYUW measures autonomously; poll UART continuously, report newest value once/second.
#include <Arduino.h>
#include <WiFi.h>
#include "distance_reader.h"
HardwareSerial sensor1(1),sensor2(2);
HardwareSerial *ports[]={&sensor1,&sensor2};
constexpr int pins[]={D6,D7};
DistanceReader readers[2];
uint32_t previousFrames[2]{},lastReport=0;
void setup(){
  Serial.begin(115200);Serial.setTxTimeoutMs(20);WiFi.mode(WIFI_OFF);
  for(unsigned i=0;i<2;++i){ports[i]->setRxBufferSize(512);ports[i]->begin(9600,SERIAL_8N1,pins[i],-1);}
  Serial.println("MIZULOG SENSOR TEST / 1000 ms / LoRa OFF / Deep sleep OFF");
  Serial.println("S1: D6 GPIO43 | S2: D7 GPIO44 | raw_mm=newest sensor value; median_mm=up to 5 fresh frames");
  lastReport=millis();
}
void loop(){
  for(unsigned i=0;i<2;++i)while(ports[i]->available())readers[i].feed(uint8_t(ports[i]->read()),millis());
  uint32_t now=millis();
  if(uint32_t(now-lastReport)>=1000){
    lastReport=now;
    for(unsigned i=0;i<2;++i){
      const auto &reader=readers[i];const auto r=reader.reading(now);
      const uint32_t frames=reader.validFrames-previousFrames[i];previousFrames[i]=reader.validFrames;
      Serial.printf("t_ms=%lu S%u GPIO%d ",(unsigned long)now,i+1,pins[i]);
      if(!reader.validFrames)Serial.print("NO_DATA raw_mm=NA median_mm=NA ");
      else {
        Serial.printf("%s raw_mm=%u (%.1fcm) ",r.age>1500?"STALE":"RECEIVED",r.latest,r.latest/10.0f);
        if(r.valid)Serial.printf("median_mm=%u spread_mm=%u ",r.median,r.spread);else Serial.print("median_mm=NA ");
        Serial.printf("age_ms=%lu ",(unsigned long)r.age);
      }
      Serial.printf("frames_1s=%lu checksum_errors=%lu range_errors=%lu\n",(unsigned long)frames,(unsigned long)reader.checksumErrors,(unsigned long)reader.rangeErrors);
    }
  }
  delay(1);
}
