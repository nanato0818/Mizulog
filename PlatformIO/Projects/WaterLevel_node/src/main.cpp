#include <Arduino.h>
#include <ArduinoJson.h>
#include <esp_system.h>
#include "lora_config.h"
#include "distance_reader.h"

// 水位子機専用。L76K/GNSSは接続しない。
constexpr int SENSOR_RX_PIN = D7;  // A02YYUW TX -> D7 / GPIO44
constexpr char NODE_ID[] = "water-01";  // 2台目はwater-02、3台目はwater-03
constexpr uint32_t SEND_INTERVAL_MS = 10000;
constexpr uint32_t ACK_TIMEOUT_MS = 1500;
static_assert(SENSOR_RX_PIN != CowlogLoRa::CS_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::DIO1_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::RESET_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::BUSY_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::RF_SWITCH_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::SCK_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::MISO_PIN &&
              SENSOR_RX_PIN != CowlogLoRa::MOSI_PIN, "Sensor and LoRa pins overlap");
SX1262 radio = new Module(CowlogLoRa::CS_PIN, CowlogLoRa::DIO1_PIN,
                         CowlogLoRa::RESET_PIN, CowlogLoRa::BUSY_PIN);
DistanceReader sensor;
bool radioReady = false;
uint32_t sequence = 0;
uint32_t lastSent = 0;
uint32_t lastPrint = 0;
uint32_t lastRadioAttempt = 0;
uint32_t bootId = 0;

void readSensor() {
  while (Serial1.available()) sensor.feed(uint8_t(Serial1.read()), millis());
}
void initializeRadio() {
  lastRadioAttempt = millis();
  radioReady = CowlogLoRa::begin(radio) == RADIOLIB_ERR_NONE;
  if (radioReady) CowlogLoRa::printSettings();
  else Serial.println("LoRa初期化失敗。距離測定を続け、10秒後に再試行します");
}
void sendDistance() {
  readSensor();
  const auto value = sensor.reading(millis());
  JsonDocument doc;
  doc["type"] = "water_distance";
  doc["node"] = NODE_ID;
  doc["boot_id"] = bootId;
  doc["seq"] = ++sequence;
  doc["uptime_ms"] = millis();
  doc["sensor_ok"] = value.valid;
  doc["samples"] = value.samples;
  if (sensor.validFrames) doc["measurement_age_ms"] = value.age;
  else doc["measurement_age_ms"] = nullptr;
  if (value.valid) {
    doc["distance_mm"] = value.median;
    doc["raw_distance_mm"] = value.latest;
    doc["spread_mm"] = value.spread;
  } else {
    doc["distance_mm"] = nullptr;
    doc["raw_distance_mm"] = nullptr;
    doc["spread_mm"] = nullptr;
  }
  String packet;
  serializeJson(doc, packet);
  Serial.printf("\nLoRa送信 #%lu\n", (unsigned long)sequence);
  Serial.println(packet);
  const int sent = radio.transmit(packet);
  if (sent != RADIOLIB_ERR_NONE) {
    Serial.printf("送信失敗: RadioLib=%d\n", sent);
    return;
  }
  String response;
  const int received = radio.receive(response, 0, ACK_TIMEOUT_MS);
  const String expected = "ACK:" + String(NODE_ID) + ":" + String(sequence);
  if (received == RADIOLIB_ERR_NONE && response == expected) {
    Serial.println("親機ACK受信: 双方向通信成功");
  } else {
    Serial.println("電波の送信は完了。親機の受信確認はできていません");
  }
  readSensor();  // ACK待ちの間のUART受信を取り込む。
}
void setup() {
  Serial.begin(115200);
  delay(1000);
  bootId = esp_random();
  Serial.println("\n水位計測子機 / A02YYUW + Wio-SX1262");
  Serial.println("赤=3V3 黒=GND 白(TX)=D7 黄(RX)=未接続 ※実物の端子表示も確認");
  Serial.println("LoRaアンテナを接続して使用してください");
  Serial1.setRxBufferSize(1024);
  Serial1.begin(9600, SERIAL_8N1, SENSOR_RX_PIN, -1);
  initializeRadio();
  lastSent = millis();
}
void loop() {
  readSensor();
  const uint32_t now = millis();
  if (uint32_t(now - lastPrint) >= 1000) {
    lastPrint = now;
    const auto value = sensor.reading(now);
    if (value.valid) {
      Serial.printf("水面まで: %.1f cm / 中央値 %u mm / 生値 %u mm / %u件 / ばらつき %u mm\n",
                    value.median / 10.0, value.median, value.latest, value.samples, value.spread);
    } else {
      Serial.printf("距離未取得: 新鮮な有効データ %u件（3件以上必要）\n", value.samples);
    }
    Serial.printf("LoRa: %s / 有効 %lu / CRC誤り %lu / 範囲外 %lu\n",
      radioReady ? "初期化済み" : "初期化失敗",
      (unsigned long)sensor.validFrames, (unsigned long)sensor.checksumErrors,
      (unsigned long)sensor.rangeErrors);
  }
  if (!radioReady && uint32_t(now - lastRadioAttempt) >= 10000) initializeRadio();
  if (radioReady && uint32_t(now - lastSent) >= SEND_INTERVAL_MS) {
    lastSent = now;
    sendDistance();  // 距離取得に失敗していても通信状態を送る。
  }
  delay(1);
}
