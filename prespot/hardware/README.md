# PreSpot field kit (hardware demo)

A tabletop version of the whole PreSpot loop, built only from parts the team already has:

1. **Robot car** (ESP32): drives a taped road. When something cuts in front of it, it measures the **time-to-collision**, brakes hard and reports the near-miss over WiFi.
2. **Raspberry Pi**: runs `python -m prespot.server`. The near-miss appears on the live dashboard within about a second.
3. **Roadside beacon** (Arduino): the cheap fix installed at a flagged road. It senses an approaching vehicle and flashes a warning.

The phone pipeline in the main repository detects near-misses from braking and swerving. The car uses a second, well-established surrogate safety measure, time-to-collision (TTC), because the kit has no accelerometer. Adding an MPU-6050 (about ₹150) would let the car run the same detector as the phones (see "Next steps").

> **Status:** the firmware is written for this kit but **has not yet been flashed or run on the hardware**. Before recording the demo, check the pin numbers against your wiring and tune the constants marked `TUNE`. The server and dashboard side is tested (the server test in `tests/test_prespot.py`, and `tools/fake_car.py`).

## Parts

| Part | Used for | Have it? | Approx. price (India) |
|---|---|---|---|
| ESP32 dev board | car brain, WiFi | yes | ₹400 |
| L298N motor driver | drives the 4 motors | yes | ₹150 |
| 4 × geared DC motor + wheels + chassis | car | yes | ₹600 |
| HC-SR04 ultrasonic sensor | distance ahead, TTC | yes | ₹80 |
| 2 × IR sensor module | line following (car); 1 more for the beacon | yes | ₹30 each |
| Arduino Uno/Nano | beacon | yes | ₹450 |
| 3 × LED + 220 Ω resistors | car warning LED, beacon LEDs | yes | ₹10 |
| Relay module (5 V) | beacon lamp/buzzer | yes | ₹60 |
| Raspberry Pi (or any laptop) | PreSpot server + dashboard | yes | (owned) |
| Jumper wires | | yes | ₹50 |
| 1 kΩ + 2 kΩ resistors | divide HC-SR04 echo from 5 V to 3.3 V for the ESP32 | **buy** | ₹5 |
| 2 × 18650 cells + holder (7.4 V) or 6 × AA pack | motor power | **buy if missing** | ₹300 |
| Black insulation tape, white chart paper | the "road" | **buy if missing** | ₹60 |
| *Optional:* MPU-6050 | real braking/swerve detection on the car | buy | ₹150 |
| *Optional:* 12 V lamp or buzzer + 12 V adapter | brighter beacon via relay | buy | ₹150 |

Kit total about **₹2,300** (most of it owned already). A production rider unit costs nothing extra: it is the rider's own phone.

## Wiring: robot car (ESP32)

| From | To (ESP32 pin) | Note |
|---|---|---|
| L298N ENA | GPIO 25 | remove the ENA jumper |
| L298N IN1 / IN2 | GPIO 26 / 27 | left motors on OUT1/OUT2 (two motors in parallel) |
| L298N ENB | GPIO 32 | remove the ENB jumper |
| L298N IN3 / IN4 | GPIO 33 / 14 | right motors on OUT3/OUT4 |
| L298N 12V / GND | battery + / − | 7.4 V pack |
| L298N 5V out | ESP32 VIN (5V) | only if the 5V regulator jumper is fitted; otherwise power the ESP32 by USB power bank |
| **GND** | ESP32 GND | **common ground for everything** |
| HC-SR04 VCC / GND | 5V / GND | |
| HC-SR04 TRIG | GPIO 5 | |
| HC-SR04 ECHO | GPIO 18 **through divider** | ECHO → 1 kΩ → GPIO 18 → 2 kΩ → GND (5 V to 3.3 V) |
| IR left OUT | GPIO 34 | IR VCC to 3.3 V, GND to GND |
| IR right OUT | GPIO 35 | |
| Red LED (+220 Ω) | GPIO 4 → LED → GND | near-miss warning |

Mount the HC-SR04 at the front, facing forward, about 5 cm above the floor. Mount the IR sensors under the front edge, about 1 cm above the paper, either side of the tape.

## Wiring: roadside beacon (Arduino)

| From | To (Arduino pin) |
|---|---|
| IR sensor OUT / VCC / GND | D2 / 5V / GND |
| Amber LED A (+220 Ω) | D8 → LED → GND |
| Amber LED B (+220 Ω) | D9 → LED → GND |
| Relay IN / VCC / GND | D7 / 5V / GND |
| Relay COM / NO | in series with a **12 V DC** lamp or buzzer (optional). **No mains.** |

## Software setup

1. **Server (Raspberry Pi or laptop):**
   ```bash
   cd prespot
   python3 run_demo.py          # builds outputs/dashboard.html (once)
   python3 -m prespot.server    # serves http://<pi-ip>:8000
   ```
   Find the Pi's IP with `hostname -I`. Open `http://<pi-ip>:8000` in a browser, then the **Live field kit** tab.
2. **Test without hardware:** `python3 tools/fake_car.py --url http://<pi-ip>:8000` should make three near-misses pop up on the dashboard.
3. **Car:** open `hardware/car_esp32/car_esp32.ino` in the Arduino IDE, install the ESP32 board package (Boards Manager → "esp32" by Espressif), and select "ESP32 Dev Module". Set `WIFI_SSID`, `WIFI_PASS` and `SERVER_URL` (the Pi's IP). Upload, then open the Serial Monitor at 115200 baud.
4. **Beacon:** open `hardware/beacon_arduino/beacon_arduino.ino`, select "Arduino Uno" and upload. Serial Monitor at 9600 baud shows each vehicle detected.

## Tuning checklist

- **Motors spin the wrong way:** swap that side's two motor wires on the L298N.
- **Car leaves the line:** set `IR_ACTIVE_LOW` to match your module (watch its onboard LED over the tape), then lower `CRUISE_PWM`.
- **No line sensors:** set `USE_LINE = false`. The car then drives straight; use a corridor of books.
- **Brakes too late or too early:** change `TTC_NEAR_MISS_S` (1.5 s at real scale; 1.0–2.0 s works on a table).
- **Distance reads −1:** check the echo divider and the 5 V supply to the HC-SR04.

## Demo script (for the video, about 40 seconds)

1. Wide shot: taped road on chart paper, beacon at one end, laptop showing the dashboard's **Live field kit** tab.
2. The car drives along the line. Someone slides a cardboard "pedestrian" into its path.
3. The car brakes hard and its red LED flashes. Within about a second the dashboard shows "Live near-miss from car-1: hard brake (TTC 0.9 s)". Switch to the **Hotspot map**: the test-track road shows a green "live" badge.
4. The car passes the beacon. The amber LEDs flash: this is the low-cost fix a city would install at a flagged road.

## Next steps for the hardware

- Add an MPU-6050 to the car and port `prespot/detect.py`'s hard-brake rule to the ESP32, so the car detects near-misses the same way rider phones do.
- Have the Pi switch the beacon on remotely when the server flags its road (ESP8266/ESP32 on the beacon).
- A solar vehicle-activated sign for real roads costs in the low tens of thousands of rupees. It only goes where PreSpot shows the near-misses are.
