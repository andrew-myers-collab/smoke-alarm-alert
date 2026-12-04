"""Expected result for each synthetic file: the alert kind, or None for no alert."""

EXPECTED = {
    "t3_3100_clean.wav": "T3",
    "t3_3400_noisy.wav": "T3",
    "t3_520_square.wav": "T3",
    "t3_jitter.wav": "T3",
    "t3_far.wav": "T3",
    "t3_dropout.wav": "T3",
    "t4_co.wav": "T4",
    "continuous_tone.wav": None,
    "appliance_beeps.wav": None,
    "t3_single_group.wav": None,
    "music_like.wav": None,
    "speech_like.wav": None,
}

LATENCY_GOAL_S = 10.0
