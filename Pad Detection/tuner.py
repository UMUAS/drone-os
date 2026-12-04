"""Threshold tuning functions for optimizing HSV color detection."""

import cv2
import numpy as np
from config import hue_min, hue_max, saturation_min, brightness_min
from detection import smooth_blue_mask, find_ellipse


def _score_mask(mask, height, width):
    """Score a mask based on how well it fits an ellipse.
    
    Scoring considers:
    - Overlap between detected contour and fitted ellipse
    - Roundness of the ellipse (rewards circular shapes)
    
    Returns a score between 0.0 and 1.0.
    """
    x, y, w, h = cv2.boundingRect(mask)
    if not w or not h:
        return 0.0
    
    # Determine margin based on frame size
    kernel_size = max(3, int(min(height, width) * 0.05) | 1)
    margin = 2 + kernel_size - 1
    left, top = max(0, x - margin), max(0, y - margin)
    right, bottom = min(width, x + w + margin), min(height, y + h + margin)
    
    # Smooth the mask (apply morphology)
    if left == 0 and top == 0 and right == width and bottom == height:
        mask = smooth_blue_mask(mask, kernel_size)
    else:
        smoothed = np.zeros_like(mask)
        smoothed[top:bottom, left:right] = smooth_blue_mask(
            mask[top:bottom, left:right], kernel_size
        )
        mask = smoothed
    
    # Find ellipse in the smoothed mask
    ellipse = find_ellipse(mask)
    if ellipse is None:
        return 0.0
    
    # Verify ellipse center is within bounds
    (center_x, center_y), (axis1, axis2), _ = ellipse
    x, y = round(center_x), round(center_y)
    if not (0 <= x < width and 0 <= y < height):
        return 0.0

    # Score based on ellipse fit quality and roundness
    _, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    component = labels[y, x]
    if component == 0:
        return 0.0
    
    ellipse_mask = np.zeros_like(mask)
    cv2.ellipse(ellipse_mask, ellipse, 255, cv2.FILLED)
    
    overlap = np.count_nonzero((labels == component) & (ellipse_mask != 0))
    union = int(stats[component, cv2.CC_STAT_AREA]) + np.count_nonzero(ellipse_mask) - overlap
    roundness = min(axis1, axis2) / max(axis1, axis2)
    
    # Combine overlap ratio (85% weight) with roundness bonus (15% weight)
    return (overlap / union) * (0.75 + 0.25 * roundness)


def recommend_color_thresholds(frame, thresholds=None):
    """Recommend HSV thresholds by testing candidates and scoring results.
    
    Uses a two-stage search:
    1. Test starting points to find a good initial guess
    2. Refine each parameter individually with a grid search
    
    Returns a thresholds dict or None if no good thresholds found.
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    height, width = frame.shape[:2]
    scores = {}

    def ellipse_score(settings):
        """Score a threshold setting, caching results to avoid duplicate work."""
        min_hue, max_hue, saturation, brightness = settings
        lower = np.array([min_hue, saturation, brightness], dtype=np.uint8)
        upper = np.array([max_hue, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
        
        # Different thresholds often produce identical masks; cache results
        key = np.packbits(mask).tobytes()
        if key not in scores:
            scores[key] = _score_mask(mask, height, width)
        return scores[key]

    best = None
    best_score = 0.5
    if thresholds is None:
        thresholds = {
            "hue_min": hue_min, "hue_max": hue_max,
            "saturation_min": saturation_min, "brightness_min": brightness_min
        }
    
    # Stage 1: Try multiple starting points
    starting_points = [
        (thresholds["hue_min"], thresholds["hue_max"],
         thresholds["saturation_min"], thresholds["brightness_min"]),
        (70, 130, 50, 50), (100, 160, 50, 50), (90, 140, 20, 20),
        (90, 140, 50, 50), (90, 140, 120, 150), (90, 140, 120, 200),
        (100, 160, 150, 100), (70, 130, 150, 100),
    ]
    for settings in starting_points:
        score = ellipse_score(settings)
        if score > best_score:
            best, best_score = settings, score

    if best is None:
        return None

    # Stage 2: Refine each parameter individually with grid search
    choices = (
        (50, 60, 70, 80, 90, 100, 110, 120),  # hue_min candidates
        (100, 110, 120, 130, 140, 150, 160, 170, 179),  # hue_max candidates
        (20, 35, 50, 73, 85, 100, 115, 130, 145, 160, 180, 200, 220),  # saturation
        (20, 35, 50, 75, 100, 125, 150, 165, 180, 200, 215, 225, 240),  # brightness
    )
    for index, values in enumerate(choices):
        for value in values:
            candidate = list(best)
            candidate[index] = value
            if candidate[0] > candidate[1]:  # Skip if hue_min > hue_max
                continue
            score = ellipse_score(candidate)
            if score > best_score:
                best, best_score = tuple(candidate), score

    return {
        "hue_min": best[0],
        "hue_max": best[1],
        "saturation_min": best[2],
        "brightness_min": best[3],
    }


def aggressive_tune_thresholds(frame, thresholds=None):
    """Aggressively search for thresholds when normal tuning fails.
    
    Uses a more exhaustive search with:
    - Expanded starting points with wider parameter ranges
    - Finer granularity grid search
    - Fine-tuning pass around the best candidate
    
    Returns a thresholds dict or None if no good thresholds found.
    """
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    height, width = frame.shape[:2]
    scores = {}

    def ellipse_score(settings):
        """Score a threshold setting with result caching."""
        min_hue, max_hue, saturation, brightness = settings
        lower = np.array([min_hue, saturation, brightness], dtype=np.uint8)
        upper = np.array([max_hue, 255, 255], dtype=np.uint8)
        mask = cv2.inRange(hsv, lower, upper)
        
        key = np.packbits(mask).tobytes()
        if key not in scores:
            scores[key] = _score_mask(mask, height, width)
        return scores[key]

    best = None
    best_score = 0.5
    if thresholds is None:
        thresholds = {
            "hue_min": hue_min, "hue_max": hue_max,
            "saturation_min": saturation_min, "brightness_min": brightness_min
        }
    
    # Expanded starting points with more aggressive ranges
    starting_points = [
        (thresholds["hue_min"], thresholds["hue_max"],
         thresholds["saturation_min"], thresholds["brightness_min"]),
        (60, 140, 30, 20), (70, 150, 20, 10), (80, 160, 40, 30),
        (90, 170, 60, 40), (50, 130, 50, 50), (100, 170, 100, 100),
        (90, 140, 20, 20), (90, 140, 50, 50), (90, 140, 120, 150),
        (90, 140, 120, 200), (100, 160, 150, 100), (70, 130, 150, 100),
        (110, 180, 80, 60), (60, 120, 60, 80), (75, 155, 90, 70),
    ]
    for settings in starting_points:
        score = ellipse_score(settings)
        if score > best_score:
            best, best_score = settings, score

    if best is None:
        return None

    # Finer grid search with broader parameter ranges
    hue_values = (30, 40, 50, 60, 70, 80, 90, 100, 110, 120, 130, 140, 150, 160, 170, 179)
    max_hue_values = (80, 100, 120, 130, 140, 150, 160, 170, 180, 179)
    sat_values = (5, 15, 25, 35, 45, 55, 65, 75, 85, 95, 110, 130, 150, 180, 220)
    brightness_values = (5, 15, 25, 35, 50, 75, 100, 125, 150, 165, 180, 200, 215, 225, 240)
    
    # Test each parameter independently
    for hue in hue_values:
        candidate = list(best)
        candidate[0] = hue
        if candidate[0] > candidate[1]:
            continue
        score = ellipse_score(tuple(candidate))
        if score > best_score:
            best, best_score = tuple(candidate), score

    for max_hue in max_hue_values:
        candidate = list(best)
        candidate[1] = max_hue
        if candidate[0] > candidate[1]:
            continue
        score = ellipse_score(tuple(candidate))
        if score > best_score:
            best, best_score = tuple(candidate), score

    for sat in sat_values:
        candidate = list(best)
        candidate[2] = sat
        score = ellipse_score(tuple(candidate))
        if score > best_score:
            best, best_score = tuple(candidate), score

    for brightness in brightness_values:
        candidate = list(best)
        candidate[3] = brightness
        score = ellipse_score(tuple(candidate))
        if score > best_score:
            best, best_score = tuple(candidate), score

    # Fine-tuning: test combinations around current best
    if best:
        min_hue, max_hue, sat, brightness = best
        for dh in [-5, -3, 0, 3, 5]:
            for ds in [-10, -5, 0, 5, 10]:
                for db in [-10, -5, 0, 5, 10]:
                    candidate = (min_hue + dh, max_hue, sat + ds, brightness + db)
                    # Clamp values to valid ranges
                    candidate = (
                        max(0, min(179, candidate[0])),
                        max(candidate[0], min(179, candidate[1])),
                        max(0, min(255, candidate[2])),
                        max(0, min(255, candidate[3]))
                    )
                    if candidate[0] <= candidate[1]:
                        score = ellipse_score(candidate)
                        if score > best_score:
                            best, best_score = candidate, score

    return {
        "hue_min": best[0],
        "hue_max": best[1],
        "saturation_min": best[2],
        "brightness_min": best[3],
    }
