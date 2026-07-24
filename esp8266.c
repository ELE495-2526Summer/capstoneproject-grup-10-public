#include <ESP8266WiFi.h>

const char* WIFI_SSID     = "Galaxy S21 FE 7E63";
const char* WIFI_PASSWORD = "xaod9045";
const uint16_t SERVER_PORT = 5001;

const uint32_t BAUD_RATE             = 9600UL;
const uint32_t RECONNECT_INTERVAL_MS = 2000UL;

WiFiClient client;
IPAddress serverIP;
unsigned long lastReconnectAttempt = 0;

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.setSleepMode(WIFI_NONE_SLEEP);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  Serial.print(F("\nWiFi baglaniyor"));
  while (WiFi.status() != WL_CONNECTED) {
    delay(250);
    Serial.print('.');
  }
  serverIP = WiFi.gatewayIP();
  Serial.print(F("\nESP IP     : ")); Serial.println(WiFi.localIP());
  Serial.print(F("Telefon IP : "));   Serial.println(serverIP);
}

void setup() {
  Serial.begin(BAUD_RATE);
  Serial.setTimeout(50);
  connectWiFi();
}

void loop() {
  if (WiFi.status() != WL_CONNECTED) connectWiFi();

  if (!client.connected()) {
    unsigned long now = millis();
    if (now - lastReconnectAttempt > RECONNECT_INTERVAL_MS) {
      lastReconnectAttempt = now;
      if (client.connect(serverIP, SERVER_PORT)) {
        client.setNoDelay(true);
        Serial.println(F("TCP baglandi"));
      }
    }
  }

  if (Serial.available()) {
    String line = Serial.readStringUntil('\n');
    if (line.length() > 0 && client.connected()) {
      client.print(line);
      client.print('\n');
    }
  }
}
