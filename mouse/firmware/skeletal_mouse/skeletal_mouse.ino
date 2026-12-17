// Skeletal mouse firmware — Seeed XIAO RP2040 + PMW3360 + EC11-class encoder
//
// Arduino IDE setup:
//   Boards Manager URL: https://github.com/earlephilhower/arduino-pico/releases/download/global/package_rp2040_index.json
//   Board: "Seeed XIAO RP2040"      Tools > USB Stack: "Adafruit TinyUSB"
//   Library: PMW3360 by SunjunKim (https://github.com/SunjunKim/PMW3360) — includes the sensor SROM
//
// Wiring (every switch goes between its pin and GND; internal pull-ups are used):
//   D0 left   D1 right   D2 middle   D3 back (rear side btn)   D4 forward (front side btn)
//   D5 encoder A   D6 encoder B   (encoder C/common -> GND)
//   D7 sensor NCS/SS   D8 SCK   D9 MISO   D10 MOSI   3V3 -> sensor VIN   GND -> sensor GND
//   Sensor RESET/RS -> 3V3 if your breakout has no pull-up on it.

#include <SPI.h>
#include <Mouse.h>
#include <PMW3360.h>

// ---- tune these after first plug-in ----
const int  CPI      = 1600;
const bool INVERT_X = false;   // flip if the cursor moves the wrong way
const bool INVERT_Y = false;
const bool SWAP_XY  = false;   // set true if your breakout is rotated 90 degrees
const bool INVERT_WHEEL = false;
const int  ENC_STEPS_PER_DETENT = 4;   // PEC11R-xxxx-S0024: 24 pulses / 24 detents -> 4 edges per click
const uint32_t DEBOUNCE_MS = 5;

const uint8_t PIN_CS = D7;
const uint8_t PIN_ENC_A = D5, PIN_ENC_B = D6;

struct Btn { uint8_t pin; uint8_t mask; bool state; uint32_t t; };
Btn buttons[] = {
  {D0, MOUSE_LEFT, false, 0},
  {D1, MOUSE_RIGHT, false, 0},
  {D2, MOUSE_MIDDLE, false, 0},
  {D3, 0x08, false, 0},   // back    (HID button 4)
  {D4, 0x10, false, 0},   // forward (HID button 5)
};

PMW3360 sensor;
volatile int32_t encEdges = 0;
volatile uint8_t encPrev = 0;

void encISR() {
  // full quadrature state table: +1 / -1 per valid edge, 0 for bounce/invalid
  static const int8_t table[16] = {0, -1, 1, 0, 1, 0, 0, -1, -1, 0, 0, 1, 0, 1, -1, 0};
  uint8_t cur = (digitalRead(PIN_ENC_A) << 1) | digitalRead(PIN_ENC_B);
  encEdges += table[(encPrev << 2) | cur];
  encPrev = cur;
}

void setup() {
  for (auto &b : buttons) pinMode(b.pin, INPUT_PULLUP);
  pinMode(PIN_ENC_A, INPUT_PULLUP);
  pinMode(PIN_ENC_B, INPUT_PULLUP);
  encPrev = (digitalRead(PIN_ENC_A) << 1) | digitalRead(PIN_ENC_B);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_A), encISR, CHANGE);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_B), encISR, CHANGE);

  Mouse.begin();
  SPI.begin();
  pinMode(LED_BUILTIN, OUTPUT);
  // blink fast forever if the sensor does not answer (check SPI wiring / power)
  while (!sensor.begin(PIN_CS, CPI)) {
    digitalWrite(LED_BUILTIN, !digitalRead(LED_BUILTIN));
    delay(100);
  }
}

void loop() {
  uint32_t now = millis();

  // buttons (eager debounce: report first edge, then ignore for DEBOUNCE_MS)
  for (auto &b : buttons) {
    bool pressed = digitalRead(b.pin) == LOW;
    if (pressed != b.state && now - b.t >= DEBOUNCE_MS) {
      b.state = pressed; b.t = now;
      if (pressed) Mouse.press(b.mask); else Mouse.release(b.mask);
    }
  }

  // motion
  PMW3360_DATA d = sensor.readBurst();
  int32_t dx = 0, dy = 0;
  if (d.isMotion && d.isOnSurface) {
    dx = d.dx; dy = d.dy;
    if (SWAP_XY) { int32_t t = dx; dx = dy; dy = t; }
    if (INVERT_X) dx = -dx;
    if (INVERT_Y) dy = -dy;
  }

  // wheel
  int32_t wheel = 0;
  noInterrupts();
  if (encEdges >= ENC_STEPS_PER_DETENT || encEdges <= -ENC_STEPS_PER_DETENT) {
    wheel = encEdges / ENC_STEPS_PER_DETENT;
    encEdges -= wheel * ENC_STEPS_PER_DETENT;
  }
  interrupts();
  if (INVERT_WHEEL) wheel = -wheel;

  // HID reports carry int8 deltas; split large moves
  while (dx || dy || wheel) {
    int8_t sx = constrain(dx, -127, 127), sy = constrain(dy, -127, 127), sw = constrain(wheel, -127, 127);
    Mouse.move(sx, sy, sw);
    dx -= sx; dy -= sy; wheel -= sw;
  }
}
