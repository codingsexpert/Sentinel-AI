from __future__ import annotations

from typing import Any


def apply_privacy_blur(image: Any, regions: list[tuple[float, float, float, float]] | None = None):
    """Privacy-by-design blur helper (blurs configured/top head regions; never identifies anyone).

    Gracefully returns the original image if OpenCV is unavailable in minimal CI environments.
    """
    if image is None or not regions:
        return image, False
    try:
        import cv2  # type: ignore[import-not-found]
    except ImportError:
        return image, False

    h, w = image.shape[:2]
    blurred = image.copy()
    for x1, y1, x2, y2 in regions:
        px1, py1 = max(0, int(x1 * w)), max(0, int(y1 * h))
        px2, py2 = min(w, int(x2 * w)), min(h, int(y2 * h))
        if px2 <= px1 or py2 <= py1:
            continue
        roi = blurred[py1:py2, px1:px2]
        blurred[py1:py2, px1:px2] = cv2.GaussianBlur(roi, (31, 31), 0)
    return blurred, True
