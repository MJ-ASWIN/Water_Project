"""Hardware test for the ESP32 LEDs/buzzer.

  python scripts/test_serial.py --list               show available serial ports
  python scripts/test_serial.py COM5                 cycle LOW, MEDIUM, HIGH, UNKNOWN
  python scripts/test_serial.py COM5 --timeout-test  send LOW then go silent: the
                                                     board must fall back to UNKNOWN after ~5 s
Close the Arduino Serial Monitor first - only one program can hold the port.
"""
import argparse
import time

import serial
from serial.tools import list_ports


def listen(ser, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        line = ser.readline().decode("ascii", "ignore").strip()
        if line:
            print("   ESP32 says:", line)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("port", nargs="?")
    ap.add_argument("--baud", type=int, default=115200)
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--timeout-test", action="store_true")
    a = ap.parse_args()

    if a.list or not a.port:
        for p in list_ports.comports():
            print(f"{p.device}: {p.description}")
        return

    with serial.Serial(a.port, a.baud, timeout=0.2) as ser:
        time.sleep(2.0)                              # board resets on open
        if a.timeout_test:
            ser.write(b"LOW\n")
            print("Sent LOW, now silent for 10 s (expect TIMEOUT after ~5 s)")
            listen(ser, 10)
            return
        for state in ("LOW", "MEDIUM", "HIGH", "UNKNOWN"):
            print("->", state)
            end = time.time() + 4
            while time.time() < end:                 # re-send as heartbeat
                ser.write((state + "\n").encode())
                listen(ser, 1.0)
        ser.write(b"BANANA\n")
        print("-> BANANA (invalid command, expect ERR:INVALID)")
        listen(ser, 1.0)


if __name__ == "__main__":
    main()
