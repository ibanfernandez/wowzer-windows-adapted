"""Tests that need neither the game nor real mouse and keyboard input."""
import random
import statistics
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
from human.humanizer import FailSafeError, Humanizer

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

    def place_cursor(self, point):
        self.cursor = point

    def grab(self, box=None):
        if box is None:
            self.frames = 0
            return self.image
        self.frames += 1
        x1, y1, x2, y2 = box
        view = self.image[y1:y2, x1:x2]
        return shift_down(view, 9) if self.frames > self.bite_after else view


class FakeHuman:
    """Humanizer stand-in with fixed delays and no real input."""

    def __init__(self):
        self.press = mock.Mock()
        self.click = mock.Mock()
        self.move_to = mock.Mock()
        self.wait = None

    @staticmethod
    def interval(base):
        return base

    @staticmethod
    def idle_before_cast():
        return 0

    @staticmethod
    def idle_after_cast():
        return 0

    @staticmethod
    def hover():
        return 0

    @staticmethod
    def reaction():
        return 0

    @staticmethod
    def lure_settle():
        return 0

    @staticmethod
    def lure_delay():
        return 0

    @staticmethod
    def clams_count():
        return 20

    @staticmethod
    def clams_pause():
        return 0

    @staticmethod
    def break_schedule():
        return 10**9, 0

    @staticmethod
    def jitter_point(point, box):
        return point


class Loop(unittest.TestCase):
    def setUp(self):
        self.gui = FakeHuman()
        mock.patch.object(fishing_agent, "load_templates", return_value=original_templates()).start()
        mock.patch.object(FishingAgent, "FRAME_TIME", 0).start()
        self.save = mock.patch.object(fishing_agent, "save_image").start()
        mock.patch("builtins.print").start()
        self.addCleanup(mock.patch.stopall)

    def agent(self, screen, **settings):
        return FishingAgent(Config(**settings), screen, Event(), AUTO, human=self.gui)

    def test_clicks_on_bite_and_stops(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")))
        self.gui.click.side_effect = lambda *_: agent.stop_event.set()
        agent.run()
        self.assertEqual((agent.casts, agent.bites), (1, 1))
        self.gui.press.assert_called_once_with("1")
        self.gui.click.assert_called_once_with("right")

    def test_cursor_ends_on_the_cork(self):
        screen = FakeScreen(spot("Forever spot.png"))
        agent = self.agent(screen)
        agent.templates = load_templates(ASSETS)
        self.assertTrue(agent.fish_once())
        self.gui.move_to.assert_called_once()
        x, y = self.gui.move_to.call_args[0]
        self.assertTrue(350 < x < 384 and 175 < y < 212, (x, y))
        self.assertFalse(hasattr(screen, "cursor"))  # no final jump with place_cursor

    def test_pictures_are_limited(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")))
        for _ in range(100):
            agent.keep_picture("low", agent.screen.image)
        self.assertEqual(self.save.call_count, agent.MAX_PICTURES)

    def test_timeout_does_not_click(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png"), 10**9), fishing_timeout=1)
        self.assertTrue(agent.fish_once())
        self.gui.click.assert_not_called()

    def test_gives_up_when_bobber_is_never_found(self):
        agent = self.agent(FakeScreen(np.zeros((300, 400, 3), np.uint8)), max_failed_casts=2)
        with mock.patch.object(agent, "find", return_value=None):
            agent.run()
        self.assertEqual(agent.casts, 2)
        self.save.assert_called_once()
        self.gui.click.assert_not_called()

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

    def test_lure_waits_before_pressing_it(self):
        agent = self.agent(FakeScreen(spot("Tanaris spot.png")), lure_enabled=True)
        self.gui.lure_delay = lambda: 1.37
        events = []
        agent.pause = lambda seconds, need_focus=True: events.append(("pause", seconds))
        self.gui.press.side_effect = lambda key: events.append(("press", key))
        agent.use_items()
        self.assertEqual(events[:2], [("pause", 1.37), ("press", "2")])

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
        self.gui.click.side_effect = lambda *_: agent.stop_event.set()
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


class FakeBackend:
    """Remembers mouse movements and key events instead of sending them."""

    def __init__(self, x=100, y=100, width=1920, height=1080):
        self.x, self.y = x, y
        self.width, self.height = width, height
        self.moves, self.absolute_moves, self.downs, self.ups, self.keys = [], [], [], [], []
        self.path = [(x, y)]

    def cursor_position(self):
        return self.x, self.y

    def screen_size(self):
        return self.width, self.height

    def move(self, dx, dy):
        self.x += dx
        self.y += dy
        self.moves.append((dx, dy))
        self.path.append((self.x, self.y))

    def move_absolute(self, x, y):
        self.x, self.y = x, y
        self.absolute_moves.append((x, y))
        self.path.append((x, y))

    def mouse_down(self, button="right"):
        self.downs.append(button)

    def mouse_up(self, button="right"):
        self.ups.append(button)

    def key_down(self, key):
        self.keys.append(("down", key))

    def key_up(self, key):
        self.keys.append(("up", key))


class FakeClock:
    def __init__(self):
        self.value = 0.0
        self.waits = []

    def now(self):
        return self.value

    def wait(self, seconds):
        if seconds > 0:
            self.waits.append(seconds)
            self.value += seconds


def make_human(seed=1, **settings):
    backend, clock = FakeBackend(), FakeClock()
    human = Humanizer(Config(**settings), rng=random.Random(seed), backend=backend, now=clock.now)
    human.wait = clock.wait
    return human, backend, clock


def deviation_from_line(path):
    (x0, y0), (x1, y1) = path[0], path[-1]
    length = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    if length == 0:
        return 0.0
    return max(abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / length for x, y in path)


class HumanizerBehaviour(unittest.TestCase):
    def test_reaction_is_skewed_and_never_instant(self):
        human, _, _ = make_human()
        values = [human.reaction() for _ in range(4000)]
        self.assertGreaterEqual(min(values), 0.14)
        self.assertLessEqual(max(values), 1.1)
        self.assertTrue(0.24 < statistics.mean(values) < 0.40)
        self.assertLess(statistics.median(values), statistics.mean(values))

    def test_idle_has_occasional_long_pauses(self):
        human, _, _ = make_human()
        values = [human.idle_before_cast() for _ in range(3000)]
        self.assertGreater(sum(value > 3.5 for value in values), 100)
        self.assertGreater(statistics.median(values), 0.8)
        self.assertGreater(len(set(round(value, 3) for value in values)), 1000)

    def test_mouse_path_uses_absolute_positions_without_a_jump(self):
        human, backend, _ = make_human(seed=5)
        start = backend.x, backend.y = 400, 300
        backend.path = [start]
        human.move_to(900, 420)
        self.assertEqual(backend.cursor_position(), (900, 420))
        self.assertEqual(backend.moves, [])  # no relative steps that acceleration can skew
        self.assertGreater(len(backend.absolute_moves), 30)
        steps = [max(abs(x1 - x0), abs(y1 - y0))
                 for (x0, y0), (x1, y1) in zip(backend.path, backend.path[1:])]
        self.assertLess(max(steps), 80)
        self.assertEqual(backend.absolute_moves[-1], (900, 420))
        self.assertGreater(deviation_from_line(backend.path), 0.5)
        self.assertNotEqual(backend.path, [start, (900, 420)])

    def test_mouse_duration_grows_with_distance(self):
        human, backend, _ = make_human(seed=7)
        short, long = [], []
        for _ in range(300):
            short.append(human.move_duration(40))
            long.append(human.move_duration(800))
        self.assertGreater(statistics.median(long), statistics.median(short) * 1.5)
        self.assertGreater(len(set(round(v, 3) for v in short + long)), 200)
        for distance in (4, 60, 400, 900):
            backend.x, backend.y = 900, 500
            target = (900 + distance, 500)
            human.move_to(*target)
            self.assertEqual(backend.cursor_position(), target)

    def test_click_and_key_have_variable_hold(self):
        human, backend, clock = make_human(seed=3)
        human.click("right")
        self.assertEqual((backend.downs, backend.ups), (["right"], ["right"]))
        self.assertTrue(0.05 <= clock.waits[-1] <= 0.16)
        human.press("1")
        self.assertEqual(backend.keys, [("down", "1"), ("up", "1")])
        self.assertTrue(0.05 <= clock.waits[-1] <= 0.19)
        human.press("f10")
        self.assertEqual(backend.keys[-2:], [("down", "f10"), ("up", "f10")])

    def test_click_point_varies_but_stays_on_the_cork(self):
        human, _, _ = make_human(seed=9)
        box = (340, 150, 390, 220)
        points = [human.jitter_point((365, 190), box) for _ in range(200)]
        self.assertGreater(len(set(points)), 1)
        self.assertTrue(all(abs(x - 365) <= 1 and abs(y - 190) <= 1 for x, y in points))
        for x, y in points:
            self.assertTrue(box[0] <= x < box[2] and box[1] <= y < box[3])

    def test_lure_delay_is_random_and_wide(self):
        human, _, _ = make_human(seed=15)
        delays = [human.lure_delay() for _ in range(1000)]
        self.assertTrue(all(0.5 <= delay <= 3.5 for delay in delays))
        self.assertGreater(statistics.pstdev(delays), 0.3)
        self.assertLess(min(delays), 0.8)
        self.assertGreater(max(delays), 2.5)

    def test_lure_and_clams_are_not_exact(self):
        human, _, _ = make_human(seed=11)
        intervals = [human.interval(605) for _ in range(500)]
        self.assertGreater(min(intervals), 605 * 0.775)
        self.assertLess(max(intervals), 605 * 1.305)
        self.assertGreater(statistics.pstdev(intervals), 10)
        self.assertGreater(len(set(human.clams_count() for _ in range(200))), 2)
        pauses = [human.clams_pause() for _ in range(500)]
        self.assertGreater(statistics.pstdev(pauses), 0.02)
        self.assertGreater(max(pauses), 0.45)

    def test_break_schedule_is_random_within_range(self):
        human, _, _ = make_human(seed=13)
        schedules = [human.break_schedule() for _ in range(500)]
        self.assertTrue(all(1500 <= delay <= 4200 for delay, _ in schedules))
        self.assertTrue(all(120 <= duration <= 600 for _, duration in schedules))
        self.assertGreater(statistics.pstdev([delay for delay, _ in schedules]), 100)

    def test_profiles_change_the_person(self):
        subtle, _, _ = make_human(seed=1, human_profile="subtle")
        cautious, _, _ = make_human(seed=1, human_profile="cautious")
        self.assertLess(subtle.persona.speed, cautious.persona.speed)
        self.assertLess(subtle.persona.tremor, cautious.persona.tremor)

    def test_mouse_in_a_corner_stops(self):
        backend = FakeBackend(x=0, y=0)
        human = Humanizer(Config(), rng=random.Random(1), backend=backend)
        human.wait = lambda _: None
        with self.assertRaises(FailSafeError):
            human.move_to(500, 500)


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

    def test_human_settings_are_validated(self):
        good = load_config()
        self.assertEqual(good.human_profile, "balanced")
        for data, message in (({"human_profile": "turbo"}, "human_profile"),
                              ({"break_after": [100, 50]}, "break_after"),
                              ({"lapse_chance": 2}, "lapse_chance"),
                              ({"lure_jitter": -1}, "lure_jitter")):
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / "config.json"
                path.write_text(__import__("json").dumps(data))
                with self.assertRaisesRegex(ValueError, message):
                    load_config(path)


if __name__ == "__main__":
    unittest.main()