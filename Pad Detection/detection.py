"""Detection functions for blue landing pad."""

import cv2
import numpy as np
from config import LOWER_BLUE, UPPER_BLUE, REFERENCE_POINT


def create_blue_mask(frame, thresholds=None):
    """Select blue pixels in a BGR frame using HSV thresholds."""
    hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)
    if thresholds is None:
        return cv2.inRange(hsv, LOWER_BLUE, UPPER_BLUE)
    
    lower = np.array([thresholds["hue_min"], thresholds["saturation_min"],
                      thresholds["brightness_min"]], dtype=np.uint8)
    upper = np.array([thresholds["hue_max"], 255, 255], dtype=np.uint8)
    return cv2.inRange(hsv, lower, upper)


def smooth_blue_mask(mask, kernel_size=None):
    """Smooth the binary mask and fill enclosed holes and small gaps.
    
    Uses Gaussian blur, threshold, and morphological closing to clean up
    the blue mask and create a filled region suitable for ellipse fitting.
    """
    blurred = cv2.GaussianBlur(mask, (5, 5), 0)
    _, smoothed = cv2.threshold(blurred, 80, 255, cv2.THRESH_BINARY)

    # Determine kernel size based on frame dimensions if not provided
    if kernel_size is None:
        kernel_size = max(3, int(min(mask.shape[:2]) * 0.05) | 1)
    
    # Morphological closing to fill small gaps
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (kernel_size, kernel_size))
    smoothed = cv2.morphologyEx(smoothed, cv2.MORPH_CLOSE, kernel)
    
    # Fill contours to create solid regions
    contours, _ = cv2.findContours(smoothed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    filled = np.zeros_like(smoothed)
    cv2.drawContours(filled, contours, -1, 255, cv2.FILLED)
    return filled


def filter_blue(frame, thresholds=None):
    """Return smoothed blue mask."""
    mask = create_blue_mask(frame, thresholds)
    return smooth_blue_mask(mask)


def find_ellipse(mask):
    """Find the largest sufficiently elliptical region in the mask.
    
    Filters contours by:
    - Minimum size (axis1 >= 16, axis2 >= 4)
    - Position within frame bounds
    - Ellipse overlap ratio >= 0.85 (checks roundness)
    
    Returns the best ellipse or None if no valid ellipse found.
    """
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    height, width = mask.shape[:2]
    best = None
    best_area = 0
    
    # Pre-allocate reusable arrays for region comparison
    region = np.zeros_like(mask, dtype=np.uint8)
    ellipse_mask = np.zeros_like(mask, dtype=np.uint8)
    
    for contour in contours:
        if len(contour) < 5:  # Need at least 5 points to fit an ellipse
            continue
        
        ellipse = cv2.fitEllipse(contour)
        (x, y), (axis1, axis2), _ = ellipse
        
        # Quick rejection: check bounds and size first (before area calculation)
        if (not (0 <= x < width and 0 <= y < height) or
            max(axis1, axis2) < 16 or min(axis1, axis2) < 4):
            continue
        
        area = cv2.contourArea(contour)
        if area <= best_area:
            continue

        # Check how well the fitted ellipse matches the actual contour
        region.fill(0)
        cv2.drawContours(region, [contour], -1, 255, cv2.FILLED)
        
        ellipse_mask.fill(0)
        cv2.ellipse(ellipse_mask, ellipse, 255, cv2.FILLED)
        
        # Use bitwise operations for efficiency
        overlap = cv2.countNonZero(cv2.bitwise_and(region, ellipse_mask))
        union = cv2.countNonZero(cv2.bitwise_or(region, ellipse_mask))
        
        if union and overlap / union >= 0.85:  # High overlap indicates good fit
            best, best_area = ellipse, area
    
    return best


def ellipse_circle(ellipse):
    """Extract center (x, y) and radius from fitted ellipse."""
    if ellipse is None:
        return None
    (x, y), (axis1, axis2), _ = ellipse
    return round(x), round(y), round(max(axis1, axis2) / 2)


def find_circle(mask):
    """Find ellipse and extract circle parameters."""
    return ellipse_circle(find_ellipse(mask))


def normalized_location(circle, frame_shape):
    """Normalize circle position relative to REFERENCE_POINT.
    
    Returns:
        ((x_offset, y_offset), radius_normalized) where offsets are fractions
        of frame width/height from the reference point, and radius is normalized
        by the minimum frame dimension.
    """
    if circle is None:
        return None
    x, y, radius = circle
    height, width = frame_shape[:2]
    min_dim = min(width, height)
    return ((x / width - REFERENCE_POINT[0],
             y / height - REFERENCE_POINT[1]),
            radius / min_dim)


def get_circle_location(frame, thresholds=None):
    """Find and return normalized circle location, or None if not found."""
    mask = filter_blue(frame, thresholds)
    return normalized_location(find_circle(mask), frame.shape)
