import sys
import time
from datetime import datetime
from threading import Event, Thread

import cv2 as cv

from config import ASSETS_DIR, DEBUG_DIR, LOGS_DIR, load_config
from fishing.fishing_agent import FishingAgent, FocusLost, Stopped, save_image
from fishing.vision import ZONES, find_bobber, load_templates
from screen import HotKey, Screen
from ui import Panel, clock


class App:
    def __init__(self, version=""):
        config = load_config()
        self.version = version
        self.zone = config.zone
        self.lure = config.lure_enabled
        self.hotkey_name = config.start_stop_key.upper()
        self.hotkey = HotKey(config.start_stop_key)
        self.agent = None
        self.start_time = 0.0
        self.stop_event = Event()
        self.thread = None

    @property
    def fishing(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.fishing:
            print("Already fishing.")
            return
        config = load_config().for_zone(self.zone)  # read again, so edits apply without a restart
        config.lure_enabled = self.lure
        self.stop_event.clear()
        # The lure stays on the rod between sessions
        lure_time = self.agent.lure_time if self.agent else None
        self.start_time = time.monotonic()
        self.thread = Thread(target=self._fish, args=(config, self.zone, lure_time), name="fishing", daemon=True)
        self.thread.start()

    def _fish(self, config, zone, lure_time):
        screen = Screen(config.window_title)
        try:
            self.agent = FishingAgent(config, screen, self.stop_event, zone, lure_time)
            self.agent.run()
        except Exception as error:
            print(f"Fishing stopped by an error: {error!r}")
        finally:
            screen.close()

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)

    def check_hotkey(self):
        """Start or stop from any window."""
        if self.hotkey.pressed():
            self.handle("p" if self.fishing else "f")

    def capture_game(self, config):
        """Wait for the game window and return one image of it."""
        screen = Screen(config.window_title)
        try:
            print("Switch to the game, cast your line by hand and leave the bobber in view.")
            FishingAgent(config, screen, Event(), self.zone).wait_for_game(timeout=20)
            print("Taking the screenshot in 6 seconds...")
            time.sleep(6)
            image = screen.grab()
        finally:
            screen.close()
        if image.max() < 10:
            raise Stopped("The capture is black. Set the game to windowed (fullscreen) mode.")
        return image

    def test(self):
        """Show what the bot would click, without clicking."""
        config = load_config().for_zone(self.zone)
        image = self.capture_game(config)
        match = find_bobber(image, load_templates(ASSETS_DIR), config)
        if match is None:
            raise Stopped("The search region is smaller than the template.")
        color = (0, 255, 0) if match.found else (0, 0, 255)
        cv.rectangle(image, match.box[:2], match.box[2:], color, 2)
        cv.drawMarker(image, match.point, color, cv.MARKER_CROSS, 20, 2)
        path = save_image(DEBUG_DIR / "test.png", image)
        print(f"{'FOUND' if match.found else 'NOT FOUND'}: "
              f"score {match.score:.2f} (needs {config.match_threshold}), "
              f"colour {match.contrast:.2f} (needs {config.min_color_contrast}), "
              f"with {match.name}. See {path}")

    def calibrate(self):
        """Save a new bobber template from the game."""
        image = self.capture_game(load_config())
        save_image(DEBUG_DIR / "calibration.png", image)
        title = "Draw a tight box around the bobber, then press ENTER (C cancels)"
        cv.namedWindow(title, cv.WINDOW_NORMAL)
        cv.resizeWindow(title, 1600, 900)
        cv.setWindowProperty(title, cv.WND_PROP_TOPMOST, 1)
        x, y, width, height = cv.selectROI(title, image, showCrosshair=False, printNotice=False)
        cv.destroyAllWindows()
        if width < 8 or height < 8:
            print("Calibration cancelled: the box is empty or smaller than 8x8 pixels.")
            return
        name = f"calibrated_{datetime.now():%Y%m%d_%H%M%S}.png"
        path = save_image(ASSETS_DIR / name, image[y:y + height, x:x + width])
        print(f"Saved {path}. Check it with T. Delete the file to undo.")

    def next_zone(self):
        zones = list(dict.fromkeys([*load_config().presets, *ZONES]))
        position = zones.index(self.zone) if self.zone in zones else -1
        self.zone = zones[(position + 1) % len(zones)]
        print(f"Zone {self.zone}." + (" It applies the next time you start." if self.fishing else ""))

    def toggle_lure(self):
        self.lure = not self.lure
        if self.agent:
            self.agent.set_lure(self.lure)
        print("Lure on: it goes on the rod before the next cast." if self.lure else "Lure off.")

    def header(self):
        agent = self.agent
        state = "STOPPED"
        if self.fishing:
            state = "PAUSED " if agent and agent.paused else "FISHING "
            state += clock(time.monotonic() - self.start_time)
        lure = "on" if self.lure else "off"
        if self.lure and self.fishing and agent and agent.lure_time is not None:
            lure += ", next in " + clock(agent.lure_time + agent.config.lure_interval - time.monotonic())
        return [
            f"WOWZER {self.version} | {state} | Zone: {self.zone} | Lure: {lure}",
            f"Casts: {agent.casts if agent else 0} | Bites: {agent.bites if agent else 0}",
            "",
            f"[{self.hotkey_name}] Start/stop from any window   [F] Start   [P] Stop   [L] Lure on/off",
            "[Z] Next zone   [T] Test bobber   [C] Calibrate   [Q] Quit",
        ]

    def handle(self, command):
        """Run one command. Returns False to quit."""
        actions = {"c": self.calibrate, "t": self.test, "f": self.start,
                   "p": self.stop, "z": self.next_zone, "l": self.toggle_lure}
        if command == "q":
            self.stop()
            return False
        if command in ("c", "t") and self.fishing:
            print("Stop fishing first with P.")
        elif command in actions:
            try:
                actions[command]()
            except FocusLost:
                print("The game window lost focus. Try again.")
            except (Stopped, RuntimeError, ValueError, TypeError) as error:
                print(error)
        return True


def run(version=""):
    app = App(version)
    try:
        if not sys.stdin.isatty():
            print("\n".join(app.header()))
            for line in sys.stdin:
                if not app.handle(line.strip().lower()):
                    break
        else:
            log_path = LOGS_DIR / f"{datetime.now():%Y%m%d_%H%M%S}.log"
            with Panel(app.header, log_path) as panel:
                print(f"This log is saved in {log_path}")
                print("Ready. Press a key from the list above, without Enter.")
                while app.handle(panel.read_key(app.check_hotkey)):
                    panel.draw()
    except KeyboardInterrupt:
        app.stop()
    print("Done.")
