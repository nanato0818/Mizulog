#include <Arduino.h>
#include <ArduinoJson.h>
#include "lora_config.h"
SX1262 radio = new Module(CowlogLoRa::CS_PIN, CowlogLoRa::DIO1_PIN,
                         CowlogLoRa::RESET_PIN, CowlogLoRa::BUSY_PIN);
void setup() {
  Serial.begin(115200);
  delay(1000);
  Serial.println("水位計測 親機 / LoRaアンテナを接続して使用してください");
  while (CowlogLoRa::begin(radio) != RADIOLIB_ERR_NONE) {
    Serial.println("LoRa初期化失敗。接続を確認してください"); delay(10000);
  }
  CowlogLoRa::printSettings();
}
void loop() {
  String packet;
  const int state = radio.receive(packet, 0, 1000);
  if (state == RADIOLIB_ERR_RX_TIMEOUT) return;
  if (state != RADIOLIB_ERR_NONE) {
    Serial.printf("LoRa受信エラー: %d\n", state); return;
  }
  const float rssi = radio.getRSSI();
  const float snr = radio.getSNR();
  JsonDocument doc;
  if (deserializeJson(doc, packet)) {
    Serial.println("JSON形式が不正です"); return;
  }
  const char *type = doc["type"] | "";
  const char *node = doc["node"] | "";
  if (strcmp(type, "water_distance") != 0 || strlen(node) == 0 ||
      doc["seq"].isNull()) {
    Serial.println("水位子機以外のデータを受信"); return;
  }
  const uint32_t sequence = doc["seq"];
  String ack = "ACK:" + String(node) + ":" + String(sequence);
  delay(60);
  const int sent = radio.transmit(ack);
  Serial.printf("\n%s #%lu / RSSI %.1f dBm / SNR %.1f dB\n",
    node, (unsigned long)sequence, rssi, snr);
  if ((doc["sensor_ok"] | false) && !doc["distance_mm"].isNull()) {
    const unsigned mm = doc["distance_mm"];
    Serial.printf("水面までの距離: %.1f cm（%u mm）\n", mm / 10.0, mm);
  } else { Serial.println("LoRa通信は受信済み。超音波センサーは距離未取得"); }
  Serial.printf("ACK送信: %s\n", sent == RADIOLIB_ERR_NONE ? "成功" : "失敗");
  doc["rssi_dbm"] = rssi;
  doc["snr_db"] = snr;
  Serial.print("WATER_DATA:"); serializeJson(doc, Serial); Serial.println();
}
