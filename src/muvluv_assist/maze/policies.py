"""Decision policies for Maze Dive Route, Relic, Event, Shop, and Support screens."""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np

from muvluv_assist.config import EventConfig, RouteConfig, ShopConfig, SupportConfig
from muvluv_assist.maze.advisor import assess_maze_combat_risk, score_relic_text
from muvluv_assist.maze.states import ScreenState
from muvluv_assist.vision.matcher import classify_button_color, has_pink_cta_bottom_right
from muvluv_assist.vision.ocr import OcrEngine, OcrLine, parse_int
from muvluv_assist.vision.roi import (
    CANONICAL_SIZE,
    EVENT_CHOICE_BOXES,
    ORE_PILL_BOX,
    RELIC_CARD_BOXES,
    ROUTE_BAND_Y,
    SHOP_CARD_BOXES,
    SUPPORT_LEAVE_PT,
    Box,
    crop_canonical,
)

# Route column scanner & fixed vertical slot geometry (canonical 1920x1013).
_ROUTE_BANNER_BOX = Box(150, 88, 1320, 114)
_ROUTE_GLOW_BOX = Box(150, 130, 1320, 760)
_ROUTE_COL_HALF_W = 170
_ROUTE_CARD_SLOTS_Y: tuple[tuple[int, int], ...] = ((120, 322), (342, 545), (568, 770))
_ROUTE_SLOT_BANDS_Y: tuple[tuple[int, int], ...] = ((115, 332), (332, 558), (558, 775))
_SQUAD_HP_STRIP_BOX = Box(410, 880, 1180, 980)

# Relic, Event, and Support sub-ROIs / click coordinates (canonical 1920x1013).
_RELIC_TITLE_Y: tuple[int, int] = (190, 265)
_RELIC_BODY_Y: tuple[int, int] = (420, 650)
_EVENT_NEXT_PT: tuple[int, int] = (1720, 935)
_SUPPORT_OK_PT: tuple[int, int] = (1702, 947)

_SUPPORT_TYPE_CARDS: tuple[tuple[Box, Box], ...] = (
    (Box(645, 365, 965, 705), Box(650, 370, 960, 445)),
    (Box(1020, 365, 1340, 705), Box(1025, 370, 1335, 445)),
    (Box(1395, 365, 1715, 705), Box(1400, 370, 1710, 445)),
)
_SUPPORT_LIST_CARDS: tuple[tuple[Box, Box], ...] = (
    (Box(565, 145, 1195, 395), Box(910, 320, 1180, 386)),
    (Box(1215, 145, 1845, 395), Box(1555, 320, 1825, 386)),
    (Box(565, 405, 1195, 655), Box(910, 582, 1180, 648)),
    (Box(1215, 405, 1845, 655), Box(1555, 582, 1825, 648)),
)

_HP_PCT_RE = re.compile(r"(\d+)\s*%")
_POWER_RE = re.compile(r"Power\s*([\d,]+)", re.IGNORECASE)
_DISCOUNT_RE = re.compile(r"\d+\s*%?\s*OF", re.IGNORECASE)


@dataclass(frozen=True)
class RouteNode:
    """Single reachable node card inside the active `▼SELECT▼` route column."""

    node_type: str
    center_xy: tuple[int, int]
    box: Box
    is_selected: bool


def _validate_bgr(bgr: np.ndarray) -> np.ndarray:
    if bgr.ndim != 3 or bgr.shape[0] <= 0 or bgr.shape[1] <= 0 or bgr.shape[2] < 3:
        raise ValueError(f"Expected HxWx3 BGR image, got shape {bgr.shape!r}")
    return bgr[:, :, :3] if bgr.shape[2] > 3 else bgr


def _match_priority_index(
    text: str,
    priority: list[str],
    word_boundary_short: bool = False,
) -> int | None:
    """Return the lowest matching index in `priority` for `text`, or `None`."""
    lowered = text.lower()
    if not lowered.strip():
        return None
    for idx, raw_kw in enumerate(priority):
        kw = raw_kw.strip().lower()
        if not kw:
            continue
        if word_boundary_short and len(kw) <= 3:
            if re.search(rf"\b{re.escape(kw)}\b", lowered):
                return idx
        elif kw in lowered:
            return idx
    return None


def _normalize_route_type(raw_text: str) -> str | None:
    upper = raw_text.upper().replace("-", "_").strip()
    if not upper or upper == "SELECT":
        return None
    if "RISKY" in upper:
        return "RISKY_BATTLE"
    if "BOSS" in upper:
        return "BOSS_BATTLE"
    for node_type in ("SHOP", "REST", "EVENT", "SUPPORT", "BATTLE"):
        if node_type in upper:
            return node_type
    return None


def find_active_route_column(bgr: np.ndarray) -> tuple[int, int]:
    """Locate the active `▼SELECT▼` route column `[x_min, x_max]` in canonical `1920x1013` px."""
    img = _validate_bgr(bgr)
    strip = crop_canonical(img, _ROUTE_BANNER_BOX).astype(np.float32)
    crop_h, crop_w = strip.shape[:2]

    # Achromatic whiteness excess isolates ▼SELECT▼ over blue cave, green forest, and fades.
    whiteness = strip.min(axis=2)
    row_bg = np.percentile(whiteness, 75, axis=1, keepdims=True)
    excess = np.clip(whiteness - row_bg - 15.0, 0.0, None)
    win_w = max(5, int(round(170.0 * crop_w / _ROUTE_BANNER_BOX.width)))
    conv = np.convolve(excess.sum(axis=0), np.ones(win_w, dtype=np.float32), mode="same")

    min_banner_energy = 5000.0 * (crop_h / _ROUTE_BANNER_BOX.height) * (
        crop_w / _ROUTE_BANNER_BOX.width
    )
    if float(conv.max()) >= min_banner_energy:
        peak_idx = int(np.argmax(conv))
        scan_box = _ROUTE_BANNER_BOX
        scan_w = crop_w
    else:
        glow = crop_canonical(img, _ROUTE_GLOW_BOX).astype(np.float32)
        scan_w = glow.shape[1]
        col_glow = (glow[:, :, 0] - glow[:, :, 2]) + 0.5 * (glow[:, :, 1] - glow[:, :, 2])
        glow_win = max(5, int(round(300.0 * scan_w / _ROUTE_GLOW_BOX.width)))
        glow_conv = np.convolve(
            col_glow.mean(axis=0), np.ones(glow_win, dtype=np.float32) / glow_win, mode="same"
        )
        peak_idx = int(np.argmax(glow_conv))
        scan_box = _ROUTE_GLOW_BOX

    peak_x = scan_box.x1 + int((peak_idx + 0.5) * scan_box.width / scan_w)
    x_min = max(0, peak_x - _ROUTE_COL_HALF_W)
    x_max = min(CANONICAL_SIZE[0], peak_x + _ROUTE_COL_HALF_W)
    return (x_min, x_max)


def detect_route_nodes(bgr: np.ndarray, ocr: OcrEngine) -> list[RouteNode]:
    """OCR card badges inside the active `▼SELECT▼` route column and return `RouteNode` items."""
    img = _validate_bgr(bgr)
    x_min, x_max = find_active_route_column(img)
    y_top = min(ROUTE_BAND_Y[0], _ROUTE_SLOT_BANDS_Y[0][0])
    y_bot = max(ROUTE_BAND_Y[1], _ROUTE_SLOT_BANDS_Y[-1][1])
    col_box = Box(x_min, y_top, x_max, y_bot)
    col_crop = crop_canonical(img, col_box)
    lines = ocr.read_lines(col_crop)

    crop_h = max(1, col_crop.shape[0])
    scale_y = col_box.height / crop_h

    nodes: list[RouteNode] = []
    for (band_y1, band_y2), (card_y1, card_y2) in zip(_ROUTE_SLOT_BANDS_Y, _ROUTE_CARD_SLOTS_Y):
        slot_lines = [
            line
            for line in lines
            if band_y1 <= y_top + ((line.box.y1 + line.box.y2) * 0.5) * scale_y < band_y2
        ]
        if not slot_lines:
            continue

        is_selected = any(line.text.strip().upper() == "SELECT" for line in slot_lines)
        typed_candidates: list[tuple[float, str]] = []
        for line in slot_lines:
            node_type = _normalize_route_type(line.text)
            if node_type is not None:
                typed_candidates.append((y_top + line.box.y1 * scale_y, node_type))

        if not typed_candidates:
            continue
        typed_candidates.sort(key=lambda item: item[0])
        card_box = Box(
            min(x_min + 15, x_max - 1),
            card_y1,
            max(x_min + 16, x_max - 15),
            card_y2,
        )
        nodes.append(
            RouteNode(
                node_type=typed_candidates[0][1],
                center_xy=card_box.center,
                box=card_box,
                is_selected=is_selected,
            )
        )
    return nodes


def _extract_hp_percentages(lines: list[OcrLine]) -> list[int]:
    values: list[int] = []
    for line in lines:
        for raw_digits in _HP_PCT_RE.findall(line.text):
            val = int(raw_digits)
            if val > 100:
                # Blue SSR/SR badge overlaps can prepend a spurious digit (e.g., "S-172%" -> 72).
                val = 100 if raw_digits.endswith("100") else int(raw_digits[-2:])
            if 0 <= val <= 100:
                values.append(val)
    return values


def read_lowest_squad_hp(bgr: np.ndarray, ocr: OcrEngine) -> int:
    """Read the bottom squad bar HP percentages and return the minimum percentage (`100` fallback)."""
    strip = crop_canonical(_validate_bgr(bgr), _SQUAD_HP_STRIP_BOX)
    values = _extract_hp_percentages(ocr.read_lines(strip, enhance=False))
    if not values:
        values = _extract_hp_percentages(ocr.read_lines(strip, enhance=True))
    return min(values) if values else 100


def choose_route_node(
    nodes: list[RouteNode],
    min_hp_pct: int,
    cfg: RouteConfig,
    *,
    avg_hp_pct: int | None = None,
    alive_count: int | None = None,
    squad_size: int | None = None,
    relic_count: int = 0,
) -> RouteNode | None:
    """Select the highest-priority route node, with optional Smart Risk Routing & REST override."""
    if not nodes:
        return None

    ordered = [item.strip().upper() for item in cfg.priority if item.strip()]
    if cfg.smart_risk_routing:
        risk_score, _risk_label = assess_maze_combat_risk(
            min_hp_pct,
            avg_hp_pct=avg_hp_pct,
            alive_count=alive_count,
            squad_size=squad_size,
            relic_count=relic_count,
        )
        if risk_score >= 55.0 or min_hp_pct < cfg.risky_battle_min_hp:
            ordered = [item for item in ordered if item != "RISKY_BATTLE"] + ["RISKY_BATTLE"]
        if risk_score >= 75.0:
            safe_first = ["REST", "SHOP", "EVENT", "SUPPORT"]
            rest_items = [item for item in ordered if item not in safe_first]
            ordered = safe_first + rest_items

    if min_hp_pct < cfg.rest_hp_threshold:
        ordered = ["REST"] + [item for item in ordered if item != "REST"]

    rank_map = {name: idx for idx, name in enumerate(ordered)}
    fallback_rank = len(ordered)

    return min(
        enumerate(nodes),
        key=lambda item: (
            rank_map.get(item[1].node_type.upper(), fallback_rank),
            0 if item[1].is_selected else 1,
            item[0],
        ),
    )[1]


def choose_relic_card(
    bgr: np.ndarray,
    ocr: OcrEngine,
    relic_priority: list[str],
    *,
    use_smart_fallback: bool = False,
) -> tuple[tuple[int, int], str]:
    """Score the 3 `SELECT_RELIC` cards against `relic_priority` and return `(center_xy, summary)`."""
    img = _validate_bgr(bgr)
    parsed: list[tuple[str, str]] = []
    for box in RELIC_CARD_BOXES:
        title = ocr.read_text(crop_canonical(img, Box(box.x1, _RELIC_TITLE_Y[0], box.x2, _RELIC_TITLE_Y[1])))
        body = ocr.read_text(crop_canonical(img, Box(box.x1, _RELIC_BODY_Y[0], box.x2, _RELIC_BODY_Y[1])))
        if not title and not body:
            body = ocr.read_text(crop_canonical(img, box))
        parsed.append((title, body))

    best_score: tuple[int, int, int] | None = None
    best_idx = 0
    matched_kw = ""
    for idx, (title, body) in enumerate(parsed):
        title_rank = _match_priority_index(title, relic_priority)
        body_rank = _match_priority_index(f"{title} {body}", relic_priority)
        if title_rank is not None and (body_rank is None or title_rank <= body_rank):
            score = (title_rank, 0, idx)
            kw = relic_priority[title_rank]
        elif body_rank is not None:
            score = (body_rank, 1, idx)
            kw = relic_priority[body_rank]
        else:
            continue

        if best_score is None or score < best_score:
            best_score = score
            best_idx = idx
            matched_kw = kw

    chosen_title = parsed[best_idx][0] or parsed[best_idx][1] or f"card_{best_idx + 1}"
    if best_score is not None:
        return (
            RELIC_CARD_BOXES[best_idx].center,
            f"Relic card {best_idx + 1}: {chosen_title} (matched {matched_kw!r})",
        )

    # Smart Advisor fallback (opt-in): score OCR'd relic text when no manual keyword matched.
    if use_smart_fallback:
        advisor_best_idx = 0
        advisor_best_val = 0.0
        advisor_best_tags: list[str] = []
        for idx, (title, body) in enumerate(parsed):
            val, tags = score_relic_text(title, body)
            if val > advisor_best_val:
                advisor_best_val = val
                advisor_best_idx = idx
                advisor_best_tags = tags

        if advisor_best_val > 0.0 and advisor_best_tags:
            adv_title = parsed[advisor_best_idx][0] or parsed[advisor_best_idx][1] or f"card_{advisor_best_idx + 1}"
            tag_str = ",".join(advisor_best_tags[:3])
            return (
                RELIC_CARD_BOXES[advisor_best_idx].center,
                f"Relic card {advisor_best_idx + 1}: {adv_title} (advisor score={advisor_best_val:.0f} [{tag_str}])",
            )

    return (
        RELIC_CARD_BOXES[0].center,
        f"Relic card 1: {chosen_title} (fallback)",
    )


def choose_event_action(
    bgr: np.ndarray,
    ocr: OcrEngine,
    cfg: EventConfig,
) -> tuple[tuple[int, int], str]:
    """Pick the highest-priority Event choice bar, or `Next` on an outcome screen."""
    img = _validate_bgr(bgr)
    if has_pink_cta_bottom_right(img):
        return (_EVENT_NEXT_PT, "Event outcome -> Next")

    choices: list[tuple[int, Box, str]] = []
    for idx, box in enumerate(EVENT_CHOICE_BOXES):
        btn_color = classify_button_color(img, box)
        if btn_color == "disabled":
            continue
        text = ocr.read_text(crop_canonical(img, box)).strip()
        if btn_color == "white" or text:
            choices.append((idx, box, text))

    if not choices:
        return (EVENT_CHOICE_BOXES[0].center, "Event choice 1 (fallback)")

    best_choice: tuple[int, Box, str] | None = None
    best_rank: int | None = None
    for idx, box, text in choices:
        rank = _match_priority_index(text, cfg.priority)
        if rank is not None and (best_rank is None or rank < best_rank):
            best_rank = rank
            best_choice = (idx, box, text)

    if best_choice is not None:
        idx, box, text = best_choice
        return (box.center, f"Event choice {idx + 1}: {text}")

    idx, box, text = choices[0]
    return (box.center, f"Event choice {idx + 1}: {text or 'fallback'} (fallback)")


def _parse_shop_card(
    card_crop: np.ndarray,
    card_box: Box,
    ocr: OcrEngine,
) -> tuple[str, int | None, bool]:
    lines = ocr.read_lines(card_crop)
    if not lines:
        return ("", None, False)

    crop_h, crop_w = card_crop.shape[:2]
    scale_x = card_box.width / max(1, crop_w)
    scale_y = card_box.height / max(1, crop_h)

    title_parts: list[str] = []
    fallback_title_parts: list[str] = []
    price_candidates: list[tuple[float, int]] = []
    fallback_prices: list[tuple[float, int]] = []
    has_discount_badge = False

    for line in lines:
        lx1 = line.box.x1 * scale_x
        lx2 = line.box.x2 * scale_x
        ly1 = line.box.y1 * scale_y
        text = line.text.strip()
        if not text:
            continue

        if ly1 < 58.0:
            if lx1 >= card_box.width - 155.0 and (_DISCOUNT_RE.search(text) or "OFF" in text.upper()):
                has_discount_badge = True
                continue
            if lx1 < card_box.width - 155.0:
                title_parts.append(text)

        in_price_zone = (
            lx2 >= card_box.width - 350.0
            and lx1 < card_box.width - 195.0
            and ly1 >= card_box.height - 105.0
        )
        if in_price_zone:
            val = parse_int(text)
            if val is not None:
                price_candidates.append((ly1, val))
                continue

        if "purchase" not in text.lower() and "%" not in text:
            if ly1 >= card_box.height - 105.0 and text.replace(",", "").isdigit():
                fallback_prices.append((ly1, int(text.replace(",", ""))))
            else:
                fallback_title_parts.append(text)

    chosen_prices = price_candidates or fallback_prices
    chosen_prices.sort(key=lambda item: item[0])
    cost = chosen_prices[0][1] if chosen_prices else None
    is_discounted = has_discount_badge or len(price_candidates) >= 2
    title = " ".join(title_parts) if title_parts else " ".join(fallback_title_parts)
    return (title, cost, is_discounted)


def choose_shop_action(
    bgr: np.ndarray,
    ocr: OcrEngine,
    ore: int | None,
    cfg: ShopConfig,
) -> tuple[tuple[int, int] | None, str]:
    """Choose a priority or discounted affordable shop relic to purchase, or `Leave`."""
    img = _validate_bgr(bgr)
    if not cfg.enabled:
        return (SUPPORT_LEAVE_PT, "Shop disabled -> Leave")

    current_ore = ore if ore is not None else ocr.read_int(crop_canonical(img, ORE_PILL_BOX))
    if current_ore is None:
        return (SUPPORT_LEAVE_PT, "Shop ore unknown -> Leave")

    affordable_cards: list[tuple[int, Box, str, int, bool]] = []
    for idx, box in enumerate(SHOP_CARD_BOXES):
        btn_box = Box(box.x1 + 410, box.y2 - 80, box.x2 - 8, box.y2 - 12)
        if classify_button_color(img, btn_box) != "pink":
            continue
        title, cost, is_discounted = _parse_shop_card(crop_canonical(img, box), box, ocr)
        if cost is None or current_ore < cost + cfg.min_ore_keep:
            continue
        affordable_cards.append((idx, btn_box, title, cost, is_discounted))

    if not affordable_cards:
        return (SUPPORT_LEAVE_PT, f"Shop no affordable relic (ore={current_ore}) -> Leave")

    best_prio: tuple[tuple[int, int, int, int], tuple[int, Box, str, int, bool]] | None = None
    for card in affordable_cards:
        idx, _btn, title, cost, is_disc = card
        prio_idx = _match_priority_index(title, cfg.priority_relics)
        if prio_idx is None:
            continue
        key = (prio_idx, 0 if is_disc else 1, cost, idx)
        if best_prio is None or key < best_prio[0]:
            best_prio = (key, card)

    if best_prio is not None:
        idx, btn_box, title, cost, is_disc = best_prio[1]
        tag = " discounted" if is_disc else ""
        return (
            btn_box.center,
            f"Shop buy priority #{idx + 1}: {title or 'Relic'} (cost={cost}{tag})",
        )

    if cfg.buy_discounted:
        discounted = [card for card in affordable_cards if card[4]]
        if discounted:
            idx, btn_box, title, cost, _ = min(discounted, key=lambda item: (item[3], item[0]))
            return (
                btn_box.center,
                f"Shop buy discounted #{idx + 1}: {title or 'Relic'} (cost={cost})",
            )

    return (SUPPORT_LEAVE_PT, f"Shop no matching target (ore={current_ore}) -> Leave")


def choose_support_action(
    state: ScreenState,
    bgr: np.ndarray,
    ocr: OcrEngine,
    cfg: SupportConfig,
) -> tuple[tuple[int, int], str]:
    """Select Support type, Join candidate, Helper OK, or `Leave` when disabled."""
    img = _validate_bgr(bgr)
    if state == ScreenState.SELECT_HELPER:
        return (_SUPPORT_OK_PT, "Select Helper -> OK")

    if state == ScreenState.SUPPORT_TYPE:
        if not cfg.enabled:
            return (SUPPORT_LEAVE_PT, "Support disabled -> Leave")

        labels: list[str] = []
        for card_box, label_box in _SUPPORT_TYPE_CARDS:
            label = ocr.read_text(crop_canonical(img, label_box)).strip()
            if not label:
                label = ocr.read_text(crop_canonical(img, card_box)).strip()
            labels.append(label)

        best_idx = 0
        best_rank: int | None = None
        for idx, label in enumerate(labels):
            rank = _match_priority_index(label, cfg.type_priority, word_boundary_short=True)
            if rank is not None and (best_rank is None or rank < best_rank):
                best_rank = rank
                best_idx = idx
        chosen_label = labels[best_idx] or f"slot_{best_idx + 1}"
        reason = f"matched {cfg.type_priority[best_rank]!r}" if best_rank is not None else "fallback"
        return (_SUPPORT_TYPE_CARDS[best_idx][0].center, f"Support type: {chosen_label} ({reason})")

    if state == ScreenState.SUPPORT_LIST:
        if not cfg.enabled:
            return (SUPPORT_LEAVE_PT, "Support disabled -> Leave")

        candidates: list[tuple[int, int, tuple[int, int]]] = []
        for idx, (card_box, join_box) in enumerate(_SUPPORT_LIST_CARDS):
            btn_color = classify_button_color(img, join_box)
            if btn_color == "disabled":
                continue
            card_text = ocr.read_text(crop_canonical(img, card_box))
            if btn_color != "pink" and "join" not in card_text.lower():
                continue
            power_match = _POWER_RE.search(card_text)
            power = int(power_match.group(1).replace(",", "")) if power_match else 0
            candidates.append((power, idx, join_box.center))

        if not candidates:
            return (SUPPORT_LEAVE_PT, "Support list empty -> Leave")

        power, idx, center_xy = max(candidates, key=lambda item: (item[0], -item[1]))
        return (center_xy, f"Support list Join slot {idx + 1} (Power={power})")

    raise ValueError(f"Unsupported support state: {state!r}")


__all__ = [
    "RouteNode",
    "choose_event_action",
    "choose_relic_card",
    "choose_route_node",
    "choose_shop_action",
    "choose_support_action",
    "detect_route_nodes",
    "find_active_route_column",
    "read_lowest_squad_hp",
]
