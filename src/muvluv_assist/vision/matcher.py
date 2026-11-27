"""OpenCV button color classification, widget detectors, and transition/fade guard."""

from __future__ import annotations

from typing import Literal

import cv2
import numpy as np

from muvluv_assist.vision.roi import (
    BOTTOM_RIGHT_CTA_BOX,
    COMBAT_SKIP_BOX,
    PROMO_CLOSE_X,
    Box,
    crop_canonical,
)

ButtonColor = Literal["pink", "orange", "cyan", "white", "disabled", "other"]

_CLOSE_X_BOX = Box(
    PROMO_CLOSE_X[0] - 25,
    PROMO_CLOSE_X[1] - 25,
    PROMO_CLOSE_X[0] + 25,
    PROMO_CLOSE_X[1] + 25,
)
_CENTER_CONTRAST_BOX = Box(200, 190, 1720, 760)


def _as_bgr3(img: np.ndarray) -> np.ndarray:
    if img.ndim != 3 or img.shape[0] <= 0 or img.shape[1] <= 0 or img.shape[2] < 3:
        raise ValueError(f"Expected HxWx3 BGR image, got shape {img.shape!r}")
    return img[:, :, :3] if img.shape[2] > 3 else img


def classify_button_color(bgr: np.ndarray, box: Box) -> ButtonColor:
    """Classify the dominant UI button color inside `box` (canonical 1920x1013 coordinates)."""
    crop = _as_bgr3(crop_canonical(bgr, box))
    b = crop[:, :, 0].astype(np.int16)
    g = crop[:, :, 1].astype(np.int16)
    r = crop[:, :, 2].astype(np.int16)
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    s = hsv[:, :, 1]
    v = hsv[:, :, 2]

    # Chromatic / dark-maroon button masks evaluated before neutral white so a pink button
    # inside a white container (e.g., BOTTOM_RIGHT_CTA_BOX on Lobby/Victory) resolves to "pink".
    candidates: tuple[tuple[ButtonColor, float, np.ndarray], ...] = (
        ("pink", 0.20, (r > 170) & (b > 90) & ((r - g) > 40) & ((b - g) > 15)),
        ("orange", 0.25, (r > 190) & (g >= 70) & (g <= 190) & (b < 100) & ((r - b) > 110)),
        ("cyan", 0.25, (b > 145) & (g > 125) & (r < 70) & ((b - r) > 80) & ((g - r) > 65)),
        (
            "disabled",
            0.30,
            (r >= 40) & (r <= 135) & (g < 75) & ((r - g) >= 15) & ((b - g) >= 5) & (v < 140),
        ),
    )

    best_label: ButtonColor | None = None
    best_ratio = 0.0
    for label, threshold, mask in candidates:
        ratio = float(mask.mean())
        if ratio >= threshold and ratio > best_ratio:
            best_label = label
            best_ratio = ratio
    if best_label is not None:
        return best_label

    white_ratio = float(((v > 200) & (s < 55)).mean())
    if white_ratio >= 0.40:
        return "white"
    return "other"


def has_pink_cta_bottom_right(bgr: np.ndarray) -> bool:
    """Return True when a pink CTA button (`Prepare`, `Explore`, `Next`, `Select Route`) is present."""
    return classify_button_color(bgr, BOTTOM_RIGHT_CTA_BOX) == "pink"


def has_skip_button(bgr: np.ndarray) -> bool:
    """Return True when the top-right cyan `SKIP` button is visible in combat."""
    return classify_button_color(bgr, COMBAT_SKIP_BOX) == "cyan"


def has_close_x_top_right(bgr: np.ndarray) -> bool:
    """Return True when the promo overlay white `X` icon is visible around `PROMO_CLOSE_X`."""
    crop = _as_bgr3(crop_canonical(bgr, _CLOSE_X_BOX))
    gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
    bright_white = float(
        ((crop[:, :, 0] > 230) & (crop[:, :, 1] > 230) & (crop[:, :, 2] > 230)).mean()
    )
    dark_backdrop = float((gray < 140).mean())
    return 0.10 <= bright_white <= 0.60 and dark_backdrop >= 0.35 and float(gray.std()) >= 50.0


def is_transition_frame(bgr: np.ndarray, prev_bgr: np.ndarray | None = None) -> bool:
    """Return True for all-white flashes, blank frames, or washed low-contrast fade frames."""
    img = _as_bgr3(bgr)
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    full_mean = float(gray.mean())
    full_std = float(gray.std())

    if full_mean > 242.0 or full_mean < 12.0 or full_std < 18.0:
        return True

    center_std = float(crop_canonical(gray, _CENTER_CONTRAST_BOX).std())
    if full_std < 38.0 and center_std < 30.0:
        return True

    if prev_bgr is not None and prev_bgr.shape == bgr.shape:
        prev_gray = cv2.cvtColor(_as_bgr3(prev_bgr), cv2.COLOR_BGR2GRAY)
        if abs(full_mean - float(prev_gray.mean())) > 80.0 and full_std < 45.0:
            return True

    return False
