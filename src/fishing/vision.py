"""Finding the bobber and detecting bites. No input or screen access here."""
from dataclasses import dataclass

import cv2 as cv
import numpy as np

# The original template only covers the feathers: the cork is at this offset
# from its top-left corner.
ORIGINAL_CLICK_OFFSET = (24, 25)
# The colours in ZONES were measured on the water above and to the right of the
# cork, so colour zones keep looking there.
COLOR_PIXEL_SHIFT = (8, -20)

# From the followed point to the middle of the cork, for templates that only
# cover the feathers and the ring.
AIM_SHIFTS = {"calibrated_ventormenta.png": (3, 12)}

# A bite is any of these conditions on the HSV pixel at the bobber.
# "Auto" follows the movement of the bobber instead, so it fits any zone.
AUTO = "Auto"
ZONES = {
    AUTO: None,
    "Azshara": {"s_below": 80, "v_above": 200},
    "Dustwallow": {"h_from": 20, "s_below": 60, "v_below": 40},
    "Feralas": {"h_from": 70},  # measured at night
    "Hinterlands": {"s_below": 90, "v_above": 180},
    "Stormwind": {"s_below": 85, "v_above": 215},
    "Tanaris": {"v_above": 200},
}


@dataclass
class Template:
    name: str
    image: np.ndarray
    click_offset: tuple


@dataclass
class Match:
    score: float
    point: tuple
    box: tuple
    name: str
    contrast: float
    found: bool
    aim: tuple  # where to click; point is what the bite detector follows


def load_templates(assets_dir):
    """Calibrated templates replace the original one when there are any."""
    paths = sorted(assets_dir.glob("calibrated_*.png"))
    original = not paths
    if original:
        paths = [assets_dir / "fishing_target.png"]
    templates = []
    for path in paths:
        # imdecode, because imread fails on Windows paths with accents
        image = cv.imdecode(np.fromfile(path, dtype=np.uint8), cv.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"Cannot read template {path}")
        height, width = image.shape[:2]
        offset = ORIGINAL_CLICK_OFFSET if original else (width // 2, height // 2)
        templates.append(Template(path.name, image, offset))
    return templates


def color_contrast(image, width, height):
    """How much red and blue vary in the width x height box at each position.

    The bobber has a red and a blue feather. Waves can have the same shape as
    the template, but their red to blue ratio hardly changes.
    """
    pixels = image.astype(np.float32)
    blue, red = pixels[:, :, 0], pixels[:, :, 2]
    ratio = (red - blue) / (red + blue + 20)
    rows, columns = image.shape[0] - height + 1, image.shape[1] - width + 1

    def mean(values):
        return cv.blur(values, (width, height), anchor=(0, 0))[:rows, :columns]

    return np.sqrt(np.maximum(mean(ratio * ratio) - mean(ratio) ** 2, 0))


def find_bobber(image, templates, config):
    """Return the best match, or None if no template fits in the region.

    Check match.found: when nothing passes, it is the closest candidate.
    """
    region = config.search_region
    height, width = image.shape[:2]
    x1, y1 = int(region[0] * width), int(region[1] * height)
    x2, y2 = int(region[2] * width), int(region[3] * height)
    area = image[y1:y2, x1:x2]
    best = None
    for template in templates:
        for scale in config.match_scales:
            target = template.image
            if scale != 1:
                target = cv.resize(target, None, fx=scale, fy=scale)
            th, tw = target.shape[:2]
            if th > area.shape[0] or tw > area.shape[1]:
                continue
            scores = cv.matchTemplate(area, target, cv.TM_CCOEFF_NORMED)
            contrasts = color_contrast(area, tw, th)
            # A template calibrated in tinted light has little contrast itself
            needed = min(config.min_color_contrast, float(color_contrast(target, tw, th)[0, 0]) / 2)
            valid = (contrasts >= needed).astype(np.uint8)
            _, score, _, (x, y) = cv.minMaxLoc(scores, valid)
            found = bool(valid.any()) and score >= config.match_threshold
            if not found:
                _, score, _, (x, y) = cv.minMaxLoc(scores)
            if best is None or (found, score) > (best.found, best.score):
                contrast = float(contrasts[y, x])
                x, y = x + x1, y + y1
                point = (min(width - 1, x + round(template.click_offset[0] * scale)),
                         min(height - 1, y + round(template.click_offset[1] * scale)))
                shift = AIM_SHIFTS.get(template.name, (0, 0))
                aim = (min(width - 1, point[0] + round(shift[0] * scale)),
                       min(height - 1, point[1] + round(shift[1] * scale)))
                best = Match(score, point, (x, y, x + tw, y + th), template.name, contrast, found, aim)
    return best


def is_bite_color(hsv, rule):
    h, s, v = (int(value) for value in hsv)
    return (h >= rule.get("h_from", 256) or s < rule.get("s_below", -1)
            or v > rule.get("v_above", 256) or v < rule.get("v_below", -1))


class ColorBite:
    """Fixed colour thresholds, as in the Classic version."""

    def __init__(self, rule):
        self.rule = rule
        self.hsv = (0, 0, 0)

    def update(self, image, center):
        x = min(image.shape[1] - 1, max(0, center[0] + COLOR_PIXEL_SHIFT[0]))
        y = min(image.shape[0] - 1, max(0, center[1] + COLOR_PIXEL_SHIFT[1]))
        pixel = image[y:y + 1, x:x + 1]
        self.hsv = cv.cvtColor(pixel, cv.COLOR_BGR2HSV)[0, 0]
        return is_bite_color(self.hsv, self.rule)

    def describe(self):
        return "HSV {} {} {}".format(*self.hsv)


class MotionBite:
    """Learns how the bobber floats, then looks for a sink or a splash."""

    PATCH = 20  # half size in pixels of the image that is followed

    def __init__(self, dip_pixels, splash_drop, learn_frames=20):
        self.dip_pixels = dip_pixels
        self.splash_drop = splash_drop
        self.learn_frames = learn_frames
        self.patch = None
        self.history = []
        self.baseline = None
        self.hits = 0
        self.dip = self.drop = self.max_dip = self.max_drop = 0.0

    def update(self, image, center):
        if self.patch is None:
            x, y = center
            size = self.PATCH
            self.patch = image[max(0, y - size):y + size, max(0, x - size):x + size].copy()
            return False
        _, score, _, (_, y) = cv.minMaxLoc(cv.matchTemplate(image, self.patch, cv.TM_CCOEFF_NORMED))
        if self.baseline is None:
            self.history.append((y, score))
            if len(self.history) >= self.learn_frames:
                self.baseline = np.median(self.history, axis=0)
            return False
        self.dip = float(y - self.baseline[0])
        self.drop = float(self.baseline[1] - score)
        bite = self.dip >= self.dip_pixels or self.drop >= self.splash_drop
        # Two frames in a row, so that a single glint does not count
        self.hits = self.hits + 1 if bite else 0
        self.max_dip = max(self.max_dip, self.dip)
        self.max_drop = max(self.max_drop, self.drop)
        return self.hits >= 2

    def describe(self):
        return (f"sank {self.dip:.0f} px, changed {self.drop:.2f}; "
                f"highest {self.max_dip:.0f} px, {self.max_drop:.2f}")


def make_detector(zone, config):
    rule = ZONES.get(zone)  # presets with a new name have no colours
    if rule is None:
        return MotionBite(config.dip_pixels, config.splash_drop)
    return ColorBite(rule)