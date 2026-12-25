"""Tests that need neither the game nor real mouse and keyboard input."""
import sys
import tempfile
import unittest
from pathlib import Path
from threading import Event
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

import cv2 as cv
import numpy as np

import main
from config import Config, load_config
from fishing import fishing_agent
from fishing.fishing_agent import FishingAgent
from fishing.vision import AUTO, ZONES, MotionBite, find_bobber, is_bite_color, load_templates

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
        config = Config()
        return find_bobber(spot(name), original_templates(), config.match_scales, config.search_region)

    def test_finds_it_in_known_spots(self):
        for name, (x, y) in {"Azshara spot.jpg": (975, 35), "Tanaris spot.png": (1033, 100)}.items():
            match = self.find(name)
            self.assertGreaterEqual(match.score, 0.725)
            self.assertLess(abs(match.point[0] - x), 25)
            self.assertLess(abs(match.point[1] - y), 25)

    def test_rejects_unknown_light(self):
        self.assertLess(self.find("Fishing Example.png").score, 0.725)

    def test_calibrated_template_replaces_original(self):
        image = spot("Fishing Example.png")
        with tempfile.TemporaryDirectory(prefix="calibración ") as folder:
            fishing_agent.save_image(Path(folder) / "calibrated_1.png", image[420:480, 628:716])
            templates = load_templates(Path(folder))
        match = find_bobber(image, templates, (1.0, 0.9, 1.1), Config().search_region)
        self.assertGreater(match.score, 0.95)
        self.assertEqual(match.point, (672, 450))


class Bites(unittest.TestCase):
    def setUp(self):
        self.water = spot("Tanaris spot.png")[55:145, 988:1078]

    def play(self, offsets):
        detector = MotionBite(5, 0.35)
        return [detector.update(shift_down(self.water, dy), (45, 45)) for dy in offsets]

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
        mock.patch.object(fishing_agent, "function_key_pressed", return_value=False).start()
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

    def test_no_input_without_focus(self):
        screen = FakeScreen(spot("Tanaris spot.png"))
        agent = self.agent(screen)
        screen.focused = False
        with self.assertRaises(fishing_agent.Stopped):
            agent.press("1")
        self.gui.press.assert_not_called()


class Settings(unittest.TestCase):
    def test_project_config_is_valid(self):
        self.assertFalse(load_config().lure_enabled)

    def test_unknown_setting_is_reported(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "config.json"
            path.write_text('{"cast": "1"}')
            with self.assertRaisesRegex(ValueError, "cast"):
                load_config(path)

    def test_bad_zone_is_rejected(self):
        app = main.App()
        with mock.patch("builtins.input", return_value="Azsara"), mock.patch("builtins.print"):
            app.choose_zone()
        self.assertEqual(app.zone, AUTO)


if __name__ == "__main__":
    unittest.main()