"""Compare how variable the bot's timing and movement are, old formulas vs new.

Runs offline: it only generates numbers and never touches the mouse or keyboard.
Usage: .venv\\Scripts\\python.exe tools\\entropy_report.py
"""
import math
import random
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from config import Config  # noqa: E402
from human import Humanizer  # noqa: E402


class DummyBackend:
    """Follows the cursor and remembers the path, without sending input."""

    def __init__(self, x=600, y=500):
        self.x, self.y = x, y
        self.path = [(x, y)]

    def cursor_position(self):
        return self.x, self.y

    def screen_size(self):
        return 1920, 1080

    def move(self, dx, dy):
        self.x += dx
        self.y += dy
        self.path.append((self.x, self.y))

    def move_absolute(self, x, y):
        self.x, self.y = x, y
        self.path.append((x, y))

    def mouse_down(self, button="right"):
        pass

    def mouse_up(self, button="right"):
        pass

    def key_down(self, key):
        pass

    def key_up(self, key):
        pass


class DummyClock:
    def __init__(self):
        self.value = 0.0
        self.waits = []

    def now(self):
        return self.value

    def wait(self, seconds):
        if seconds > 0:
            self.waits.append(seconds)
            self.value += seconds


def make_human(seed=42):
    backend, clock = DummyBackend(), DummyClock()
    human = Humanizer(Config(), rng=random.Random(seed), backend=backend, now=clock.now)
    human.wait = clock.wait
    return human, backend, clock


def entropy_bits(values, bin_size):
    """Shannon entropy of the values grouped in bins (bits)."""
    counts = {}
    for value in values:
        bucket = round(value / bin_size)
        counts[bucket] = counts.get(bucket, 0) + 1
    total = len(values)
    return -sum((count / total) * math.log2(count / total) for count in counts.values())


def path_deviation(path):
    (x0, y0), (x1, y1) = path[0], path[-1]
    length = math.hypot(x1 - x0, y1 - y0)
    if length == 0:
        return 0.0
    return max(abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / length for x, y in path)


def report():
    samples = 20000
    rng = random.Random(1)
    human, backend, clock = make_human()

    old_reaction = [rng.uniform(0.1, 0.8) for _ in range(samples)]
    new_reaction = [human.reaction() for _ in range(samples)]
    old_idle = [rng.uniform(1, 2) for _ in range(samples)]
    new_idle = [human.idle_before_cast() for _ in range(samples)]
    old_move = [0.45] * samples
    new_move = [human.move_duration(rng.uniform(20, 600)) for _ in range(samples)]
    old_lure = [605.0] * samples
    new_lure = [human.interval(605.0) for _ in range(samples)]
    old_clams = [20.0] * samples
    new_clams = [float(human.clams_count()) for _ in range(samples)]
    old_click = [0.1] * samples
    new_click = []
    old_key = [0.1] * samples
    new_key = []
    for _ in range(samples):
        backend.x, backend.y = 500, 500
        clock.waits.clear()
        human.click("right")
        new_click.append(clock.waits[-1])
        backend.x, backend.y = 500, 500
        clock.waits.clear()
        human.press("1")
        new_key.append(clock.waits[-1])

    old_path = [0.0] * 2000
    new_path = []
    for index in range(2000):
        human, backend, _ = make_human(seed=1000 + index)
        angle = random.Random(index).uniform(0, 2 * math.pi)
        backend.x, backend.y = 600, 500
        human.move_to(round(600 + 300 * math.cos(angle)), round(500 + 300 * math.sin(angle)))
        new_path.append(path_deviation(backend.path))

    human, _, _ = make_human()
    schedules = [human.break_schedule() for _ in range(5000)]
    old_break_delay = [2400.0] * 5000
    new_break_delay = [delay for delay, _ in schedules]
    old_break_length = [300.0] * 5000
    new_break_length = [length for _, length in schedules]

    rows = [
        ("Bite reaction (s)", old_reaction, new_reaction, 0.01),
        ("Pause before cast (s)", old_idle, new_idle, 0.01),
        ("Pause after cast (s)", [rng.uniform(1.5, 3) for _ in range(samples)],
         [human.idle_after_cast() for _ in range(samples)], 0.01),
        ("Mouse move duration (s)", old_move, new_move, 0.01),
        ("Mouse path deviation (px)", old_path, new_path, 1.0),
        ("Right click hold (s)", old_click, new_click, 0.005),
        ("Key hold (s)", old_key, new_key, 0.005),
        ("Lure interval (s)", old_lure, new_lure, 5.0),
        ("Clams per batch", old_clams, new_clams, 1.0),
        ("Break delay (s)", old_break_delay, new_break_delay, 30.0),
        ("Break length (s)", old_break_length, new_break_length, 10.0),
    ]

    print(f"{'Behaviour':28} {'Before':>8} {'After':>8} {'x':>7}  {'Notes'}")
    old_total = new_total = 0.0
    fixed_before = variable_now = 0
    for name, old, new, bin_size in rows:
        old_bits = entropy_bits(old, bin_size)
        new_bits = entropy_bits(new, bin_size)
        old_total += old_bits
        new_total += new_bits
        if old_bits < 0.01:
            fixed_before += 1
            if new_bits > 0.01:
                variable_now += 1
        factor = "inf" if old_bits < 0.01 and new_bits > 0.01 else f"{new_bits / old_bits:.2f}"
        notes = f"{len(set(round(value, 4) for value in new))} distinct values"
        print(f"{name:28} {old_bits:8.2f} {new_bits:8.2f} {factor:>7}  {notes}")

    change = (new_total / old_total - 1) * 100
    print()
    print(f"Total entropy: {old_total:.2f} bits -> {new_total:.2f} bits "
          f"({new_total / old_total:.2f}x, {change:+.0f}%)")
    print(f"Fixed-behaviour components that are now variable: {variable_now}/{fixed_before}")
    reactions = sorted(new_reaction)
    print(f"Reaction: mean {statistics.mean(new_reaction):.3f} s, median {statistics.median(new_reaction):.3f} s, "
          f"p95 {reactions[int(samples * 0.95)]:.3f} s, min {reactions[0]:.3f} s, max {reactions[-1]:.3f} s")
    print(f"Idle before cast: median {statistics.median(new_idle):.2f} s, "
          f"p95 {sorted(new_idle)[int(samples * 0.95)]:.2f} s, max {max(new_idle):.2f} s")
    print(f"Move duration at 40 px: {statistics.median([human.move_duration(40) for _ in range(2000)]):.2f} s; "
          f"at 800 px: {statistics.median([human.move_duration(800) for _ in range(2000)]):.2f} s")
    print(f"Lure interval: {min(new_lure):.0f}-{max(new_lure):.0f} s "
          f"(before 605 s), standard deviation {statistics.pstdev(new_lure):.0f} s")


if __name__ == "__main__":
    report()
