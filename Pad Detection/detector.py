"""Landing pad detection and webcam interface."""

import cv2
import config
from detection import get_circle_location
from tuner import recommend_color_thresholds, aggressive_tune_thresholds
from config import REFERENCE_POINT


def detect_landing_pad(frame, update_tuning=False):
    """Detect the blue landing pad in a frame.
    
    Args:
        frame: BGR image from the webcam.
        update_tuning: If True, search for better color thresholds before detection.
    
    Returns:
        (radius, (x_offset, y_offset), found) where:
        - radius: Normalized radius (or None)
        - (x_offset, y_offset): Normalized position offsets from reference point (or None)
        - found: Boolean indicating successful detection
    """
    # Try normal tuning if requested
    if update_tuning:
        recommendation = recommend_color_thresholds(frame, config._thresholds)
        if recommendation is not None:
            config._thresholds = recommendation
        else:
            # If normal tuning fails, try aggressive tuning
            recommendation = aggressive_tune_thresholds(frame, config._thresholds)
            if recommendation is not None:
                config._thresholds = recommendation
    
    # Attempt detection with current thresholds
    location = get_circle_location(frame, config._thresholds)
    
    if location is None:
        return None, None, False
    
    position, radius = location
    return radius, position, True


def run_webcam_demo():
    """Run webcam detector demo.
    
    Controls:
    - 'q': quit
    - 't': tune thresholds on next frame
    - Automatic tuning every 30 frames
    """
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)
    try:
        if not cap.isOpened():
            raise SystemExit(
                "Could not open webcam. Try changing 0 to 1 or close other apps using it."
            )

        print("Webcam detector started")
        print("  Press 't' to manually tune thresholds")
        print("  Press 'q' to quit")
        print("  Auto-tuning every 30 frames")
        
        frame_count = 0
        tune_next_frame = False
        
        while True:
            ok, frame = cap.read()
            if not ok:
                raise SystemExit("Failed to read a frame from the webcam.")

            frame_count += 1
            update_tuning = tune_next_frame or frame_count % 30 == 0
            tune_next_frame = False
            
            # Detect landing pad
            radius, position, found = detect_landing_pad(frame, update_tuning)
           
            # Draw detection results on frame
            if found:
                height, width = frame.shape[:2]
                x, y = position
                center = (round((x + REFERENCE_POINT[0]) * width),
                          round((y + REFERENCE_POINT[1]) * height))
                pixel_radius = round(radius * min(width, height))
                cv2.circle(frame, center, pixel_radius, (0, 255, 0), 2)
                label = f"Offset: ({x:+.3f}, {y:+.3f})  Radius: {radius:.3f}"
            else:
                label = "No landing pad detected"

            cv2.putText(frame, label, (10, 25), cv2.FONT_HERSHEY_SIMPLEX,
                        0.6, (0, 255, 0), 2)
            cv2.imshow("Landing Pad Detector", frame)
            
            # Handle user input
            key = cv2.waitKey(1) & 0xFF
            if key == ord("q"):
                break
            if key == ord("t"):
                tune_next_frame = True
    finally:
        cap.release()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    run_webcam_demo()

