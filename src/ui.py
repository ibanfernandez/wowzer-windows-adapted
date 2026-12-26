"""Terminal panel: fixed status and controls on top, scrolling log below."""
import msvcrt
import os
import shutil
import sys
import textwrap
import threading
import time
from collections import deque


def clock(seconds):
    minutes, seconds = divmod(max(0, int(seconds)), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"


def flow(line, width):
    """Split a fixed line between its items, never inside one."""
    separator = " | " if " | " in line else "   "
    rows = [""]
    for item in line.split(separator):
        joined = rows[-1] + separator + item if rows[-1] else item
        if len(joined) <= width or not rows[-1]:
            rows[-1] = joined
        else:
            rows.append(item)
    return rows


def layout(header, log, width, height):
    """Return exactly height lines, with the newest log lines at the bottom."""
    rule = "-" * width
    top = [row[:width] for line in [*header, rule] for row in flow(line, width)][:height]
    room = height - len(top)
    body = []
    for line in log:
        body += textwrap.wrap(line, width, subsequent_indent="         ") or [""]
    body = body[-room:] if room else []
    return top + body + [""] * (room - len(body))


class Panel:
    """While active, print() from any thread goes to the log area."""

    def __init__(self, header):
        self.header = header  # function that returns the fixed lines
        self.log = deque(maxlen=500)
        self.partial = ""
        self.lock = threading.RLock()
        self.terminal = None

    def __enter__(self):
        os.system("")  # turns on escape sequences in the Windows console
        self.terminal = sys.stdout
        self.terminal.write("\x1b[?1049h\x1b[?25l")  # separate screen, no cursor
        sys.stdout = self
        self.draw()
        return self

    def __exit__(self, *_):
        sys.stdout = self.terminal
        self.terminal.write("\x1b[?25h\x1b[?1049l")
        self.terminal.flush()

    def write(self, text):
        with self.lock:
            *lines, self.partial = (self.partial + text).split("\n")
            for line in lines:
                self.log.append(f"{time.strftime('%H:%M:%S')} {line}")
            if lines:
                self.draw()
        return len(text)

    def flush(self):
        pass

    def draw(self):
        with self.lock:
            width, height = shutil.get_terminal_size()
            # The last column stays empty so that no line wraps by itself
            lines = layout(self.header(), self.log, max(20, width - 1), height)
            self.terminal.write("\x1b[H" + "\n".join(line + "\x1b[K" for line in lines))
            self.terminal.flush()

    def read_key(self, timeout=0.5):
        """Return the pressed key in lower case, or "" after the timeout."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            if msvcrt.kbhit():
                key = msvcrt.getwch()
                if key in ("\x00", "\xe0"):  # arrows and function keys
                    msvcrt.getwch()
                    continue
                if key == "\x03":
                    raise KeyboardInterrupt
                return key.lower()
            time.sleep(0.03)
        return ""