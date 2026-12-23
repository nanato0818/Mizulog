// Parent connection diagnostic. Wi-Fi credentials arrive over USB and stay in RAM.
#include <Arduino.h>
#include <ArduinoJson.h>
#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <HTTPClient.h>
#include <time.h>
#include "lora_config.h"
#include "amazon_root_ca.h"

static const char API_BASE[] = "https://yo4kxl32lb.execute-api.ap-northeast-1.amazonaws.com";
SX1262 radio = new Module(CowlogLoRa::CS_PIN, CowlogLoRa::DIO1_PIN,
                         CowlogLoRa::RESET_PIN, CowlogLoRa::BUSY_PIN);
static bool loraReady = false;
static TaskHandle_t networkTask = nullptr;
static String inputLine;
static char wifiSsid[33] = {};
static char wifiPassword[65] = {};
static volatile uint8_t wifiDisconnectReason = 0;

int request(const char *path, const String &body = "") {
  WiFiClientSecure tls;
  tls.setCACert(AMAZON_ROOT_CA);
  tls.setHandshakeTimeout(15);
  HTTPClient http;
  http.setConnectTimeout(10000);
  http.setTimeout(12000);
  const String url = String(API_BASE) + path;
  if (!http.begin(tls, url)) {
    Serial.println("AWS_HTTP_INIT_FAILED"); return -1000;
  }
  int status;
  if (body.isEmpty()) status = http.GET();
  else {
    http.addHeader("Content-Type", "application/json");
    status = http.POST(body);
  }
  Serial.printf("AWS_%s %s HTTP=%d\n", body.isEmpty() ? "GET" : "POST", path, status);
  if (status > 0) {
    const String response = http.getString();
    Serial.print("AWS_RESPONSE:"); Serial.println(response.substring(0, 4096));
    if (body.isEmpty() && status == 200) {
      JsonDocument doc;
      if (!deserializeJson(doc, response) && doc["tanks"].is<JsonArray>()) {
        for (JsonObject tank : doc["tanks"].as<JsonArray>()) {
          const char *id = tank["tankId"] | "unknown";
          if (tank["latest"].isNull()) Serial.printf("AWS_TANK %s no_data\n", id);
          else Serial.printf("AWS_TANK %s percent=%.1f source=%s\n", id,
            tank["latest"]["percent"].as<float>(), tank["latest"]["source"] | "unknown");
        }
      }
    }
  } else {
    Serial.print("AWS_NETWORK_ERROR:"); Serial.println(HTTPClient::errorToString(status));
    char error[160]; tls.lastError(error, sizeof(error));
    Serial.print("AWS_TLS_ERROR:"); Serial.println(error);
  }
  http.end();
  return status;
}

void networkWorker(void *) {
  WiFi.persistent(false);
  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);
  const int found = WiFi.scanNetworks(false, true);
  bool targetFound = false;
  for (int i = 0; i < found; ++i) {
    if (WiFi.SSID(i) == wifiSsid) {
      targetFound = true;
      Serial.printf("WIFI_TARGET_FOUND channel=%d rssi=%d\n", WiFi.channel(i), WiFi.RSSI(i));
    }
  }
  if (!targetFound) Serial.printf("WIFI_TARGET_NOT_FOUND scan_result=%d\n", found);
  WiFi.scanDelete();
  Serial.println("WIFI_CONNECTING (credentials are not printed or stored in source)");
  WiFi.begin(wifiSsid, wifiPassword);
  memset(wifiPassword, 0, sizeof(wifiPassword));
  const uint32_t started = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - started < 30000) vTaskDelay(pdMS_TO_TICKS(100));
  if (WiFi.status() != WL_CONNECTED) {
    Serial.printf("WIFI_FAILED status=%d disconnect_reason=%u\n", WiFi.status(), wifiDisconnectReason);
  } else {
    Serial.printf("WIFI_CONNECTED ip=%s rssi=%d\n", WiFi.localIP().toString().c_str(), WiFi.RSSI());
    configTime(0, 0, "time.cloudflare.com", "pool.ntp.org");
    const uint32_t ntpStarted = millis();
    while (time(nullptr) < 1700000000 && millis() - ntpStarted < 20000) vTaskDelay(pdMS_TO_TICKS(100));
    if (time(nullptr) < 1700000000) Serial.println("NTP_FAILED: HTTPS test skipped; certificate checking remains enabled");
    else {
      Serial.printf("NTP_OK epoch=%lld\n", (long long)time(nullptr));
      const int readStatus = request("/tanks");
      if (readStatus == 200) {
        JsonDocument packet;
        packet["tankId"] = "tank-1";
        packet["percent"] = 77;
        packet["measuredAt"] = (uint64_t)time(nullptr);
        packet["source"] = "test";
        String payload; serializeJson(packet, payload);
        // No AWS key has been provisioned. This tests the actual device's
        // unsigned write response; a 403 is a rejected write, never success.
        const int writeStatus = request("/measurements", payload);
        if (writeStatus == 401 || writeStatus == 403)
          Serial.println("WRITE_REJECTED_AUTH_REQUIRED: ESP32 reached AWS; no measurement was stored");
        else if (writeStatus >= 200 && writeStatus < 300) {
          Serial.println("WRITE_ACCEPTED_TEST_ONLY: test measurement accepted; reading latest back");
          request("/tanks");
        }
        else Serial.println("WRITE_FAILED: no success assumed");
      } else Serial.println("AWS_READ_FAILED: write test skipped");
    }
  }
  Serial.println("PROBE_DONE. LoRa parent continues. Send WIFI JSON again to rerun.");
  networkTask = nullptr;
  vTaskDelete(nullptr);
}

void handleUsbLine() {
  if (inputLine == "STATUS") {
    Serial.printf("STATUS wifi=%d lora=%s network_busy=%s\n", WiFi.status(),
      loraReady ? "ready" : "unavailable", networkTask ? "yes" : "no");
  } else if (inputLine.startsWith("WIFI ")) {
    if (networkTask) Serial.println("BUSY: wait for PROBE_DONE");
    else {
      JsonDocument config;
      const auto err = deserializeJson(config, inputLine.c_str() + 5);
      const char *ssid = config["ssid"] | "";
      const char *password = config["password"] | "";
      if (err || strlen(ssid) == 0 || strlen(ssid) > 32 || strlen(password) > 64)
        Serial.println("WIFI_CONFIG_INVALID (input is not echoed)");
      else {
        strlcpy(wifiSsid, ssid, sizeof(wifiSsid));
        strlcpy(wifiPassword, password, sizeof(wifiPassword));
        if (xTaskCreatePinnedToCore(networkWorker, "aws-probe", 16384, nullptr, 1, &networkTask, 0) != pdPASS) {
          memset(wifiPassword, 0, sizeof(wifiPassword));
          Serial.println("TASK_START_FAILED");
        }
      }
    }
  } else if (!inputLine.isEmpty()) Serial.println("Commands: STATUS or WIFI JSON (no credentials echoed)");
  // Clear the credential-bearing input buffer before reusing it.
  for (size_t i = 0; i < inputLine.length(); ++i) inputLine.setCharAt(i, '\0');
  inputLine = "";
}

void setup() {
  Serial.begin(115200);
  Serial.setRxBufferSize(512);
  Serial.setTxBufferSize(4096);
  Serial.setTxTimeoutMs(1000);
  delay(1500);
  WiFi.onEvent([](WiFiEvent_t event, WiFiEventInfo_t info) {
    if (event == ARDUINO_EVENT_WIFI_STA_DISCONNECTED) wifiDisconnectReason = info.wifi_sta_disconnected.reason;
  });
  Serial.println("FW water-parent-aws-probe v3 / unsigned POST, verified HTTPS");
  loraReady = CowlogLoRa::begin(radio) == RADIOLIB_ERR_NONE;
  if (loraReady) CowlogLoRa::printSettings();
  else Serial.println("LoRa unavailable; AWS test remains usable");
  Serial.println("READY_WIFI: send WIFI JSON over USB; credentials stay in RAM");
}
void loop() {
  while (Serial.available()) {
    const char c = Serial.read();
    if (c == '\n') handleUsbLine();
    else if (c != '\r') {
      if (inputLine.length() < 256) inputLine += c;
      else { inputLine = ""; Serial.println("USB_LINE_TOO_LONG"); }
    }
  }
  if (!loraReady) { delay(10); return; }
  String packet;
  const int state = radio.receive(packet, 0, 100);
  if (state == RADIOLIB_ERR_RX_TIMEOUT) return;
  if (state != RADIOLIB_ERR_NONE) { delay(10); return; }
  const float rssi = radio.getRSSI(), snr = radio.getSNR();
  JsonDocument doc;
  if (deserializeJson(doc, packet)) return;
  const char *type = doc["type"] | "", *node = doc["node"] | "";
  if (strcmp(type, "water_distance") || !strlen(node) || doc["seq"].isNull()) return;
  const uint32_t seq = doc["seq"];
  delay(60);
  const int sent = radio.transmit("ACK:" + String(node) + ":" + String(seq));
  doc["rssi_dbm"] = rssi; doc["snr_db"] = snr;
  Serial.printf("LORA_ACK %s\n", sent == RADIOLIB_ERR_NONE ? "OK" : "FAILED");
  Serial.print("WATER_DATA:"); serializeJson(doc, Serial); Serial.println();
  // Raw distances are not converted to invented percentages or uploaded.
}
