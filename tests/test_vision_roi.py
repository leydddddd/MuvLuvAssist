import numpy as np
from PIL import Image
import pytest

from muvluv_assist.vision.roi import (
    BOTTOM_NAV_QUEST_PT,
    BOTTOM_RIGHT_CTA_BOX,
    CANONICAL_SIZE,
    COMBAT_SKIP_BOX,
    EVENT_CHOICE_BOXES,
    HEADER_TITLE_BOX,
    LOBBY_ARROW_LEFT_PT,
    LOBBY_ARROW_RIGHT_PT,
    LOBBY_PREPARE_PT,
    ORE_PILL_BOX,
    PREP_EXPLORE_PT,
    PROGRESS_BOX,
    PROMO_CLOSE_X,
    PROMO_OK_CENTER,
    QUEST_MAZE_DIVE_PT,
    RELIC_CARD_BOXES,
    ROUTE_BAND_Y,
    ROUTE_SELECT_BTN_PT,
    SHOP_CARD_BOXES,
    START_AREA_DIGITS_BOX,
    SUPPORT_LEAVE_PT,
    TOP_LEFT_BADGE_BOX,
    TUNEUP_CARD_SLOTS,
    TUNEUP_DAILY_LIMIT_BOX,
    TUNEUP_DONE_PT,
    TUNEUP_MULT_CYCLE_PT,
    TUNEUP_MULT_TEXT_BOX,
    TUNEUP_SUBTAB_PTS,
    TUNEUP_TAB_PTS,
    Box,
    crop_canonical,
    pil_to_bgr,
    scale_box,
    scale_point,
)


def test_canonical_size_and_box_center():
    assert CANONICAL_SIZE == (1920, 1013)
    b = Box(100, 200, 300, 400)
    assert b.center == (200, 300)


def test_required_rois_and_points_in_canonical_bounds():
    w, h = CANONICAL_SIZE
    assert BOTTOM_RIGHT_CTA_BOX == Box(1530, 800, 1845, 985)
    assert COMBAT_SKIP_BOX == Box(1715, 65, 1890, 128)
    assert PROMO_CLOSE_X == (1805, 65)
    assert PROMO_OK_CENTER == (960, 900)
    assert BOTTOM_NAV_QUEST_PT == (1158, 953)
    assert QUEST_MAZE_DIVE_PT == (1577, 400)
    assert LOBBY_ARROW_LEFT_PT == (990, 355)
    assert LOBBY_ARROW_RIGHT_PT == (1825, 355)
    assert LOBBY_PREPARE_PT == (1720, 830)
    assert PREP_EXPLORE_PT == (1728, 942)
    assert ROUTE_SELECT_BTN_PT == (1697, 924)
    assert SUPPORT_LEAVE_PT == (1760, 930)
    assert TUNEUP_MULT_TEXT_BOX == Box(1640, 148, 1790, 198)
    assert TUNEUP_MULT_CYCLE_PT == (1805, 175)
    assert TUNEUP_DONE_PT == (1755, 931)
    assert TUNEUP_TAB_PTS == {
        "Daily": (105, 315),
        "Type Gear": (105, 435),
        "Mining": (105, 595),
        "Artifacts": (105, 670),
    }
    assert tuple(TUNEUP_SUBTAB_PTS) == ((400, 175), (620, 175), (840, 175), (1055, 175))

    assert len(RELIC_CARD_BOXES) == 3
    assert len(EVENT_CHOICE_BOXES) == 2
    assert len(SHOP_CARD_BOXES) == 6
    assert len(TUNEUP_CARD_SLOTS) == 6
    assert len(ROUTE_BAND_Y) == 2
    assert 0 <= ROUTE_BAND_Y[0] < ROUTE_BAND_Y[1] <= h

    all_boxes = [
        HEADER_TITLE_BOX,
        TOP_LEFT_BADGE_BOX,
        PROGRESS_BOX,
        ORE_PILL_BOX,
        START_AREA_DIGITS_BOX,
        BOTTOM_RIGHT_CTA_BOX,
        COMBAT_SKIP_BOX,
        TUNEUP_MULT_TEXT_BOX,
        TUNEUP_DAILY_LIMIT_BOX,
        *RELIC_CARD_BOXES,
        *EVENT_CHOICE_BOXES,
        *SHOP_CARD_BOXES,
        *TUNEUP_CARD_SLOTS,
    ]
    for box in all_boxes:
        assert isinstance(box, Box)
        assert 0 <= box.x1 < box.x2 <= w
        assert 0 <= box.y1 < box.y2 <= h


@pytest.mark.parametrize("size", [(1280, 675), (800, 422)])
def test_scale_point_and_box_clamp_within_bounds(size):
    w, h = size
    assert scale_point((0, 0), size) == (0, 0)
    assert scale_point((-25, -10), size) == (0, 0)
    assert scale_point(CANONICAL_SIZE, size) == (w - 1, h - 1)
    assert scale_point((5000, 5000), size) == (w - 1, h - 1)

    if size == (1280, 675):
        assert scale_point((960, 506), size) == (640, 337)

    for box in (
        BOTTOM_RIGHT_CTA_BOX,
        COMBAT_SKIP_BOX,
        Box(0, 0, 1920, 1013),
        Box(1919, 1012, 1950, 1050),
        Box(100, 100, 101, 101),
    ):
        scaled = scale_box(box, size)
        assert 0 <= scaled.x1 < scaled.x2 <= w
        assert 0 <= scaled.y1 < scaled.y2 <= h


@pytest.mark.parametrize("bad_size", [(0, 422), (800, 0), (-10, 100)])
def test_scale_rejects_non_positive_size(bad_size):
    with pytest.raises(ValueError):
        scale_point((100, 100), bad_size)
    with pytest.raises(ValueError):
        scale_box(BOTTOM_RIGHT_CTA_BOX, bad_size)


@pytest.mark.parametrize("size", [(1280, 675), (800, 422), (64, 64)])
def test_crop_canonical_guarantees_non_empty_slice(size):
    w, h = size
    bgr = np.zeros((h, w, 3), dtype=np.uint8)
    for box in (
        COMBAT_SKIP_BOX,
        BOTTOM_RIGHT_CTA_BOX,
        TUNEUP_MULT_TEXT_BOX,
        Box(1919, 1012, 1920, 1013),
    ):
        crop = crop_canonical(bgr, box)
        assert crop.size > 0
        assert crop.shape[0] >= 1
        assert crop.shape[1] >= 1


def test_pil_to_bgr_converts_rgb_channels():
    rgb_img = Image.new("RGB", (4, 3), (10, 20, 30))
    bgr = pil_to_bgr(rgb_img)
    assert bgr.shape == (3, 4, 3)
    assert bgr.dtype == np.uint8
    assert tuple(int(v) for v in bgr[0, 0]) == (30, 20, 10)
