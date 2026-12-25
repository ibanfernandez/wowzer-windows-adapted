import time
from datetime import datetime
from threading import Event, Thread

import cv2 as cv

from config import ASSETS_DIR, DEBUG_DIR, load_config
from fishing.fishing_agent import FishingAgent, Stopped, save_image
from fishing.vision import AUTO, ZONES, find_bobber, load_templates
from screen import Screen


class App:
    def __init__(self):
        self.zone = AUTO
        self.stop_event = Event()
        self.thread = None

    @property
    def fishing(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self):
        if self.fishing:
            print("Already fishing.")
            return
        config = load_config()  # read again, so edits apply without a restart
        self.stop_event.clear()
        self.thread = Thread(target=self._fish, args=(config, self.zone), name="fishing", daemon=True)
        self.thread.start()

    def _fish(self, config, zone):
        screen = Screen(config.window_title)
        try:
            FishingAgent(config, screen, self.stop_event, zone).run()
        except Exception as error:
            print(f"Fishing stopped by an error: {error!r}")
        finally:
            screen.close()

    def stop(self):
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=5)

    def capture_game(self, config):
        """Wait for the game window and return one image of it."""
        screen = Screen(config.window_title)
        try:
            print("Cast your line by hand and leave the bobber in view.")
            FishingAgent(config, screen, Event(), self.zone).wait_for_game()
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
        config = load_config()
        image = self.capture_game(config)
        match = find_bobber(image, load_templates(ASSETS_DIR), config.match_scales, config.search_region)
        if match is None:
            raise Stopped("The search region is smaller than the template.")
        found = match.score >= config.match_threshold
        color = (0, 255, 0) if found else (0, 0, 255)
        cv.rectangle(image, match.box[:2], match.box[2:], color, 2)
        cv.drawMarker(image, match.point, color, cv.MARKER_CROSS, 20, 2)
        path = save_image(DEBUG_DIR / "test.png", image)
        print(f"{'FOUND' if found else 'NOT FOUND'}: score {match.score:.2f} "
              f"(needs {config.match_threshold}) with {match.name}. See {path}")

    def calibrate(self):
        """Save a new bobber template from the game."""
        image = self.capture_game(load_config())
        save_image(DEBUG_DIR / "calibration.png", image)
        title = "Draw a tight box around the bobber, then press ENTER (C cancels)"
        cv.namedWindow(title, cv.WINDOW_NORMAL)
        cv.resizeWindow(title, 1600, 900)
        cv.setWindowProperty(title, cv.WND_PROP_TOPMOST, 1)
        x, y, width, height = cv.selectROI(title, image, showCrosshair=False)
        cv.destroyAllWindows()
        if width < 8 or height < 8:
            print("Calibration cancelled: the box is empty or smaller than 8x8 pixels.")
            return
        name = f"calibrated_{datetime.now():%Y%m%d_%H%M%S}.png"
        path = save_image(ASSETS_DIR / name, image[y:y + height, x:x + width])
        print(f"Saved {path}. Check it with T. Delete the file to undo.")

    def choose_zone(self):
        print("Enter zone name (Auto works in any zone): " + ", ".join(ZONES))
        name = input().strip().title()
        if name not in ZONES:
            print(f"Unknown zone. Still using {self.zone}.")
            return
        self.zone = name
        print(f"Zone {name} set." + (" It applies the next time you start." if self.fishing else ""))


def print_menu():
    print("Enter a command:")
    print("\tC\tCalibrate: save how the bobber looks in your game.")
    print("\tT\tTest: check that the bobber is found, without clicking.")
    print("\tF\tStart fishing.")
    print("\tP\tStop fishing.")
    print("\tZ\tSet zone.")
    print("\tQ\tQuit wowzer.")


def run():
    app = App()
    print_menu()
    while True:
        try:
            command = input().strip().lower()
        except EOFError:
            command = "q"
        if command == "q":
            app.stop()
            print("Done.")
            return
        if command in ("c", "t") and app.fishing:
            print("Stop fishing first with P.")
            continue
        actions = {"c": app.calibrate, "t": app.test, "f": app.start, "p": app.stop, "z": app.choose_zone}
        if command not in actions:
            print("Invalid entry.")
            print_menu()
            continue
        try:
            actions[command]()
        except (Stopped, RuntimeError, ValueError, TypeError) as error:
            print(error)