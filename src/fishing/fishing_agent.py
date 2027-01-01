import time
from datetime import datetime

import cv2 as cv

from config import ASSETS_DIR, DEBUG_DIR, LOGS_DIR
from fishing.vision import find_bobber, load_templates, make_detector
from human import FailSafeError, Humanizer
from screen import foreground_title


class Stopped(Exception):
    """Ends the fishing loop. The message is shown to the user."""


class FocusLost(Exception):
    """Another window is in front, so keys and clicks would go there."""


def save_image(path, image):
    path.parent.mkdir(parents=True, exist_ok=True)
    # imencode, because imwrite fails on Windows paths with accents
    cv.imencode(".png", image)[1].tofile(path)
    return path


class FishingAgent:
    WATCH_MARGIN = 45  # pixels captured around the bobber
    FRAME_TIME = 0.03
    FOCUS_WAIT = 20
    LOW_MARGIN = 0.08  # above the threshold, still worth a picture
    MAX_PICTURES = 30  # per session

    def __init__(self, config, screen, stop_event, zone, lure_time=None, human=None):
        self.config = config
        self.screen = screen
        self.stop_event = stop_event
        self.zone = zone
        self.templates = load_templates(ASSETS_DIR)
        self.human = human or Humanizer(config)
        self.human.wait = self.pause
        self.lure_time = lure_time  # when the last lure was used
        self.next_lure_time = None
        if lure_time is not None:
            self.next_lure_time = lure_time + self.human.interval(config.lure_interval)
        self.next_clams_time = time.monotonic() + self.human.interval(config.clams_interval)
        self.next_break = None
        self.paused = False
        self.casts = self.bites = self.pictures = 0
        self.detector = None

    def check(self, need_focus=True):
        if self.stop_event.is_set():
            raise Stopped("Stopped.")
        if need_focus and not self.screen.game_focused():
            raise FocusLost

    def pause(self, seconds, need_focus=True):
        end = time.monotonic() + seconds
        while True:
            self.check(need_focus)
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(left, 0.05))

    def wait_for_game(self, timeout=None):
        """Wait until the game is in front. Without a timeout, wait forever."""
        self.paused = True
        start = time.monotonic()
        hint = False
        while not self.screen.game_focused():
            waited = time.monotonic() - start
            if timeout and waited > timeout:
                raise Stopped("The game window did not come to the front. " + self.title_help())
            if not hint and waited > self.FOCUS_WAIT:
                hint = True
                print(self.title_help())
            self.pause(0.1, need_focus=False)
        self.pause(1)
        self.screen.locate()
        self.paused = False

    def title_help(self):
        return (f'Looking for a window titled "{self.screen.window_title}". The active one is '
                f'"{foreground_title()}". If that is the game, set window_title in config.json.')

    def run(self):
        """Fish until something stops the loop. Blocks the calling thread."""
        failed = 0
        try:
            while True:
                try:
                    if not self.screen.game_focused():
                        print("Waiting for the game window. Fishing goes on when you switch to it.")
                    self.wait_for_game()
                    print(f"Fishing in zone {self.zone}.")
                    self.schedule_break()
                    while True:
                        self.maybe_break()
                        self.use_items()
                        if self.fish_once():
                            failed = 0
                            continue
                        failed += 1
                        if failed >= self.config.max_failed_casts:
                            path = save_image(DEBUG_DIR / "bobber_not_found.png", self.screen.grab())
                            raise Stopped(f"Stopped: bobber not found in {failed} casts in a row. "
                                          f"Calibrate with C. Screenshot: {path}")
                except FocusLost:
                    self.paused = True
        except Stopped as reason:
            print(reason)
        except FailSafeError:
            print("Stopped: the mouse is in a corner of the screen.")
        finally:
            print(f"Casts: {self.casts}. Bites detected: {self.bites}.")

    def set_lure(self, enabled):
        """Can be called while fishing. Turning it on applies a lure at once."""
        self.config.lure_enabled = enabled
        self.lure_time = None
        self.next_lure_time = None

    def schedule_break(self):
        if not self.config.break_enabled:
            self.next_break = None
            return
        delay, _ = self.human.break_schedule()
        self.next_break = time.monotonic() + delay

    def maybe_break(self):
        if self.next_break is None or time.monotonic() < self.next_break:
            return
        delay, duration = self.human.break_schedule()
        print(f"Taking a break for {duration:.0f} s")
        self.pause(duration)
        self.next_break = time.monotonic() + delay

    def use_items(self):
        config = self.config
        now = time.monotonic()
        if config.clams_enabled and now >= self.next_clams_time:
            print("Opening clams...")
            for _ in range(self.human.clams_count()):
                self.press(config.clams_key)
                self.pause(self.human.clams_pause())
            self.next_clams_time = now + self.human.interval(config.clams_interval)
        if config.lure_enabled and (self.next_lure_time is None or now >= self.next_lure_time):
            # Wait a little so pressing the lure does not overlap looting a fish
            self.pause(self.human.lure_delay())
            if not config.lure_enabled:
                return
            now = time.monotonic()
            print("Putting the lure on the rod...")
            self.press(config.lure_key)
            self.pause(self.human.lure_settle())
            self.lure_time = now
            self.next_lure_time = now + self.human.interval(config.lure_interval)

    def press(self, key):
        self.check()
        self.human.press(key)

    def fish_once(self):
        """One cast. Returns False only if the bobber was not found."""
        self.pause(self.human.idle_before_cast())
        self.casts += 1
        print(f"Cast {self.casts}")
        self.press(self.config.cast_key)
        cast_time = time.monotonic()
        self.pause(self.human.idle_after_cast())

        match = self.find()
        if match is None:
            return False
        self.check()
        target = self.human.jitter_point(match.aim, match.box)
        self.human.move_to(*self.screen.to_desktop(target))
        self.pause(self.human.hover())  # let the mouse-over highlight settle

        if self.watch(match.point, cast_time + self.config.fishing_timeout):
            self.bites += 1
            print(f"Bite detected! After {time.monotonic() - cast_time:.1f} s ({self.detector.describe()})")
            self.pause(self.human.reaction())
            self.human.click("right")
        else:
            print(f"No bite before the timeout ({self.detector.describe()})")
        return True

    def find(self, attempts=10):
        best = None
        for _ in range(attempts):
            image = self.screen.grab()
            match = find_bobber(image, self.templates, self.config)
            if match and match.found:
                if match.score < self.config.match_threshold + self.LOW_MARGIN:
                    x, y = match.point
                    self.keep_picture("low", image[max(0, y - 80):y + 80, max(0, x - 80):x + 80])
                print(f"Bobber found (score {match.score:.2f}, colour {match.contrast:.2f})")
                return match
            if match and (best is None or match.score > best.score):
                best = match
            self.pause(0.1)
        if best:
            print(f"Bobber not found (best score {best.score:.2f}, colour {best.contrast:.2f})")
            self.keep_picture("missed", image)
        return None

    def keep_picture(self, reason, image):
        """Save what was hard to recognise, to improve the template later."""
        if self.pictures < self.MAX_PICTURES:
            self.pictures += 1
            save_image(LOGS_DIR / f"{datetime.now():%Y%m%d_%H%M%S}_{reason}.png", image)

    def watch(self, point, end):
        x, y = point
        margin = self.WATCH_MARGIN
        box = (max(0, x - margin), max(0, y - margin),
               min(self.screen.width, x + margin), min(self.screen.height, y + margin))
        center = (x - box[0], y - box[1])
        detector = self.detector = make_detector(self.zone, self.config)
        while time.monotonic() < end:
            start = time.monotonic()
            self.check()
            if detector.update(self.screen.grab(box), center):
                return True
            time.sleep(max(0, self.FRAME_TIME - (time.monotonic() - start)))
        return False