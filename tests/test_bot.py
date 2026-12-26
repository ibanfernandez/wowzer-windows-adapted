"""Tests that need neither the game nor real mouse and keyboard input."""
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event, Timer
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import cv2 as cv
import numpy as np

import main
import screen as screen_module
import ui
from config import Config, load_config
from fishing import fishing_agent
from fishing.fishing_agent import FishingAgent
from fishing.vision import AUTO, ZONES, ColorBite, MotionBite, find_bobber, is_bite_color, load_templates, make_detector

ASSETS = ROOT / "src" / "fishing" / "assets"


def spot(name):
    return cv.imread(str(ROOT / "img" / name))


def original_templates():
    with mock.patch.object(Path, "glob", return_value=[]):
        return load_templates(ASSETS)


def shift_down(image, pixels):
    """Move everything down, as when the bobber sinks."""
    return cv.warpAffine(image, np.float32([[1, 0, 0], [0, 1, pixels]]),
                         image.shape[1::-1], borderMode=cv.BORDER_REPLICATE)


class FindBobber(unittest.TestCase):
    def find(self, name):
        # The Azshara picture is hazy
        config = Config(min_color_contrast=0.08) if name.startswith("Azshara") else Config()
        return find_bobber(spot(name), original_templates(), config)

    def test_forever_water_is_not_a_bobber(self):
        image = spot("Forever spot.png")
        image[135:220, 300:395] = image[235:320, 300:395]  # cover the bobber with water
        match = find_bobber(image, original_templates(), Config())
        self.assertGreater(match.score, 0.725)  # the shape alone would be fooled
        self.assertFalse(match.found)

    def test_finds_it_in_known_spots(self):
        # Boxes around the visible cork: left, top, right, bottom
        corks = {"Azshara spot.jpg": (962, 37, 987, 51), "Tanaris spot.png": (1017, 93, 1048, 128),
                 "Forever spot.png": (350, 175, 384, 212)}
        for name, (left, top, right, bottom) in corks.items():
            match = self.find(name)
            self.assertTrue(match.found, name)
            self.assertTrue(left < match.point[0] < right, (name, match.point))
            self.assertTrue(top < match.point[1] < bottom, (name, match.point))

    def test_rejects_unknown_light(self):
        self.assertFalse(self.find("Fishing Example.png").found)

    def test_calibrated_template_replaces_original(self):
        image = spot("Fishing Example.png")
        with tempfile.TemporaryDirectory(prefix="calibración ") as folder:
            fishing_agent.save_image(Path(folder) / "calibrated_1.png", image[420:480, 628:716])
            templates = load_templates(Path(folder))
        match = find_bobber(image, templates, Config())
        self.assertTrue(match.found)
        self.assertGreater(match.score, 0.95)
        self.assertEqual(match.point, (672, 450))


class Bites(unittest.TestCase):
    def setUp(self):
        self.water = spot("Tanaris spot.png")[55:145, 988:1078]

    def play(self, offsets):
        detector = MotionBite(5, 0.35)
        return [detector.update(shift_down(self.water, dy), (45, 45)) for dy in offsets]

    def test_works_on_the_forever_bobber(self):
        self.water = spot("Forever spot.png")[140:230, 322:412]
        self.test_floating_is_not_a_bite()
        self.test_sinking_is_a_bite()

    def test_colour_zones_use_the_original_pixel(self):
        image = np.zeros((90, 90, 3), np.uint8)
        image[25, 53] = 255  # 8 right and 20 up from the cork
        self.assertTrue(ColorBite({"v_above": 200}).update(image, (45, 45)))
        self.assertFalse(ColorBite({"v_above": 200}).update(image, (40, 45)))

    def test_floating_is_not_a_bite(self):
        floating = [round(2 * np.sin(n / 5)) for n in range(300)]
        self.assertFalse(any(self.play(floating)))

    def test_sinking_is_a_bite(self):
        floating = [round(2 * np.sin(n / 5)) for n in range(100)]
        result = self.play(floating + [9, 9, 9])
        self.assertFalse(any(result[:100]))
        self.assertTrue(result[-1])

    def test_single_frame_glint_is_ignored(self):
        self.assertFalse(any(self.play([0] * 40 + [9] + [0] * 10)))

    def test_every_colour_zone_can_detect(self):
        pixels = [(h, s, v) for h in (0, 100) for s in (0, 255) for v in (0, 100, 255)]
        for zone, rule in ZONES.items():
            if zone != AUTO:
                self.assertTrue(any(is_bite_color(p, rule) for p in pixels), zone)


class FakeScreen:
    window_title = "game"

    def __init__(self, image, bite_after=60):
        self.image, self.bite_after, self.frames, self.focused = image, bite_after, 0, True
        self.height, self.width = image.shape[:2]

    def game_focused(self):
        return self.focused

    def locate(self):
        pass

    def to_desktop(self, point):
        return point

    def grab(self, box=None):
        if box is None:
            self.frames = 0
            return self.image
        self.frames += 1
        x1, y1, x2, y2 = box
        view = self.image[y1:y2, x1:x2]
        return shift_down(view, 9) if self.frames > self.bite_after else view


class Loop(unittest.TestCase):
    def setUp(self):
        self.gui = mock.patch.object(fishing_agent, "pyautogui").start()
        self.gui.FailSafeException = RuntimeError
        mock.patch.object(fishing_agent.random, "uniform", return_value=0).start()
        mock.patch.object(fishing_agent, "load_templates", return_value=original_templates()).start()
        mock.patch.object(FishingAgent, "FRAME_TIME", 0).start()
        self.save = mock.patch.object(fishing_agent, "save_image").start()
        mock.patch("builtins.print").start()
        self.addCleanup(mock.patch.stopall)

    def agent(self, screen, **settings):
        return FishingAgent(Config(**settings), screen, Event(), AUTO)

    def test_clicks_on_bite_and_stops(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")))
        self.gui.rightClick.side_effect = agent.stop_event.set
        agent.run()
        self.assertEqual((agent.casts, agent.bites), (1, 1))
        self.gui.press.assert_called_once_with("1")

    def test_pictures_are_limited(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")))
        for _ in range(100):
            agent.keep_picture("low", agent.screen.image)
        self.assertEqual(self.save.call_count, agent.MAX_PICTURES)

    def test_timeout_does_not_click(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png"), 10**9), fishing_timeout=1)
        self.assertTrue(agent.fish_once())
        self.gui.rightClick.assert_not_called()

    def test_gives_up_when_bobber_is_never_found(self):
        agent = self.agent(FakeScreen(np.zeros((300, 400, 3), np.uint8)), max_failed_casts=2)
        with mock.patch.object(agent, "find", return_value=None):
            agent.run()
        self.assertEqual(agent.casts, 2)
        self.save.assert_called_once()
        self.gui.rightClick.assert_not_called()

    def test_lure_is_applied_and_renewed(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")), lure_enabled=True)
        with mock.patch.object(agent, "pause"), mock.patch.object(fishing_agent.time, "monotonic") as now:
            for now.return_value in (1000, 1300, 1604, 1606):
                agent.use_items()
            self.assertEqual(self.gui.press.call_args_list, [mock.call("2")] * 2)
            agent.set_lure(False)
            now.return_value = 9000
            agent.use_items()
            self.assertEqual(self.gui.press.call_count, 2)

    def test_pauses_without_focus_and_goes_on(self):
        screen = FakeScreen(spot("Tanaris spot.png"))
        agent = self.agent(screen)
        focus = []

        def lose_focus(key):
            if agent.casts == 1:
                screen.focused = False

        def game_focused():
            if not screen.focused:
                focus.append(agent.paused)
                screen.focused = len(focus) > 4  # the user comes back
                return False
            return True

        self.gui.press.side_effect = lose_focus
        self.gui.rightClick.side_effect = agent.stop_event.set
        with mock.patch.object(screen, "game_focused", game_focused):
            agent.run()
        self.assertEqual((agent.casts, agent.bites), (2, 1))
        self.assertTrue(focus[-1])
        self.assertFalse(agent.paused)

    def test_can_be_stopped_while_paused(self):
        screen = FakeScreen(spot("Tanaris spot.png"))
        screen.focused = False
        agent = self.agent(screen)
        Timer(0.3, agent.stop_event.set).start()
        agent.run()
        self.assertEqual(agent.casts, 0)
        self.gui.press.assert_not_called()

    def test_no_input_without_focus(self):
        screen = FakeScreen(spot("Tanaris spot.png"))
        agent = self.agent(screen)
        screen.focused = False
        with self.assertRaises(fishing_agent.FocusLost):
            agent.press("1")
        self.gui.press.assert_not_called()


class Settings(unittest.TestCase):
    def test_project_config_is_valid(self):
        config = load_config().for_zone("Ventormenta")
        self.assertTrue(config.lure_enabled)
        match = find_bobber(spot("Forever spot.png"), load_templates(ASSETS), config)
        self.assertTrue(match.found)
        self.assertTrue(350 < match.point[0] < 384 and 150 < match.point[1] < 212, match.point)

    def test_unknown_setting_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text('{"cast": "1"}')
            with self.assertRaisesRegex(ValueError, "cast"):
                load_config(path)

    def test_zone_key_goes_through_all_zones(self):
        app = main.App()
        seen = []
        with mock.patch("builtins.print"):
            for _ in range(len(ZONES) + 1):
                seen.append(app.zone)
                app.handle("z")
        self.assertEqual(seen[0], "Ventormenta")
        self.assertEqual(set(seen), {"Ventormenta", *ZONES})
        self.assertEqual(app.zone, "Ventormenta")

    def test_hotkey_fires_once_per_press(self):
        with mock.patch.object(screen_module, "user32") as user32:
            user32.GetAsyncKeyState.return_value = 0
            key = screen_module.HotKey("f10")
            states = [0, -32767, -32768, -32768, 0, 1, 0]
            user32.GetAsyncKeyState.side_effect = states
            self.assertEqual([key.pressed() for _ in states],
                             [False, True, False, False, False, True, False])

    def test_hotkey_starts_and_stops(self):
        app = main.App()
        with mock.patch.object(app.hotkey, "pressed", return_value=True), \
                mock.patch.object(app, "start") as start, mock.patch.object(app, "stop") as stop:
            app.check_hotkey()
            start.assert_called_once()
            with mock.patch.object(main.App, "fishing", True):
                app.check_hotkey()
            stop.assert_called_once()

    def test_panel_saves_the_log(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "logs" / "a.log"
            panel = ui.Panel(lambda: [], path)
            panel.terminal = mock.Mock()
            print("Picó", file=panel)
            self.assertRegex(path.read_text(encoding="utf-8"), r"^\d\d:\d\d:\d\d Picó\n$")

    def test_panel_keeps_controls_visible(self):
        app = main.App("0")
        log = [f"line {n}" for n in range(100)] + ["word " * 60]
        lines = ui.layout(app.header(), log, 79, 24)
        self.assertEqual(len(lines), 24)
        self.assertTrue(all(len(line) <= 79 for line in lines))
        self.assertTrue(any("[L] Lure" in line for line in lines[:6]))
        self.assertIn("word", lines[-1])
        narrow = "\n".join(ui.layout(app.header(), log, 48, 24))
        for item in ("[F] Start", "[P] Stop", "[F10] Start/stop from any window", "[L] Lure on/off", "[Z] Next zone",
                     "[T] Test bobber", "[C] Calibrate", "[Q] Quit", "Lure: on"):
            self.assertIn(item, narrow)

    def test_preset_changes_only_its_zone(self):
        config = Config(presets={"Ventormenta": {"dip_pixels": 3}})
        self.assertEqual(config.for_zone("Ventormenta").dip_pixels, 3)
        self.assertEqual(config.for_zone(AUTO).dip_pixels, 5)
        self.assertIsInstance(make_detector("Ventormenta", config), MotionBite)
        self.assertIsInstance(make_detector("Stormwind", config), ColorBite)


if __name__ == "__main__":
    unittest.main()