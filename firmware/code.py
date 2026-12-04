# CircuitPython 9 or later. Copy this file and the smokealert/ folder to the board.
# A supplement only. It is not a smoke alarm. The board does not record or store audio.
import array
import time

import analogbufio
import board
import digitalio

from smokealert import config as C
from smokealert.alert import Detector

# Pin names. Change these to match your board and wiring.
MIC_PIN = "A0"  # electret microphone amplifier output
LIGHT_PIN = "D5"  # gate of the LED transistor
SHAKER_PIN = "D6"  # gate of the logic-level MOSFET for the motor
BUTTON_PIN = "D9"  # push button to ground (internal pull-up)

FRAME_NS = 16000000  # one frame is 16 ms
IDLE_BLINK_S = 60
SELF_TEST_S = 0.5

try:
    from ulab import numpy as np

    _WIN = np.array([0.5 - 0.5 * np.cos(2 * np.pi * k / C.N) for k in range(C.N)])

    def spectrum(frame):
        """Return the power spectrum with the ulab FFT (same output as the core)."""
        re, im = np.fft.fft(np.array(frame) * _WIN)
        p = re * re + im * im
        return [float(p[k]) for k in range(C.N // 2)]

except ImportError:
    spectrum = None  # the Detector then uses the pure Python core FFT


def out_pin(name):
    p = digitalio.DigitalInOut(getattr(board, name))
    p.direction = digitalio.Direction.OUTPUT
    p.value = False
    return p


light = out_pin(LIGHT_PIN)
shaker = out_pin(SHAKER_PIN)
button = digitalio.DigitalInOut(getattr(board, BUTTON_PIN))
button.switch_to_input(pull=digitalio.Pull.UP)

# Self-test: one flash, one shake.
light.value = True
shaker.value = True
time.sleep(SELF_TEST_S)
light.value = False
shaker.value = False

adc = analogbufio.BufferedIn(getattr(board, MIC_PIN), sample_rate=C.FS)
buf = array.array("H", [0] * C.N)
det = Detector(spectrum=spectrum, keep=False)
last_blink = time.monotonic()
was_down = False

while True:
    adc.readinto(buf)
    t0 = time.monotonic_ns()
    mean = sum(buf) / C.N  # remove the DC bias of the amplifier
    for code in det.push([(v - mean) / 32768 for v in buf]):
        print(code)
    now = det.time_s()  # audio time, 16 ms per frame

    down = not button.value
    if down and not was_down:
        print(det.alarm.press(now))
    was_down = down

    lit, shake = det.alarm.outputs(now)
    if not det.alarm.active and time.monotonic() - last_blink >= IDLE_BLINK_S:
        lit = True  # short idle blink: the unit is alive
        last_blink = time.monotonic()
    light.value = lit
    shaker.value = shake

    if time.monotonic_ns() - t0 > FRAME_NS:
        print("OVERRUN")
