"""User settings, read from config.json in the project folder."""
import json
from dataclasses import dataclass, field, fields, replace
from pathlib import Path

PROJECT_DIR = Path(__file__).resolve().parent.parent
CONFIG_PATH = PROJECT_DIR / "config.json"
DEBUG_DIR = PROJECT_DIR / "debug"
LOGS_DIR = PROJECT_DIR / "logs"
ASSETS_DIR = Path(__file__).resolve().parent / "fishing" / "assets"


@dataclass
class Config:
    # Text the game window title must contain. "" disables the check and
    # uses the whole primary monitor.
    window_title: str = "World of Warcraft"
    start_stop_key: str = "f10"  # f1 to f12, works from any window
    cast_key: str = "1"
    lure_enabled: bool = False
    lure_key: str = "2"
    lure_interval: float = 605
    clams_enabled: bool = False
    clams_key: str = "3"
    clams_interval: float = 1200
    fishing_timeout: float = 30
    max_failed_casts: int = 10
    match_threshold: float = 0.725
    # Rejects waves shaped like the bobber. Lower it (0.08) in fog or haze.
    min_color_contrast: float = 0.15
    match_scales: tuple = (1.0, 0.9, 1.1)
    # left, top, right, bottom as fractions of the game window
    search_region: tuple = (0.15, 0.0, 0.85, 0.75)
    # Zone "Auto": how far the bobber must sink, or how much its image must
    # change (0 to 1), to count as a bite.
    dip_pixels: float = 5
    splash_drop: float = 0.35
    zone: str = "Auto"  # selected at start
    # Settings that change in a zone: {"Zone": {"dip_pixels": 4}}. A preset with
    # a new name detects bites like Auto.
    presets: dict = field(default_factory=dict)
    # How human the input looks
    human_profile: str = "balanced"  # subtle, balanced or cautious
    break_enabled: bool = True
    break_after: tuple = (1500, 4200)  # seconds fishing between breaks
    break_duration: tuple = (120, 600)  # seconds each break lasts
    micro_pause_chance: float = 0.12  # chance of a longer pause between casts
    lapse_chance: float = 0.02  # chance of a slow reaction after a bite
    lure_jitter: float = 0.12  # drift of the lure and clams intervals

    def for_zone(self, zone):
        return replace(self, **self.presets.get(zone, {}))


def load_config(path=CONFIG_PATH):
    if not Path(path).exists():
        return Config()
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    known = {f.name for f in fields(Config)}
    unknown = set(data) - known
    for preset in data.get("presets", {}).values():
        unknown |= set(preset) - (known - {"zone", "presets"})
    if unknown:
        raise ValueError("Unknown settings in config.json: " + ", ".join(sorted(unknown)))
    config = Config(**data)
    left, top, right, bottom = config.search_region
    if not (0 <= left < right <= 1 and 0 <= top < bottom <= 1):
        raise ValueError("search_region must be [left, top, right, bottom] between 0 and 1")
    if config.start_stop_key.lower() not in {f"f{n}" for n in range(1, 13)}:
        raise ValueError("start_stop_key must be a key from f1 to f12")
    if config.human_profile not in ("subtle", "balanced", "cautious"):
        raise ValueError("human_profile must be subtle, balanced or cautious")
    for name in ("break_after", "break_duration"):
        low, high = getattr(config, name)
        if not 0 < low < high:
            raise ValueError(f"{name} must be [min, max] with 0 < min < max")
    for name in ("micro_pause_chance", "lapse_chance"):
        if not 0 <= getattr(config, name) <= 1:
            raise ValueError(f"{name} must be between 0 and 1")
    if config.lure_jitter < 0:
        raise ValueError("lure_jitter cannot be negative")
    return config