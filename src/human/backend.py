"""Raw Windows input: relative mouse movement and keyboard scan codes."""
import ctypes
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_MOUSE = 0
INPUT_KEYBOARD = 1
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_ABSOLUTE = 0x8000
MOUSEEVENTF_VIRTUALDESK = 0x4000
KEYEVENTF_KEYUP = 0x0002

ULONG_PTR = ctypes.c_size_t


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD),
                ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wintypes.DWORD), ("union", _INPUTUNION)]


user32.SendInput.argtypes = [wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wintypes.UINT
user32.GetCursorPos.argtypes = [ctypes.POINTER(wintypes.POINT)]
user32.GetCursorPos.restype = wintypes.BOOL
user32.GetSystemMetrics.argtypes = [ctypes.c_int]
user32.GetSystemMetrics.restype = ctypes.c_int
user32.VkKeyScanW.argtypes = [wintypes.WCHAR]
user32.VkKeyScanW.restype = ctypes.c_short
user32.MapVirtualKeyW.argtypes = [wintypes.UINT, wintypes.UINT]
user32.MapVirtualKeyW.restype = wintypes.UINT

_BUTTONS = {
    "left": (MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP),
    "right": (MOUSEEVENTF_RIGHTDOWN, MOUSEEVENTF_RIGHTUP),
}


class WinBackend:
    """Sends events with SendInput, like a real relative mouse and keyboard."""

    def _send(self, event):
        if user32.SendInput(1, ctypes.byref(event), ctypes.sizeof(INPUT)) != 1:
            raise OSError(ctypes.get_last_error(), "SendInput failed")

    def _mouse(self, dx=0, dy=0, flags=0):
        event = INPUT()
        event.type = INPUT_MOUSE
        event.union.mi = MOUSEINPUT(dx=int(dx), dy=int(dy), mouseData=0, dwFlags=flags,
                                    time=0, dwExtraInfo=0)
        self._send(event)

    def move(self, dx, dy):
        self._mouse(dx, dy, MOUSEEVENTF_MOVE)

    def move_absolute(self, x, y):
        """Put the cursor at a desktop point, without pointer acceleration."""
        left = user32.GetSystemMetrics(76)  # SM_XVIRTUALSCREEN
        top = user32.GetSystemMetrics(77)  # SM_YVIRTUALSCREEN
        width = user32.GetSystemMetrics(78)  # SM_CXVIRTUALSCREEN
        height = user32.GetSystemMetrics(79)  # SM_CYVIRTUALSCREEN
        if width <= 1 or height <= 1:
            left = top = 0
            width, height = self.screen_size()
        norm_x = round((x - left) * 65535 / (width - 1))
        norm_y = round((y - top) * 65535 / (height - 1))
        norm_x = max(0, min(65535, norm_x))
        norm_y = max(0, min(65535, norm_y))
        self._mouse(norm_x, norm_y,
                    MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK)

    def mouse_down(self, button="right"):
        self._mouse(flags=_BUTTONS[button][0])

    def mouse_up(self, button="right"):
        self._mouse(flags=_BUTTONS[button][1])

    def key_down(self, key):
        vk, scan = self._key_codes(key)
        event = INPUT()
        event.type = INPUT_KEYBOARD
        event.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=0, time=0, dwExtraInfo=0)
        self._send(event)

    def key_up(self, key):
        vk, scan = self._key_codes(key)
        event = INPUT()
        event.type = INPUT_KEYBOARD
        event.union.ki = KEYBDINPUT(wVk=vk, wScan=scan, dwFlags=KEYEVENTF_KEYUP,
                                    time=0, dwExtraInfo=0)
        self._send(event)

    def _key_codes(self, key):
        if len(key) == 1:
            result = user32.VkKeyScanW(key)
            if result == -1:
                raise ValueError(f"Unknown key: {key}")
            vk = result & 0xFF
        elif key[0].lower() == "f" and key[1:].isdigit():
            number = int(key[1:])
            if not 1 <= number <= 12:
                raise ValueError(f"Unknown key: {key}")
            vk = 0x70 + number - 1
        else:
            raise ValueError(f"Unknown key: {key}")
        return vk, user32.MapVirtualKeyW(vk, 0)

    def cursor_position(self):
        point = wintypes.POINT()
        if not user32.GetCursorPos(ctypes.byref(point)):
            raise OSError(ctypes.get_last_error(), "GetCursorPos failed")
        return point.x, point.y

    def screen_size(self):
        return user32.GetSystemMetrics(0), user32.GetSystemMetrics(1)
