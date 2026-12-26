/*
  PreSpot roadside beacon (Arduino Uno/Nano + IR obstacle sensor + 2 LEDs + relay)

  The low-cost fix a road agency can install at a road PreSpot flags: a
  vehicle-activated warning sign. When the IR sensor sees an approaching
  vehicle, the LEDs flash alternately for HOLD_MS (re-triggering extends it)
  and the relay switches a brighter 12 V DC lamp or buzzer.

  SAFETY: switch only low-voltage DC loads (12 V lamp, buzzer) with the relay.
  Do not connect mains for the demo.

  Status: written for this kit but not yet run on hardware. Check pins and
  whether your IR module and relay are active-LOW (most are).
*/
const int IR_PIN      = 2;     // IR obstacle sensor OUT
const int LED_A       = 8;     // amber LED + 220 ohm
const int LED_B       = 9;     // amber LED + 220 ohm
const int RELAY_PIN   = 7;     // relay module IN
const bool IR_ACTIVE_LOW    = true;   // most IR modules pull OUT low when they see something
const bool RELAY_ACTIVE_LOW = true;   // most relay boards switch on a LOW input
const unsigned long HOLD_MS  = 5000;  // keep warning on this long after the last detection
const unsigned long FLASH_MS = 250;

unsigned long lastSeen = 0;
unsigned long count = 0;
bool wasSeen = false;

void relay(bool on) { digitalWrite(RELAY_PIN, (on ^ RELAY_ACTIVE_LOW) ? HIGH : LOW); }

void setup() {
  Serial.begin(9600);
  pinMode(IR_PIN, INPUT);
  pinMode(LED_A, OUTPUT); pinMode(LED_B, OUTPUT); pinMode(RELAY_PIN, OUTPUT);
  relay(false);
  Serial.println("PreSpot beacon ready");
}

void loop() {
  bool seen = digitalRead(IR_PIN) == (IR_ACTIVE_LOW ? LOW : HIGH);
  unsigned long now = millis();
  if (seen) {
    if (!wasSeen) { count++; Serial.print("vehicle "); Serial.println(count); }
    lastSeen = now;
  }
  wasSeen = seen;
  bool active = lastSeen && (now - lastSeen < HOLD_MS);
  if (active) {
    bool phase = (now / FLASH_MS) % 2;
    digitalWrite(LED_A, phase); digitalWrite(LED_B, !phase);
  } else {
    digitalWrite(LED_A, LOW); digitalWrite(LED_B, LOW);
  }
  relay(active);
  delay(10);
}
