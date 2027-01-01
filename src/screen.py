"""Screen capture and Windows helpers. Create one Screen per thread."""
import ctypes
from ctypes import wintypes

import mss
import numpy as np

user32 = ctypes.WinDLL("user32")
user32.GetForegroundWindow.restype = wintypes.HWND
user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
user32.GetClientRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.ClientToScreen.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.POINT)]
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short


def foreground_title():
    buffer = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(user32.GetForegroundWindow(), buffer, 256)
    return buffer.value


class HotKey:
    """A key from f1 to f12 that works whatever window has focus."""

    def __init__(self, name):
        self.code = 0x70 + int(name[1:]) - 1
        self.down = False
        self.pressed()  # forget earlier presses

    def pressed(self):
        """True once per press, even if the key is held down."""
        state = user32.GetAsyncKeyState(self.code)
        down = bool(state & 0x8000)
        hit = (down or bool(state & 1)) and not self.down
        self.down = down
        return hit


class Screen:
    def __init__(self, window_title):
        self.window_title = window_title
        self._mss = mss.mss()
        self.left = self.top = self.width = self.height = 0

    def close(self):
        self._mss.close()

    def game_focused(self):
        return self.window_title.lower() in foreground_title().lower()

    def locate(self):
        """Use the focused game window as the capture area."""
        if self.window_title:
            hwnd = user32.GetForegroundWindow()
            rect, origin = wintypes.RECT(), wintypes.POINT()
            user32.GetClientRect(hwnd, ctypes.byref(rect))
            user32.ClientToScreen(hwnd, ctypes.byref(origin))
            self.left, self.top = origin.x, origin.y
            self.width, self.height = rect.right, rect.bottom
        else:
            # Windows always places the primary monitor at 0, 0
            self.left = self.top = 0
            self.width = user32.GetSystemMetrics(0)
            self.height = user32.GetSystemMetrics(1)
        if self.width < 100 or self.height < 100:
            raise RuntimeError("The game window is minimized or too small")

    def grab(self, box=None):
        """Return a BGR image. box is (left, top, right, bottom) in the window."""
        x1, y1, x2, y2 = box or (0, 0, self.width, self.height)
        shot = self._mss.grab({"left": self.left + x1, "top": self.top + y1,
                               "width": x2 - x1, "height": y2 - y1})
        return np.ascontiguousarray(np.asarray(shot)[:, :, :3])

    def place_cursor(self, point):
        """Put the cursor exactly there. Pointer acceleration does not apply."""
        if not user32.SetCursorPos(*self.to_desktop(point)):
            raise RuntimeError("Windows did not let the bot move the cursor")

    def to_desktop(self, point):
        return self.left + point[0], self.top + point[1]