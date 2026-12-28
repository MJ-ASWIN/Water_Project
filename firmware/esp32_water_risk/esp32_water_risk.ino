/*
 * DWC-RE  -  ESP32-WROOM risk indicator firmware
 *
 * Receives newline-terminated commands over USB serial (115200 baud):
 *     LOW | MEDIUM | HIGH | UNKNOWN
 * and drives green / yellow / red LEDs and an optional buzzer.
 *
 *   LOW      green LED steady
 *   MEDIUM   yellow LED steady
 *   HIGH     red LED steady + buzzer beeping (if BUZZER_ENABLED)
 *   UNKNOWN  all three LEDs blink together (chosen "error pattern"), buzzer off
 *
 * Fail-safe: if no VALID command arrives for COMM_TIMEOUT_MS the firmware itself
 * switches to UNKNOWN. This does not depend on the PC sending anything.
 * LOW never means "safe to cross" - it is only a low visual-risk estimate.
 *
 * Wiring (each LED through a 220-330 ohm resistor to GND):
 *   GPIO25 green, GPIO26 yellow, GPIO27 red, GPIO14 buzzer (see note below).
 * Buzzer: use an ACTIVE buzzer drawing < ~20 mA directly, otherwise drive it
 * through an NPN transistor / MOSFET.
 */
#include <Arduino.h>

// ---------------- Configuration ----------------
const uint8_t PIN_GREEN  = 25;
const uint8_t PIN_YELLOW = 26;
const uint8_t PIN_RED    = 27;
const uint8_t PIN_BUZZER = 14;
const bool    EXTERNAL_INDICATORS_ENABLED = false; // camera-only bench, no GPIO wiring
const bool    BUZZER_ENABLED = false;         // enable only with compatible fitted circuit

const unsigned long BAUD             = 115200;
const unsigned long COMM_TIMEOUT_MS  = 5000;  // PC must send a command at least this often
const unsigned long UNKNOWN_BLINK_MS = 500;
const unsigned long BUZZER_BEEP_MS   = 250;
const size_t        MAX_LINE         = 15;

// ---------------- State ----------------
enum RiskState : uint8_t { ST_LOW, ST_MEDIUM, ST_HIGH, ST_UNKNOWN };

RiskState     state = ST_UNKNOWN;             // start in the fail-safe state
unsigned long lastValidMs = 0;
bool          timedOut = false;

char   lineBuf[MAX_LINE + 1];
size_t lineLen = 0;
bool   lineOverflow = false;

const char *stateName(RiskState s) {
  switch (s) {
    case ST_LOW:    return "LOW";
    case ST_MEDIUM: return "MEDIUM";
    case ST_HIGH:   return "HIGH";
    default:        return "UNKNOWN";
  }
}

void writeOutputs(bool g, bool y, bool r, bool buzz) {
  if (!EXTERNAL_INDICATORS_ENABLED) return;
  digitalWrite(PIN_GREEN,  g ? HIGH : LOW);
  digitalWrite(PIN_YELLOW, y ? HIGH : LOW);
  digitalWrite(PIN_RED,    r ? HIGH : LOW);
  digitalWrite(PIN_BUZZER, (BUZZER_ENABLED && buzz) ? HIGH : LOW);
}

// Called every loop so blinking/beeping patterns keep running without delay().
// Exactly one pattern is active at a time.
void updateOutputs() {
  unsigned long now = millis();
  switch (state) {
    case ST_LOW:
      writeOutputs(true, false, false, false);
      break;
    case ST_MEDIUM:
      writeOutputs(false, true, false, false);
      break;
    case ST_HIGH: {
      bool beep = ((now / BUZZER_BEEP_MS) % 2) == 0;
      writeOutputs(false, false, true, beep);
      break;
    }
    default: {
      bool on = ((now / UNKNOWN_BLINK_MS) % 2) == 0;
      writeOutputs(on, on, on, false);
      break;
    }
  }
}

bool parseCommand(const char *cmd, RiskState &out) {
  if (strcmp(cmd, "LOW") == 0)     { out = ST_LOW;     return true; }
  if (strcmp(cmd, "MEDIUM") == 0)  { out = ST_MEDIUM;  return true; }
  if (strcmp(cmd, "HIGH") == 0)    { out = ST_HIGH;    return true; }
  if (strcmp(cmd, "UNKNOWN") == 0) { out = ST_UNKNOWN; return true; }
  return false;
}

void handleLine() {
  if (lineOverflow) {
    Serial.println("ERR:TOO_LONG");
  } else {
    lineBuf[lineLen] = '\0';
    RiskState s;
    if (parseCommand(lineBuf, s)) {
      state = s;
      lastValidMs = millis();
      timedOut = false;
      Serial.print("ACK:");
      Serial.println(stateName(s));
    } else {
      Serial.println("ERR:INVALID");
    }
  }
  lineLen = 0;
  lineOverflow = false;
}

void readSerial() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (lineLen > 0 || lineOverflow) handleLine();
      continue;
    }
    if (lineLen < MAX_LINE) {
      lineBuf[lineLen++] = (char)toupper((unsigned char)c);
    } else {
      lineOverflow = true;
    }
  }
}

// Brief power-on test so you can see each output works.
void selfTest() {
  writeOutputs(true,  false, false, false); delay(300);
  writeOutputs(false, true,  false, false); delay(300);
  writeOutputs(false, false, true,  false); delay(300);
  writeOutputs(false, false, false, BUZZER_ENABLED); delay(100);
  writeOutputs(false, false, false, false);
}

void setup() {
  if (EXTERNAL_INDICATORS_ENABLED) {
    pinMode(PIN_GREEN, OUTPUT);
    pinMode(PIN_YELLOW, OUTPUT);
    pinMode(PIN_RED, OUTPUT);
    pinMode(PIN_BUZZER, OUTPUT);
    writeOutputs(false, false, false, false);
  }

  Serial.begin(BAUD);
  if (EXTERNAL_INDICATORS_ENABLED) selfTest();
  lastValidMs = millis();
  Serial.println("DWCRE:READY");
}

void loop() {
  readSerial();

  // Independent fail-safe: PC silence -> UNKNOWN
  if (!timedOut && (millis() - lastValidMs) > COMM_TIMEOUT_MS) {
    state = ST_UNKNOWN;
    timedOut = true;
    Serial.println("TIMEOUT");
  }
  updateOutputs();
}
