> **WARNING:** This is a supplement for listed smoke alarms. It is not a smoke alarm. It does not detect smoke. It can miss an alarm or give a false alert. Keep listed, working smoke alarms on every level and in every sleeping area. Test them monthly. This design is not tested, listed, or certified to any standard.

# smokealert

[![ci](https://github.com/andrew-myers-collab/smoke-alarm-alert/actions/workflows/ci.yml/badge.svg)](https://github.com/andrew-myers-collab/smoke-alarm-alert/actions/workflows/ci.yml)

## Problem

A person who is deaf, hard of hearing, or a deep sleeper can miss the sound of a smoke alarm. `smokealert` listens for the temporal-three (T3) alarm pattern in sound. When it finds two T3 groups, it flashes a light and starts a bed shaker. It also finds the temporal-four (T4) carbon monoxide pattern. It is a supplement to listed smoke alarms only.

## How it works

```
mic -> frames -> tone frames -> segments -> pattern -> alert -> light and shaker
```

1. The microphone signal is cut into frames of 256 samples (16 ms at 16000 Hz).
2. A pure Python radix-2 FFT with a Hann window gives the power spectrum of each frame.
3. A frame is a tone frame when one band holds most of the power in a narrow peak and the level is well above the noise floor.
4. A debounce step turns tone frames into ON and OFF segments.
5. A matcher finds T3 groups (three 0.5 s pulses, then a long gap) and T4 groups (four 0.1 s pulses, then a long gap).
6. Two groups at the correct spacing start the alert. The alert drives the light and the shaker.

The same core modules run on a desktop computer and on a CircuitPython board. The core modules import only `math`.

## Quick start

You need Python 3.12 or later. There are no external dependencies.

```
python -m smokealert demo                       # generate 12 synthetic WAV files and score them
python -m smokealert analyze demo-out/t3_3100_clean.wav
python -m smokealert analyze demo-out/*.wav --format json -o report.json
python -m smokealert generate my-set --seed 7
python -m unittest discover -s tests -t .
```

Exit codes for `analyze`: 0 = no alert in any file, 1 = at least one alert, 2 = usage error or a WAV that is not mono 16-bit PCM at 16000 Hz. Exit codes for `demo`: 0 = every file gives its expected result, 1 = a mismatch.

## Sample output

Real output of `python -m smokealert demo`:

```
t3_3100_clean.wav      ALERT T3 at 12.7 s   expected ALERT T3   OK
t3_3400_noisy.wav      ALERT T3 at 12.7 s   expected ALERT T3   OK
t3_520_square.wav      ALERT T3 at 12.7 s   expected ALERT T3   OK
t3_jitter.wav          ALERT T3 at 12.3 s   expected ALERT T3   OK
t3_far.wav             ALERT T3 at 12.7 s   expected ALERT T3   OK
t3_dropout.wav         ALERT T3 at 20.7 s   expected ALERT T3   OK
t4_co.wav              ALERT T4 at 15.5 s   expected ALERT T4   OK
continuous_tone.wav    no alert             expected no alert   OK
appliance_beeps.wav    no alert             expected no alert   OK
t3_single_group.wav    no alert             expected no alert   OK
music_like.wav         no alert             expected no alert   OK
speech_like.wav        no alert             expected no alert   OK
latency on t3_3100_clean.wav: 7.712 s (goal <= 10 s)
12 file(s): 12 OK, 0 mismatch
```

Real output of `python -m smokealert analyze demo-out/t3_3100_clean.wav demo-out/appliance_beeps.wav`:

```
demo-out/t3_3100_clean.wav: ALERT T3 at 12.70 s
  group T3 start=4.99 s
  group T3 start=8.99 s
  group T3 start=12.99 s
  group T3 start=16.99 s
  group T3 start=20.99 s
  group T3 start=24.99 s
  segments: 39, tone frames: 602
demo-out/appliance_beeps.wav: no alert
  segments: 7, tone frames: 48
```

## Detection rules

All constants are in `smokealert/config.py`. If you change a constant, change this table too.

| Rule | What it does |
|---|---|
| FFT | 256-point radix-2 FFT, Hann window. Power P[k] for k = 1..127. Bin width 62.5 Hz. |
| Bands | High band H = bins 40..67 (2500 to 4187.5 Hz). Low band L = bins 7..10 (437.5 to 625 Hz). |
| Ratio, concentration | r = band power / total power. c = largest 3-bin sum in the band / band power. |
| Level | level_db = 10 log10(mean(x^2) + 1e-12) + 3.01. A full-scale sine reads 0 dBFS. |
| Noise floor | Starts at the first frame level. A lower level sets the floor at once. A higher level moves the floor 1 % of the difference per frame. Tone frames do not change it. |
| TON001 | Tone frame: (r_H >= 0.5 and c_H >= 0.6) or (r_L >= 0.5 and c_L >= 0.6), and level >= floor + 10 dB, and level >= -55 dBFS. |
| SEG001 | The ON/OFF state changes only after 2 frames in a row disagree with it. |
| PAT001 | T3 group: ON, OFF, ON, OFF, ON, OFF. Each ON 0.35 to 0.75 s. The first two OFF 0.35 to 0.75 s. The last OFF >= 1.2 s. The group is found when the last OFF reaches 1.2 s. An OFF longer than 2.2 s ends the cycle chain. |
| PAT002 | T4 group: 4 ON of 0.05 to 0.2 s, 3 OFF of 0.05 to 0.2 s, then OFF >= 4.0 s. |
| ALR001 | Alert starts when two T3 groups start 3.2 to 5.0 s apart. |
| ALR002 | Alert starts when two T4 groups start 4.5 to 7.5 s apart. |
| ALR003 | Alert ends when no group comes for 15 s and the alert lasted at least 60 s. |
| ALR004 | A button press stops the outputs for 300 s. Detection continues. An alert after 300 s starts the outputs again. |
| Outputs | Light: 1 Hz for T3, 2 Hz for T4, 100 ms on (less than 3 flashes per second). Shaker: 0.5 s on, 0.5 s off. |

One group alone never starts an alert. The alert time is the time when the second group is found. For the nominal T3 pattern this is 5.0 + 4.0 + 2.5 + 1.2 = 12.7 s, so the latency is 7.7 s.

## Synthetic results

`python -m smokealert generate DIR` writes 12 WAV files of 30 s each. The alarm starts at 5.0 s at -12 dBFS, unless the table gives a different value. Each pulse has a 5 ms linear ramp at the start and at the end. Noise is Gaussian from `random.Random(seed)`.

| File | Content | Expected | Result (seed 7) |
|---|---|---|---|
| t3_3100_clean.wav | T3, 3100 Hz sine | ALERT T3 | ALERT T3 at 12.7 s |
| t3_3400_noisy.wav | T3, 3400 Hz, white noise at 10 dB SNR | ALERT T3 | ALERT T3 at 12.7 s |
| t3_520_square.wav | T3, 520 Hz square wave | ALERT T3 | ALERT T3 at 12.7 s |
| t3_jitter.wav | T3, each on/off time times a random factor 0.85 to 1.15 | ALERT T3 | ALERT T3 at 12.3 s |
| t3_far.wav | T3 at -40 dBFS, noise at -60 dBFS | ALERT T3 | ALERT T3 at 12.7 s |
| t3_dropout.wav | T3, the second ON of cycle 2 removed | ALERT T3 (later) | ALERT T3 at 20.7 s |
| t4_co.wav | T4, 3100 Hz | ALERT T4 | ALERT T4 at 15.5 s |
| continuous_tone.wav | 3100 Hz for 20 s | no alert | no alert |
| appliance_beeps.wav | 3 beeps, 0.25 s on / 0.25 s off, 3000 Hz, one time | no alert | no alert |
| t3_single_group.wav | one T3 group, then silence | no alert | no alert |
| music_like.wav | random 2-note chords 200 to 4000 Hz, notes 0.1 to 1.0 s | no alert | no alert |
| speech_like.wav | noise bursts, band 300 to 3000 Hz, 0.2 s syllables | no alert | no alert |

During development, the full set also gave the expected result for seeds 1 to 30. These are synthetic signals only. They do not show how the detector works in a real room.

## Firmware and wiring

`firmware/code.py` is for CircuitPython 9 or later.

1. Copy the `smokealert/` folder and `firmware/code.py` to the CIRCUITPY drive.
2. Set the pin names at the top of `code.py` for your board.
3. Connect power and look for the self-test: one flash and one shake.

The firmware reads 256 samples at 16000 Hz with `analogbufio.BufferedIn`. It uses `ulab.numpy.fft` when the board has it. If not, it uses the core FFT. Then it runs the same core chain as the desktop tool. It prints `OVERRUN` when one frame takes more than 16 ms. While idle, it gives one short blink every 60 s. The board does not record or store audio.

Wiring (5 V DC only):

- Power: a USB power bank into the board USB port. Use 5 V DC only.
- Microphone: an electret microphone amplifier board. Output to `MIC_PIN` (an analog pin), plus 3.3 V and ground.
- Light: a bright LED with its series resistor, switched by an NPN transistor. A base resistor connects the transistor to `LIGHT_PIN`.
- Shaker: a 5 V vibration motor, switched by a logic-level N-channel MOSFET on `SHAKER_PIN`. Put a flyback diode across the motor.
- Button: a push button from `BUTTON_PIN` to ground. The firmware uses the internal pull-up.

CAUTION: Put the flyback diode across the motor. Without it, the motor can damage the MOSFET and the board.

## What listed alarms meet

Listed smoke alarms are tested to UL 217 (10th edition). Their alarm sound uses the T3 pattern. This design claims none of these requirements. It is not a smoke alarm and it is not a replacement for one.

References:

1. CPSC staff report CPSC-ES-0505, "Smoke Alarm Audibility", September 2005, section 2.3 and Figure 5: T3 = 0.5 s on, 0.5 s off, three times, then 1.5 s off. Horns are typically 3000 to 4000 Hz.
2. ANSI/ASA S3.41-2015 (R2025) and ISO 8201:2017: the audible emergency evacuation (T3) signal. The tolerances in this project were not read from these documents.
3. UL 217, Smoke Alarms, 10th edition.
4. NFPA 72, National Fire Alarm and Signaling Code, 2025 edition: the 520 Hz low-frequency signal and the temporal-four CO pattern. The 0.1 s T4 pulse time comes from a product manual only and is not verified.
5. W3C WCAG 2.2, SC 2.3.1 Three Flashes or Below Threshold.

## Human verification status

No item below is done. A person must do all of them before this repository is public.

- [ ] Bench test with at least two listed smoke alarms (one 3 kHz type, one 520 Hz type if available) at 1 m, 3 m, and through a closed door. Record the detection latency for 10 trials each.
- [ ] False-alert check: 8 h of normal household sound (TV, kitchen, appliance beeps). Record the alerts.
- [ ] Compare the T3 tolerances and the T4 timing with the current standards text (references 2 and 4).
- [ ] Firmware: no `OVERRUN` in 1 h on the chosen board. A real alarm at 3 m reads -30 to -6 dBFS.
- [ ] The light is visible from the bed in daylight. The shaker wakes a test sleeper. The parts stay cool after 30 min.
- [ ] Power: the unit runs 24 h on the chosen USB power bank. The low-battery behavior is clear to the user.

## Limits

- Input must be 16 kHz mono 16-bit PCM WAV. The tool does not resample.
- The tool does not sense smoke. It only listens for an alarm sound.
- Voice alarms and alarms with other patterns are not found.
- A loud tone pattern from a TV or a phone can give a false alert.
- A closed door, distance, or loud noise can make the tool miss an alarm.
- The pure Python FFT can be too slow for some boards. Watch for `OVERRUN`.
- On the board, the alert clock is audio time (16 ms per frame), not wall time.
- No radio, Wi-Fi, cloud, or phone app.

## Data

All data is synthetic. The WAV files come from `smokealert/synth.py`. No real recordings are in this repository.

## License

MIT. See `LICENSE`.
