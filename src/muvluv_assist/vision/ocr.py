"""Cropped RapidOCR wrapper with tiny-crop upscaling, optional CLAHE, and value parsers."""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from rapidocr import RapidOCR

from muvluv_assist.vision.roi import Box

_TINY_CROP_HEIGHT = 40
_INT_PATTERN = re.compile(r"\d+(?:,\d{3})*")
_RATIO_PATTERN = re.compile(r"(\d+)\s*/\s*(\d+)")

_engine_lock = threading.Lock()
_engine: RapidOCR | None = None


@dataclass(frozen=True)
class OcrLine:
    """Single detected text line inside a cropped ROI."""

    text: str
    score: float
    box: Box


def _get_engine() -> RapidOCR:
    """Return the lazily initialized process-wide CPU ONNX RapidOCR instance."""
    global _engine
    if _engine is None:
        with _engine_lock:
            if _engine is None:
                _engine = RapidOCR(
                    params={
                        "Global.log_level": "error",
                        "Global.use_cls": False,
                        "Det.limit_type": "max",
                        "Det.limit_side_len": 640,
                        "EngineConfig.onnxruntime.enable_cpu_mem_arena": True,
                    }
                )
    return _engine


def parse_int(text: str) -> int | None:
    """Extract the first integer (supporting comma grouping and leading zeros) from `text`."""
    match = _INT_PATTERN.search(text)
    if match is None:
        return None
    return int(match.group(0).replace(",", ""))


def parse_ratio(text: str) -> str | None:
    """Extract the first `X/Y` ratio string from `text`."""
    match = _RATIO_PATTERN.search(text)
    if match is None:
        return None
    return f"{match.group(1)}/{match.group(2)}"


def _normalize_bgr(crop: np.ndarray) -> np.ndarray:
    if crop.ndim < 2 or crop.shape[0] <= 0 or crop.shape[1] <= 0:
        raise ValueError(f"Expected non-empty 2D/3D image crop, got shape {crop.shape!r}")
    if crop.ndim == 2:
        bgr = cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
    elif crop.shape[2] == 3:
        bgr = crop
    elif crop.shape[2] > 3:
        bgr = crop[:, :, :3]
    else:
        raise ValueError(f"Unsupported channel count in crop shape {crop.shape!r}")
    return np.ascontiguousarray(bgr, dtype=np.uint8)


def _to_box(raw_quad: Any, width: int, height: int, scale: float) -> Box:
    if raw_quad is None:
        return Box(0, 0, width, height)
    pts = np.asarray(raw_quad, dtype=np.float32)
    if pts.ndim != 2 or pts.shape[0] == 0 or pts.shape[1] < 2:
        return Box(0, 0, width, height)
    xs = pts[:, 0] / scale
    ys = pts[:, 1] / scale
    x1 = max(0, min(int(np.floor(xs.min())), width - 1))
    y1 = max(0, min(int(np.floor(ys.min())), height - 1))
    x2 = max(x1 + 1, min(int(np.ceil(xs.max())), width))
    y2 = max(y1 + 1, min(int(np.ceil(ys.max())), height))
    return Box(x1, y1, x2, y2)


class OcrEngine:
    """Cropped ROI OCR helper backed by a lazy CPU RapidOCR singleton."""

    def __init__(self, engine: Any | None = None) -> None:
        self._custom_engine = engine
        self._clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))

    def _prepare(self, bgr_crop: np.ndarray, enhance: bool) -> tuple[np.ndarray, float, int, int]:
        img = _normalize_bgr(bgr_crop)
        orig_h, orig_w = img.shape[:2]
        scale = 1.0
        if orig_h < _TINY_CROP_HEIGHT:
            img = cv2.resize(img, None, fx=2.0, fy=2.0, interpolation=cv2.INTER_CUBIC)
            scale = 2.0
        if enhance:
            lab = cv2.cvtColor(img, cv2.COLOR_BGR2LAB)
            l_chan, a_chan, b_chan = cv2.split(lab)
            l_chan = self._clahe.apply(l_chan)
            img = cv2.cvtColor(cv2.merge((l_chan, a_chan, b_chan)), cv2.COLOR_LAB2BGR)
        return img, scale, orig_w, orig_h

    def read_lines(self, bgr_crop: np.ndarray, enhance: bool = True) -> list[OcrLine]:
        """Run OCR on `bgr_crop` and return detected `OcrLine` items in crop coordinates."""
        prepared, scale, orig_w, orig_h = self._prepare(bgr_crop, enhance=enhance)
        engine = self._custom_engine if self._custom_engine is not None else _get_engine()
        result = engine(prepared)
        if result is None or not getattr(result, "txts", None):
            return []

        txts = result.txts
        scores = getattr(result, "scores", None)
        boxes = getattr(result, "boxes", None)
        lines: list[OcrLine] = []
        for idx, raw_txt in enumerate(txts):
            text = str(raw_txt).strip()
            if not text:
                continue
            score = float(scores[idx]) if scores is not None and idx < len(scores) else 0.0
            raw_box = boxes[idx] if boxes is not None and idx < len(boxes) else None
            lines.append(OcrLine(text=text, score=score, box=_to_box(raw_box, orig_w, orig_h, scale)))
        return lines

    def read_text(self, bgr_crop: np.ndarray, enhance: bool = True) -> str:
        """Return space-joined OCR text from `bgr_crop`."""
        return " ".join(line.text for line in self.read_lines(bgr_crop, enhance=enhance))

    def read_int(self, bgr_crop: np.ndarray) -> int | None:
        """Read an integer from `bgr_crop`, trying unenhanced crop first to avoid icon artifacts."""
        raw_val = parse_int(self.read_text(bgr_crop, enhance=False))
        if raw_val is not None:
            return raw_val
        return parse_int(self.read_text(bgr_crop, enhance=True))

    def read_ratio(self, bgr_crop: np.ndarray, enhance: bool = True) -> str | None:
        """Read a `X/Y` ratio string from `bgr_crop`."""
        return parse_ratio(self.read_text(bgr_crop, enhance=enhance))
