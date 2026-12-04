"""Detector constants (spec section 6). Plain values so CircuitPython can import them.

Do not change a value here without an update to the rules table in README.md.
"""

FS = 16000  # sample rate, Hz
N = 256  # frame length, samples (16 ms)
HOP = 256  # frame step, samples
HOP_S = HOP / FS  # 0.016 s per frame
BIN_HZ = FS / N  # 62.5 Hz per FFT bin

# Bands (FFT bin numbers, both ends included)
H_LO = 40  # 2500 Hz
H_HI = 67  # 4187.5 Hz
L_LO = 7  # 437.5 Hz
L_HI = 10  # 625 Hz

# TON001 tone frame
RATIO_MIN = 0.5
CONC_MIN = 0.6
MARGIN_DB = 10.0
MIN_DB = -55.0
FLOOR_RISE = 0.01

# SEG001 debounce, frames
DEBOUNCE = 2

# PAT001 temporal-three, seconds
T3_ON = (0.35, 0.75)
T3_OFF = (0.35, 0.75)
T3_LONG_OFF = 1.2
T3_CHAIN_OFF = 2.2

# PAT002 temporal-four, seconds
T4_ON = (0.05, 0.2)
T4_OFF = (0.05, 0.2)
T4_LONG_OFF = 4.0

# ALR001 to ALR004, seconds
T3_GAP = (3.2, 5.0)
T4_GAP = (4.5, 7.5)
END_QUIET_S = 15.0
END_MIN_S = 60.0
MUTE_S = 300.0

# Outputs
LIGHT_ON_S = 0.1
LIGHT_HZ_T3 = 1.0
LIGHT_HZ_T4 = 2.0
SHAKE_HALF_S = 0.5
