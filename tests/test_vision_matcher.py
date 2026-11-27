from pathlib import Path

import cv2
import numpy as np
import pytest

from muvluv_assist.vision.matcher import (
    classify_button_color,
    has_close_x_top_right,
    has_pink_cta_bottom_right,
    has_skip_button,
    is_transition_frame,
)
from muvluv_assist.vision.roi import BOTTOM_RIGHT_CTA_BOX, COMBAT_SKIP_BOX, Box


def _find_capture_dir() -> Path:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "explore_captures" / "run_20261127_083507"
        if candidate.is_dir():
            return candidate
    raise AssertionError("Could not locate explore_captures/run_20261127_083507")


def _load_frame(prefix: str) -> np.ndarray:
    cap_dir = _find_capture_dir()
    matches = sorted(cap_dir.glob(f"{prefix}_*.png"))
    assert matches, f"Missing capture frame with prefix {prefix}"
    bgr = cv2.imread(str(matches[0]), cv2.IMREAD_COLOR)
    assert bgr is not None
    return bgr


def test_synthetic_button_colors_and_transition_guards():
    canvas = np.zeros((1013, 1920, 3), dtype=np.uint8)
    box = Box(100, 100, 300, 160)

    # BGR colors
    canvas[100:160, 100:300] = (145, 70, 250)  # pink
    assert classify_button_color(canvas, box) == "pink"

    canvas[100:160, 100:300] = (50, 126, 253)  # orange
    assert classify_button_color(canvas, box) == "orange"

    canvas[100:160, 100:300] = (185, 176, 22)  # cyan
    assert classify_button_color(canvas, box) == "cyan"

    canvas[100:160, 100:300] = (235, 235, 235)  # white
    assert classify_button_color(canvas, box) == "white"

    canvas[100:160, 100:300] = (68, 49, 85)  # dark maroon disabled
    assert classify_button_color(canvas, box) == "disabled"

    canvas[100:160, 100:300] = (120, 40, 20)  # deep cave blue
    assert classify_button_color(canvas, box) == "other"

    white_flash = np.full((1013, 1920, 3), 250, dtype=np.uint8)
    assert is_transition_frame(white_flash) is True

    black_frame = np.zeros((1013, 1920, 3), dtype=np.uint8)
    assert is_transition_frame(black_frame) is True


def test_real_capture_button_checks_and_skip_and_close_x():
    # frame_0093: COMBAT with cyan SKIP button
    f0093 = _load_frame("frame_0093")
    assert has_skip_button(f0093) is True
    assert classify_button_color(f0093, COMBAT_SKIP_BOX) == "cyan"
    assert is_transition_frame(f0093) is False

    # frame_0217: Tune-up Mining (pink Power-up, orange LvMAX, white Done)
    f0217 = _load_frame("frame_0217")
    mining_btn1 = Box(770, 290, 1020, 345)
    mining_btn2 = Box(1505, 290, 1755, 360)
    tuneup_done = Box(1550, 895, 1845, 975)
    assert classify_button_color(f0217, mining_btn1) == "pink"
    assert classify_button_color(f0217, mining_btn2) == "orange"
    assert classify_button_color(f0217, tuneup_done) == "white"
    assert has_pink_cta_bottom_right(f0217) is False
    assert is_transition_frame(f0217) is False

    # frame_0425: Tune-up Mining with Ore=344 (pink Power-up on btn1, orange LvMAX on btn2)
    f0425 = _load_frame("frame_0425")
    assert classify_button_color(f0425, mining_btn1) == "pink"
    assert classify_button_color(f0425, mining_btn2) == "orange"
    assert has_pink_cta_bottom_right(f0425) is False

    # frame_0426: Tune-up Mining after Ore=0 (cyan Not enough materials on uncovered btn1, pink toast below)
    f0426 = _load_frame("frame_0426")
    assert classify_button_color(f0426, mining_btn1) == "cyan"
    assert classify_button_color(f0426, mining_btn2) == "orange"

    # frame_0118: Tune-up Daily (disabled Purchase, white Done)
    f0118 = _load_frame("frame_0118")
    assert classify_button_color(f0118, mining_btn1) == "disabled"
    assert classify_button_color(f0118, tuneup_done) == "white"
    assert classify_button_color(f0118, BOTTOM_RIGHT_CTA_BOX) == "white"
    assert has_pink_cta_bottom_right(f0118) is False

    # frame_0007 (Lobby Prepare), frame_0032 (Victory Next), frame_0063 (Select Route): pink CTA
    for prefix in ("frame_0007", "frame_0032", "frame_0063"):
        frame = _load_frame(prefix)
        assert has_pink_cta_bottom_right(frame) is True
        assert classify_button_color(frame, BOTTOM_RIGHT_CTA_BOX) == "pink"

    # frame_0292: Shop Leave is white (must not false-positive as pink CTA from card 6 above it)
    f0292 = _load_frame("frame_0292")
    assert has_pink_cta_bottom_right(f0292) is False
    assert classify_button_color(f0292, BOTTOM_RIGHT_CTA_BOX) == "white"
    assert classify_button_color(f0292, Box(975, 260, 1195, 315)) == "pink"

    # frame_0430: Flash Relay Sale top-right white X; frame_0431 Purchased modal has no top-right X
    f0430 = _load_frame("frame_0430")
    f0431 = _load_frame("frame_0431")
    assert has_close_x_top_right(f0430) is True
    assert has_skip_button(f0430) is False
    assert has_close_x_top_right(f0431) is False


def test_real_capture_transition_frames_vs_settled_screens():
    # Transition frames: white battle flash (0387) and washed faded relic screen (0167)
    f0387 = _load_frame("frame_0387")
    f0167 = _load_frame("frame_0167")
    assert is_transition_frame(f0387) is True
    assert is_transition_frame(f0167) is True

    # Settled screens must NOT trigger transition guard (even with prev_bgr passed)
    settled_prefixes = (
        "frame_0001",
        "frame_0003",
        "frame_0007",
        "frame_0009",
        "frame_0032",
        "frame_0034",
        "frame_0063",
        "frame_0093",
        "frame_0116",
        "frame_0118",
        "frame_0189",
        "frame_0217",
        "frame_0240",
        "frame_0280",
        "frame_0281",
        "frame_0283",
        "frame_0292",
        "frame_0425",
        "frame_0426",
        "frame_0430",
        "frame_0431",
    )
    prev = f0387
    for prefix in settled_prefixes:
        frame = _load_frame(prefix)
        assert is_transition_frame(frame) is False, f"{prefix} falsely flagged as transition"
        assert is_transition_frame(frame, prev_bgr=prev) is False, (
            f"{prefix} falsely flagged with prev_bgr"
        )
        prev = frame
