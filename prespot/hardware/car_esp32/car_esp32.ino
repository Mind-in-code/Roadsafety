/*
  PreSpot robot car (ESP32 + L298N + 4 geared motors + HC-SR04 + 2 IR line sensors)

  The car follows a taped "road". The ultrasonic sensor measures the distance to
  whatever is ahead (a cardboard "pedestrian" pushed into its path). From the
  change in distance it computes the closing speed and the time-to-collision
  (TTC = distance / closing speed), a standard surrogate safety measure.

  TTC below TTC_NEAR_MISS_S  ->  hard brake + LED + report a near-miss to the
                                 PreSpot server over WiFi
  distance below CRITICAL_CM ->  reported as "critical" (would have hit)

  Board: "ESP32 Dev Module" in the Arduino IDE (ESP32 core 2.x or 3.x).
  Libraries: WiFi and HTTPClient (both come with the ESP32 core).

  Status: written for this kit but not yet run on hardware. Check pin numbers
  against your wiring and tune the constants marked TUNE.
*/
#include <WiFi.h>
#include <HTTPClient.h>

// ---------------- WiFi and server (EDIT) ----------------
const char* WIFI_SSID   = "YOUR_WIFI";
const char* WIFI_PASS   = "YOUR_PASSWORD";
const char* SERVER_URL  = "http://192.168.1.20:8000/api/event";   // the Raspberry Pi's IP
const char* DEVICE_ID   = "car-1";

// ---------------- Pins (match hardware/README.md) ----------------
// L298N: left motors on OUT1/OUT2, right motors on OUT3/OUT4
const int ENA = 25, IN1 = 26, IN2 = 27;     // left side
const int ENB = 32, IN3 = 33, IN4 = 14;     // right side
const int TRIG = 5, ECHO = 18;              // HC-SR04 (ECHO through a 1k/2k divider: 5 V -> 3.3 V)
const int IR_LEFT = 34, IR_RIGHT = 35;      // IR line sensors (digital out)
const int LED_WARN = 4;                     // red LED + 220 ohm to GND
const int LED_ONBOARD = 2;

// ---------------- Behaviour (TUNE) ----------------
const int   CRUISE_PWM      = 170;   // 0-255, cruise speed
const int   TURN_PWM        = 120;   // inner wheel speed when correcting
const bool  USE_LINE        = true;  // false: drive straight (no IR sensors)
const bool  IR_ACTIVE_LOW   = false; // true if your IR module outputs LOW on the black line
const float TTC_NEAR_MISS_S = 1.5;   // near-miss threshold
const float CRITICAL_CM     = 12.0;  // closer than this = would have hit
const float MAX_RANGE_CM    = 150.0; // ignore echoes beyond this
const unsigned long SAMPLE_MS = 50;  // ultrasonic sample period

// PWM (ledc). Works with ESP32 core 2.x and 3.x.
#if ESP_ARDUINO_VERSION_MAJOR >= 3
  void pwmSetup(int pin, int ch) { ledcAttach(pin, 1000, 8); }
  void pwmWrite(int pin, int ch, int v) { ledcWrite(pin, v); }
#else
  void pwmSetup(int pin, int ch) { ledcSetup(ch, 1000, 8); ledcAttachPin(pin, ch); }
  void pwmWrite(int pin, int ch, int v) { ledcWrite(ch, v); }
#endif

void motors(int left, int right) {         // -255..255 each side
  digitalWrite(IN1, left >= 0);  digitalWrite(IN2, left < 0);
  digitalWrite(IN3, right >= 0); digitalWrite(IN4, right < 0);
  pwmWrite(ENA, 0, abs(left)); pwmWrite(ENB, 1, abs(right));
}

void hardBrake() {                         // L298N short brake: both inputs HIGH, full enable
  digitalWrite(IN1, HIGH); digitalWrite(IN2, HIGH);
  digitalWrite(IN3, HIGH); digitalWrite(IN4, HIGH);
  pwmWrite(ENA, 0, 255); pwmWrite(ENB, 1, 255);
}

float readDistanceCm() {
  digitalWrite(TRIG, LOW); delayMicroseconds(2);
  digitalWrite(TRIG, HIGH); delayMicroseconds(10);
  digitalWrite(TRIG, LOW);
  unsigned long us = pulseIn(ECHO, HIGH, 12000UL);   // ~2 m timeout
  if (us == 0) return -1;
  return us * 0.0343f / 2.0f;
}

bool onLine(int pin) {
  bool v = digitalRead(pin);
  return IR_ACTIVE_LOW ? !v : v;
}

void connectWiFi() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  unsigned long t0 = millis();
  while (WiFi.status() != WL_CONNECTED && millis() - t0 < 10000) {
    digitalWrite(LED_ONBOARD, !digitalRead(LED_ONBOARD)); delay(250);
  }
  digitalWrite(LED_ONBOARD, WiFi.status() == WL_CONNECTED);
  Serial.printf("WiFi %s, IP %s\n", WiFi.status() == WL_CONNECTED ? "connected" : "FAILED",
                WiFi.localIP().toString().c_str());
}

void reportEvent(const char* type, float ttc, float dist, float closing, float minDist) {
  char body[200];
  snprintf(body, sizeof(body),
           "{\"device\":\"%s\",\"type\":\"%s\",\"ttc_s\":%.2f,\"dist_cm\":%.0f,\"speed_cms\":%.0f,\"min_dist_cm\":%.0f}",
           DEVICE_ID, type, ttc, dist, closing, minDist);
  Serial.println(body);
  if (WiFi.status() != WL_CONNECTED) connectWiFi();
  if (WiFi.status() != WL_CONNECTED) return;      // still logged on Serial
  HTTPClient http;
  http.setTimeout(1500);
  http.begin(SERVER_URL);
  http.addHeader("Content-Type", "application/json");
  int code = http.POST(body);
  Serial.printf("server replied %d\n", code);
  http.end();
}

// ---------------- state ----------------
float dPrev = -1, closing = 0;            // cm, cm/s (EMA)
unsigned long tPrev = 0;

void setup() {
  Serial.begin(115200);
  pinMode(IN1, OUTPUT); pinMode(IN2, OUTPUT); pinMode(IN3, OUTPUT); pinMode(IN4, OUTPUT);
  pwmSetup(ENA, 0); pwmSetup(ENB, 1);
  pinMode(TRIG, OUTPUT); pinMode(ECHO, INPUT);
  pinMode(IR_LEFT, INPUT); pinMode(IR_RIGHT, INPUT);
  pinMode(LED_WARN, OUTPUT); pinMode(LED_ONBOARD, OUTPUT);
  motors(0, 0);
  connectWiFi();
  delay(1500);                            // time to put the car on the track
}

void drive() {
  if (!USE_LINE) { motors(CRUISE_PWM, CRUISE_PWM); return; }
  bool l = onLine(IR_LEFT), r = onLine(IR_RIGHT);
  if (l && !r)      motors(TURN_PWM, CRUISE_PWM);   // line drifting left: steer left
  else if (r && !l) motors(CRUISE_PWM, TURN_PWM);   // steer right
  else              motors(CRUISE_PWM, CRUISE_PWM);
}

void loop() {
  drive();
  unsigned long now = millis();
  if (now - tPrev < SAMPLE_MS) return;
  float d = readDistanceCm();
  float dt = (now - tPrev) / 1000.0f;
  tPrev = now;
  if (d <= 0 || d > MAX_RANGE_CM) { dPrev = -1; closing = 0; return; }
  if (dPrev > 0) {
    float c = (dPrev - d) / dt;                     // + when getting closer
    closing = 0.6f * closing + 0.4f * c;            // smooth the noisy echoes
  }
  dPrev = d;

  float ttc = closing > 5 ? d / closing : 99;
  if (ttc < TTC_NEAR_MISS_S || d < CRITICAL_CM) {
    hardBrake();
    digitalWrite(LED_WARN, HIGH);
    float minDist = d;
    unsigned long t0 = millis();
    while (millis() - t0 < 600) {                   // record how close it got while stopping
      float x = readDistanceCm();
      if (x > 0 && x < minDist) minDist = x;
      delay(40);
    }
    motors(0, 0);
    reportEvent(minDist < CRITICAL_CM ? "critical" : "hard_brake", ttc, d, closing, minDist);
    // wait until the path is clear for 1 s, then carry on
    unsigned long clearSince = 0;
    while (true) {
      float x = readDistanceCm();
      bool clear = (x < 0 || x > 40);
      if (clear) { if (!clearSince) clearSince = millis(); if (millis() - clearSince > 1000) break; }
      else clearSince = 0;
      digitalWrite(LED_WARN, (millis() / 150) % 2);
      delay(50);
    }
    digitalWrite(LED_WARN, LOW);
    dPrev = -1; closing = 0; tPrev = millis();
  }
}
