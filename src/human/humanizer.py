"""Human-like timing, mouse paths and key presses."""
import math
import os
import random
import time

from human.backend import WinBackend
from human.distributions import clamp, lognormal
from human.persona import make_persona


class FailSafeError(Exception):
    """The mouse was moved to a corner of the screen on purpose."""


class Humanizer:
    """Generates and sends input that looks like a person using the game."""

    FAILSAFE_MARGIN = 3

    def __init__(self, config=None, rng=None, backend=None, now=time.perf_counter):
        self.config = config
        self.rng = rng or random.Random(int.from_bytes(os.urandom(16), "big"))
        self.backend = backend or WinBackend()
        profile = getattr(config, "human_profile", "balanced")
        self.persona = make_persona(self.rng, profile)
        self.wait = time.sleep
        self.now = now

    def _setting(self, name, default):
        return getattr(self.config, name, default)

    # --- pauses -----------------------------------------------------------
    def idle_before_cast(self):
        rng = self.rng
        if rng.random() < self._setting("micro_pause_chance", 0.12):
            return lognormal(rng, 4.5, 0.55, 1.5, 20.0) * self.persona.speed
        if rng.random() < 0.12:
            return lognormal(rng, 0.75, 0.18, 0.4, 1.2) * self.persona.speed
        return lognormal(rng, 1.55, 0.18, 0.8, 2.8) * self.persona.speed

    def idle_after_cast(self):
        return lognormal(self.rng, 2.2, 0.16, 1.2, 3.6) * self.persona.speed

    def hover(self):
        return lognormal(self.rng, 0.17, 0.35, 0.07, 0.5)

    def reaction(self):
        """Time from seeing the bite to clicking, like a visual reaction."""
        delay = 0.14 + self.rng.gammavariate(3.0, 0.048 * self.persona.reaction_scale)
        if self.rng.random() < self._setting("lapse_chance", 0.02):
            delay += lognormal(self.rng, 0.30, 0.35, 0.10, 0.60)
        return min(delay, 1.1)

    def lure_settle(self):
        return lognormal(self.rng, 5.0, 0.12, 3.2, 8.0)

    def lure_delay(self):
        """Wait before the lure, so looting a fish does not cancel it."""
        return lognormal(self.rng, 1.35, 0.45, 0.5, 3.5)

    def interval(self, base):
        """A scheduled interval (lure, clams) with drift so it is never exact."""
        sigma = self._setting("lure_jitter", 0.12)
        if sigma <= 0:
            return base
        return base * lognormal(self.rng, 1.0, sigma, 0.78, 1.3)

    def clams_count(self):
        return self.rng.randint(15, 24)

    def clams_pause(self):
        if self.rng.random() < 0.08:
            return lognormal(self.rng, 0.9, 0.35, 0.45, 1.8)
        return lognormal(self.rng, 0.22, 0.20, 0.11, 0.5)

    def break_schedule(self):
        """Return (time until next break, break length) drawn long-tailed."""
        low, high = self._setting("break_after", (1500, 4200))
        delay = lognormal(self.rng, math.sqrt(low * high), 0.22, low, high)
        low, high = self._setting("break_duration", (120, 600))
        duration = lognormal(self.rng, math.sqrt(low * high), 0.25, low, high)
        return delay, duration

    # --- aiming -----------------------------------------------------------
    def jitter_point(self, point, box):
        """Vary the click point by at most 1 px, staying on the cork."""
        rng = self.rng
        dx = clamp(rng.gauss(0.0, 0.7), -1.0, 1.0)
        dy = clamp(rng.gauss(0.0, 0.7), -1.0, 1.0)
        left, top, right, bottom = box
        margin = max(0, min(2, (right - left) // 4, (bottom - top) // 4))
        x = clamp(point[0] + dx, left + margin, max(left + margin, right - 1 - margin))
        y = clamp(point[1] + dy, top + margin, max(top + margin, bottom - 1 - margin))
        return round(x), round(y)

    def move_duration(self, distance):
        """Fitts's law: farther targets take longer, plus per-move noise."""
        width = 28.0  # roughly the clickable size of a bobber
        persona = self.persona
        seconds = persona.fitts_a + persona.fitts_b * math.log2(distance / width + 1.0)
        seconds *= persona.speed * lognormal(self.rng, 1.0, 0.16, 0.7, 1.4)
        return clamp(seconds, 0.09, 1.5)

    # --- input ------------------------------------------------------------
    def _guard(self):
        x, y = self.backend.cursor_position()
        width, height = self.backend.screen_size()
        margin = self.FAILSAFE_MARGIN
        if ((x <= margin or x >= width - 1 - margin)
                and (y <= margin or y >= height - 1 - margin)):
            raise FailSafeError("The mouse is in a corner of the screen.")
        return x, y

    def press(self, key):
        self._guard()
        self.backend.key_down(key)
        hold = lognormal(self.rng, 0.085, 0.22, 0.05, 0.19)
        self.wait(hold)
        self.backend.key_up(key)

    def click(self, button="right"):
        self._guard()
        self.backend.mouse_down(button)
        if self.rng.random() < 0.25:
            dx, dy = self.rng.choice(((1, 0), (-1, 0), (0, 1), (0, -1)))
            self.backend.move(dx, dy)
        hold = lognormal(self.rng, 0.08, 0.20, 0.05, 0.16)
        self.wait(hold)
        self.backend.mouse_up(button)

    def move_to(self, x, y):
        start_x, start_y = self._guard()
        dx, dy = x - start_x, y - start_y
        distance = math.hypot(dx, dy)
        if distance < 0.5:
            return
        duration = self.move_duration(distance)
        rng = self.rng
        persona = self.persona

        ux, uy = dx / distance, dy / distance
        nx, ny = -uy, ux
        curve = clamp(rng.gauss(0.0, 1.0) * persona.curvature * distance,
                      -0.12 * distance, 0.12 * distance)
        overshoot = 0.0
        if rng.random() < persona.overshoot:
            overshoot = lognormal(rng, 0.045, 0.4, 0.012, 0.11)
        peak_time = rng.uniform(0.68, 0.84)
        tremor = rng.uniform(0.35, 1.0) * persona.tremor
        freq1, freq2 = rng.uniform(7.5, 12.0), rng.uniform(5.0, 9.0)
        phase1, phase2 = rng.uniform(0, 2 * math.pi), rng.uniform(0, 2 * math.pi)
        side = rng.uniform(-1.0, 1.0)

        sent_x, sent_y = start_x, start_y
        started = self.now()
        elapsed = 0.0
        while elapsed < duration:
            step = rng.uniform(0.0025, 0.0075)
            target_elapsed = min(duration, elapsed + step)
            remaining = target_elapsed - (self.now() - started)
            if remaining > 0:
                self.wait(remaining)
            elapsed = min(duration, self.now() - started)

            t = clamp(elapsed / duration, 0.0, 1.0)
            if t >= 1.0:
                want_x, want_y = x, y
            else:
                jerk = t * t * t * (10.0 + t * (-15.0 + 6.0 * t))
                over = 1.0 + overshoot * math.exp(-((t - peak_time) / 0.11) ** 2)
                envelope = math.sin(math.pi * t)
                lateral = (curve * envelope + side * envelope * envelope
                           + tremor * envelope * (math.sin(2 * math.pi * freq1 * t + phase1)
                                                  + 0.35 * math.sin(2 * math.pi * freq2 * t + phase2)))
                progress = jerk * over
                pos_x = start_x + dx * progress + nx * lateral
                pos_y = start_y + dy * progress + ny * lateral
                want_x, want_y = round(pos_x), round(pos_y)
            if want_x != sent_x or want_y != sent_y:
                self.backend.move_absolute(want_x, want_y)
                sent_x, sent_y = want_x, want_y

        if sent_x != x or sent_y != y:
            self.backend.move_absolute(x, y)
