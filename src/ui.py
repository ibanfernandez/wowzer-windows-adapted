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

    def __init__(self, header, log_path=None):
        self.header = header  # function that returns the fixed lines
        self.log_path = log_path  # the log is also saved here
        self.log = deque(maxlen=500)
        self.partial = ""
        self.drawn = None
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
            lines = [f"{time.strftime('%H:%M:%S')} {line}" for line in lines]
            self.log.extend(lines)
            if lines:
                self.save(lines)
                self.draw()
        return len(text)

    def save(self, lines):
        if not self.log_path:
            return
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.log_path, "a", encoding="utf-8") as file:
                file.writelines(line + "\n" for line in lines)
        except OSError as error:
            self.log_path = None  # keep fishing without the file
            self.log.append(f"The log file cannot be written: {error}")

    def flush(self):
        pass

    def draw(self):
        with self.lock:
            width, height = shutil.get_terminal_size()
            # The last column stays empty so that no line wraps by itself
            lines = layout(self.header(), self.log, max(20, width - 1), height)
            if lines == self.drawn:
                return
            self.drawn = lines
            self.terminal.write("\x1b[H" + "\n".join(line + "\x1b[K" for line in lines))
            self.terminal.flush()

    def read_key(self, poll, timeout=0.5):
        """Return the pressed key in lower case, or "" after the timeout.

        poll is called all the time while waiting.
        """
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            poll()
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