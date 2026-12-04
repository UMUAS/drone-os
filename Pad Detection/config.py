"""Configuration and constants for landing pad detection."""

import numpy as np

# Default HSV color thresholds for blue detection
hue_min = 90
hue_max = 140
saturation_min = 73
brightness_min = 150

# Reference point for normalization (center of frame)
REFERENCE_POINT = (0.5, 0.5)

# Pre-computed HSV bounds using default thresholds
LOWER_BLUE = np.array([hue_min, saturation_min, brightness_min], dtype=np.uint8)
UPPER_BLUE = np.array([hue_max, 255, 255], dtype=np.uint8)

# Mutable thresholds that get tuned at runtime
_thresholds = {
    "hue_min": hue_min,
    "hue_max": hue_max,
    "saturation_min": saturation_min,
    "brightness_min": brightness_min,
}
