#pragma once
#include <ArduinoJson.h>
#include <HTTPClient.h>
#include <WiFiClientSecure.h>
#include <esp_ota_ops.h>
#include <esp_app_format.h>
#include <mbedtls/pk.h>
#include <mbedtls/base64.h>
#include <mbedtls/sha256.h>
#include <esp_timer.h>
#include <esp_mac.h>
#include <Preferences.h>
#include <algorithm>
#include <time.h>
#include "ota_policy.h"
#include "ota_public_key.h"
#include "amazon_root_ca.h"
#ifndef CONFIG_BOOTLOADER_APP_ROLLBACK_ENABLE
#error OTA requires a rollback-enabled SDK and bootloader
#endif
namespace ParentOta {
static esp_timer_handle_t healthTimer=nullptr;
static bool pending=false;
static const char* status="idle";
static uint32_t lastCheck=0;
static uint32_t attempted=0;
static void healthExpired(void*){esp_ota_mark_app_invalid_rollback_and_reboot();esp_restart();}
inline void begin(){
 const esp_partition_t* running=esp_ota_get_running_partition();esp_ota_img_states_t state;
 pending=running&&esp_ota_get_state_partition(running,&state)==ESP_OK&&state==ESP_OTA_IMG_PENDING_VERIFY;
 if(pending){esp_timer_create_args_t args{};args.callback=healthExpired;args.name="ota-health";
  if(esp_timer_create(&args,&healthTimer)!=ESP_OK||esp_timer_start_once(healthTimer,300000000)!=ESP_OK){healthExpired(nullptr);}
  status="verifying";
 }
}
inline void healthy(bool ready){
 if(!pending||!ready||millis()<120000)return;
 if(esp_ota_mark_app_valid_cancel_rollback()==ESP_OK){pending=false;if(healthTimer){esp_timer_stop(healthTimer);esp_timer_delete(healthTimer);healthTimer=nullptr;}status="confirmed";}
}
inline bool verify(const String &canonical,const String &signature){
 unsigned char sig[384],hash[32];size_t size=0;
 if(mbedtls_base64_decode(sig,sizeof(sig),&size,(const unsigned char*)signature.c_str(),signature.length())||size!=sizeof(sig))return false;
 mbedtls_sha256_ret((const unsigned char*)canonical.c_str(),canonical.length(),hash,0);
 mbedtls_pk_context pk;mbedtls_pk_init(&pk);
 bool ok=mbedtls_pk_parse_public_key(&pk,(const unsigned char*)OTA_PUBLIC_KEY,sizeof(OTA_PUBLIC_KEY))==0&&mbedtls_pk_can_do(&pk,MBEDTLS_PK_RSA)&&mbedtls_pk_verify(&pk,MBEDTLS_MD_SHA256,hash,sizeof(hash),sig,size)==0;
 mbedtls_pk_free(&pk);return ok;
}
inline void poll(const char* deviceToken){
 if(!deviceToken[0]||pending||uint32_t(millis()-lastCheck)<300000)return;lastCheck=millis();
 WiFiClientSecure tls;tls.setCACert(AMAZON_ROOT_CA);tls.setHandshakeTimeout(12);
 HTTPClient http;http.setConnectTimeout(10000);http.setTimeout(12000);
 if(!http.begin(tls,"https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com/device/ota"))return;
 http.addHeader("Cache-Control","no-cache");http.addHeader("Authorization",String("Bearer ")+deviceToken);int code=http.GET();
 if(code!=200){http.end();return;}
 if(http.getSize()<1||http.getSize()>8192){http.end();status="manifest_size_rejected";return;}
 String raw=http.getString();http.end();if(raw.length()>8192)return;
 JsonDocument doc;if(deserializeJson(doc,raw)){status="manifest_invalid";return;}
 if(!doc["build"].is<uint32_t>()||!doc["size"].is<uint32_t>()||!doc["expires"].is<int64_t>()||!doc["model"].is<const char*>()||!doc["target"].is<const char*>()||!doc["sha256"].is<const char*>()||!doc["url"].is<const char*>()||!doc["signature"].is<const char*>()){status="manifest_invalid";return;}
 uint32_t build=doc["build"],size=doc["size"];int64_t expires=doc["expires"];
 String model=doc["model"].as<String>(),target=doc["target"].as<String>(),hash=doc["sha256"].as<String>(),url=doc["url"].as<String>();
 uint8_t mac[6];esp_read_mac(mac,ESP_MAC_WIFI_STA);char identity[18];snprintf(identity,sizeof(identity),"%02X:%02X:%02X:%02X:%02X:%02X",mac[0],mac[1],mac[2],mac[3],mac[4],mac[5]);
 if(model!=Water::OTA_MODEL||target!=identity||build<=Water::PARENT_BUILD||build<=attempted||!Water::otaWindow(time(nullptr),expires)||!Water::otaHash(hash.c_str())||!Water::otaPath(url.c_str()))return;
 const esp_partition_t* part=esp_ota_get_next_update_partition(nullptr);
 if(!part||size<sizeof(esp_image_header_t)+sizeof(esp_image_segment_header_t)+sizeof(esp_app_desc_t)||size>part->size){status="image_size_rejected";return;}
 String canonical=model+"\n"+target+"\n"+String(build)+"\n"+String(size)+"\n"+hash+"\n"+url+"\n"+String((long long)expires)+"\n";
 if(!verify(canonical,doc["signature"].as<String>())){status="signature_rejected";return;}
 // Persistent single-attempt quarantine: a rolled-back release is never retried automatically.
 Preferences ota; if(!ota.begin("parent-ota",false))return;
 uint32_t failed=ota.getUInt("attempted",0);if(build<=failed){ota.end();return;}
 ota.end();
 status="downloading";
 WiFiClientSecure imageTls;imageTls.setCACert(AMAZON_ROOT_CA);imageTls.setHandshakeTimeout(12);
 HTTPClient image;image.setConnectTimeout(10000);image.setTimeout(12000);
 if(!image.begin(imageTls,url)||image.GET()!=200||image.getSize()!=int(size)){image.end();status="download_failed";return;}
 esp_ota_handle_t handle=0;
 if(esp_ota_begin(part,size,&handle)!=ESP_OK){image.end();status="begin_failed";return;}
 mbedtls_sha256_context sha;mbedtls_sha256_init(&sha);mbedtls_sha256_starts_ret(&sha,0);
 uint8_t buffer[2048],digest[32];uint32_t total=0,lastByte=millis(),started=millis();bool ok=true;
 auto *stream=image.getStreamPtr();
 while(total<size){
  if(uint32_t(millis()-lastByte)>15000||uint32_t(millis()-started)>180000){ok=false;break;}
  int available=stream->available();if(!available){delay(10);continue;}
  size_t n=stream->readBytes(buffer,std::min<size_t>(sizeof(buffer),std::min<size_t>(available,size-total)));
  if(!n){delay(1);continue;}
  if(total==0&&buffer[0]!=ESP_IMAGE_HEADER_MAGIC){ok=false;break;}
  if(esp_ota_write(handle,buffer,n)!=ESP_OK){ok=false;break;}
  mbedtls_sha256_update_ret(&sha,buffer,n);total+=n;lastByte=millis();delay(1);
 }
 image.end();mbedtls_sha256_finish_ret(&sha,digest);mbedtls_sha256_free(&sha);
 char hex[65];for(unsigned i=0;i<32;++i)snprintf(hex+i*2,3,"%02x",digest[i]);
 if(!ok||total!=size||hash!=hex){esp_ota_abort(handle);status="image_rejected";return;}
 if(esp_ota_end(handle)!=ESP_OK){status="validation_failed";return;}
 Preferences state;if(!state.begin("parent-ota",false)){status="state_failed";return;}
 bool saved=state.putUInt("attempted",build)==sizeof(uint32_t);state.end();
 if(!saved){status="state_failed";return;}attempted=build;
 if(esp_ota_set_boot_partition(part)!=ESP_OK){status="activate_failed";return;}
 status="rebooting";delay(100);esp_restart();
}
}
