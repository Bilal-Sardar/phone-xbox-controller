"""
Tiny keyboard injector (Windows only)
=====================================
Used by the GTA 5 layout: a phone tap on a cheat button makes the PC type the
cheat for you (open the console with ~, type the code, press Enter).

  * Uses the Win32 SendInput API with hardware SCAN CODES. Games such as GTA V
    read the keyboard at a low level and ignore "virtual key" events, so scan
    codes are what make the keystrokes actually count.
  * Pure ctypes - nothing extra to install.
  * Only a fixed set of keys can be pressed (letters, digits and a few named
    keys). The phone can never ask for arbitrary input.
"""

import ctypes
import sys
import time

AVAILABLE = sys.platform == "win32"

# Timing (seconds). If a cheat sometimes gets a letter dropped, e.g. because
# the game runs at a low frame rate, raise KEY_HOLD / KEY_GAP a little.
KEY_HOLD = 0.07        # how long each key stays pressed
KEY_GAP = 0.06         # pause between two keys
CONSOLE_DELAY = 0.60   # wait after "~" for the console box to open
ENTER_DELAY = 0.20     # wait before the final Enter
AFTER_ENTER_DELAY = 0.80   # cool-down after Enter, so the NEXT cheat's "~" cannot
                           # collide with the box that is still closing
# The phone's "Cheat typing speed" setting multiplies all of the above:
# Normal = 1.0, Slow = 1.7, Very slow = 2.6 (see SPEEDS in server.py).

# --------------------------------------------------------------------------- #
# Scan codes (set 1). Value = (scan_code, is_extended_key)
# --------------------------------------------------------------------------- #
_LETTERS = {
    "q": 0x10, "w": 0x11, "e": 0x12, "r": 0x13, "t": 0x14, "y": 0x15, "u": 0x16,
    "i": 0x17, "o": 0x18, "p": 0x19,
    "a": 0x1E, "s": 0x1F, "d": 0x20, "f": 0x21, "g": 0x22, "h": 0x23, "j": 0x24,
    "k": 0x25, "l": 0x26,
    "z": 0x2C, "x": 0x2D, "c": 0x2E, "v": 0x2F, "b": 0x30, "n": 0x31, "m": 0x32,
}
_DIGITS = {"1": 0x02, "2": 0x03, "3": 0x04, "4": 0x05, "5": 0x06,
           "6": 0x07, "7": 0x08, "8": 0x09, "9": 0x0A, "0": 0x0B}

CHAR_KEYS = {ch: (sc, False) for ch, sc in {**_LETTERS, **_DIGITS}.items()}

# Every non-letter key the phone is allowed to press (on-screen keyboard).
NAMED_KEYS = {
    "enter":     (0x1C, False),
    "esc":       (0x01, False),
    "space":     (0x39, False),
    "tab":       (0x0F, False),
    "backspace": (0x0E, False),
    "caps":      (0x3A, False),
    "tilde":     (0x29, False),   # ` / ~ key (opens the GTA V cheat box, US layout)
    "grave":     (0x29, False),
    "minus":     (0x0C, False),
    "equals":    (0x0D, False),
    "lbracket":  (0x1A, False),
    "rbracket":  (0x1B, False),
    "backslash": (0x2B, False),
    "semicolon": (0x27, False),
    "quote":     (0x28, False),
    "comma":     (0x33, False),
    "period":    (0x34, False),
    "slash":     (0x35, False),
    "up":        (0x48, True),
    "down":      (0x50, True),
    "left":      (0x4B, True),
    "right":     (0x4D, True),
    "home":      (0x47, True),
    "end":       (0x4F, True),
    "pageup":    (0x49, True),
    "pagedown":  (0x51, True),
    "insert":    (0x52, True),
    "delete":    (0x53, True),
    # modifiers on their own (also used by the `mods` list below)
    "shift":     (0x2A, False),
    "ctrl":      (0x1D, False),
    "alt":       (0x38, False),
}
for _i, _sc in enumerate([0x3B, 0x3C, 0x3D, 0x3E, 0x3F, 0x40, 0x41, 0x42, 0x43, 0x44]):
    NAMED_KEYS[f"f{_i + 1}"] = (_sc, False)
NAMED_KEYS["f11"] = (0x57, False)
NAMED_KEYS["f12"] = (0x58, False)

# Everything the on-screen keyboard may send: letters, digits and the keys above.
ALL_KEYS = {**CHAR_KEYS, **NAMED_KEYS}
MODIFIERS = ("shift", "ctrl", "alt")

# --------------------------------------------------------------------------- #
# SendInput plumbing (fixed-size ctypes types, so the struct layout is exactly
# what Windows expects on both 32-bit and 64-bit Python)
# --------------------------------------------------------------------------- #
_ULONG_PTR = ctypes.c_size_t


class _KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", ctypes.c_uint16), ("wScan", ctypes.c_uint16),
                ("dwFlags", ctypes.c_uint32), ("time", ctypes.c_uint32),
                ("dwExtraInfo", _ULONG_PTR)]


class _MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", ctypes.c_int32), ("dy", ctypes.c_int32),
                ("mouseData", ctypes.c_uint32), ("dwFlags", ctypes.c_uint32),
                ("time", ctypes.c_uint32), ("dwExtraInfo", _ULONG_PTR)]


class _HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", ctypes.c_uint32), ("wParamL", ctypes.c_uint16),
                ("wParamH", ctypes.c_uint16)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("ki", _KEYBDINPUT), ("mi", _MOUSEINPUT), ("hi", _HARDWAREINPUT)]


class _INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", ctypes.c_uint32), ("u", _INPUTUNION)]


_INPUT_KEYBOARD = 1
_KEYEVENTF_EXTENDEDKEY = 0x0001
_KEYEVENTF_KEYUP = 0x0002
_KEYEVENTF_SCANCODE = 0x0008


def _send(scan: int, extended: bool, up: bool) -> None:
    """Send one key-down or key-up event. (Tests replace this function.)"""
    if not AVAILABLE:
        raise RuntimeError("Keyboard typing only works on Windows")
    flags = _KEYEVENTF_SCANCODE
    if extended:
        flags |= _KEYEVENTF_EXTENDEDKEY
    if up:
        flags |= _KEYEVENTF_KEYUP
    inp = _INPUT(type=_INPUT_KEYBOARD)
    inp.ki = _KEYBDINPUT(0, scan, flags, 0, 0)
    sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
    if sent != 1:
        raise OSError("SendInput was blocked (is the game running as Administrator?)")


def tap(key, speed: float = 1.0) -> None:
    """Press and release one key. `key` is a (scan_code, extended) tuple.
    `speed` > 1 holds the key longer and waits longer afterwards."""
    scan, ext = key
    _send(scan, ext, up=False)
    time.sleep(KEY_HOLD * speed)
    _send(scan, ext, up=True)
    time.sleep(KEY_GAP * speed)


def press_key(name: str, mods=(), speed: float = 1.0) -> None:
    """Tap one key from ALL_KEYS, optionally with Shift / Ctrl / Alt held.
    Raises KeyError for anything not in the list."""
    key = ALL_KEYS[name]
    held = [NAMED_KEYS[m] for m in MODIFIERS if m in mods]   # fixed order
    try:
        for m in held:
            _send(m[0], m[1], up=False)
            time.sleep(0.02)
        tap(key, speed)
    finally:
        for m in reversed(held):
            _send(m[0], m[1], up=True)
            time.sleep(0.02)


press_named = press_key   # old name, kept so older code keeps working


# --------------------------------------------------------------------------- #
# Mouse
# --------------------------------------------------------------------------- #
_MOUSE_FLAGS = {  # button -> (down flag, up flag)
    "left":   (0x0002, 0x0004),
    "right":  (0x0008, 0x0010),
    "middle": (0x0020, 0x0040),
}
_MOUSEEVENTF_MOVE = 0x0001
_MOUSEEVENTF_WHEEL = 0x0800
_INPUT_MOUSE = 0
MOUSE_BUTTONS = tuple(_MOUSE_FLAGS)


def _send_mouse(flags: int, dx: int = 0, dy: int = 0, data: int = 0) -> None:
    """One mouse event via SendInput. (Tests replace this function.)"""
    if not AVAILABLE:
        raise RuntimeError("Mouse control only works on Windows")
    inp = _INPUT(type=_INPUT_MOUSE)
    inp.mi = _MOUSEINPUT(dx, dy, data & 0xFFFFFFFF, flags, 0, 0)
    sent = ctypes.windll.user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(_INPUT))
    if sent != 1:
        raise OSError("SendInput was blocked (is the game running as Administrator?)")


def mouse_move(dx: int, dy: int) -> None:
    """Move the cursor / camera by a RELATIVE amount (pixels)."""
    if dx or dy:
        _send_mouse(_MOUSEEVENTF_MOVE, int(dx), int(dy))


def mouse_button(button: str, down: bool) -> None:
    flags = _MOUSE_FLAGS[button]
    _send_mouse(flags[0] if down else flags[1])


def mouse_wheel(notches: int) -> None:
    """Scroll: +1 = wheel forward / up, -1 = back / down."""
    _send_mouse(_MOUSEEVENTF_WHEEL, data=int(notches) * 120)


def type_cheat(code: str, open_console: bool = True, speed: float = 1.0,
               press_enter: bool = True) -> None:
    """GTA V (PC): open the console with ~, type the code, press Enter.

    open_console=False skips the "~" (the cheat box is already open, so another
    "~" would CLOSE it and the letters would land in the game as real key
    presses: W walks, P pauses and so on).
    open_console=False + press_enter=False = "direct typing": just the letters."""
    code = code.lower()
    keys = [CHAR_KEYS[ch] for ch in code]      # KeyError = unsupported character
    if open_console:
        tap(NAMED_KEYS["tilde"], speed)
        time.sleep(CONSOLE_DELAY * speed)
    for k in keys:
        tap(k, speed)
    if press_enter:
        time.sleep(ENTER_DELAY * speed)
        tap(NAMED_KEYS["enter"], speed)
    time.sleep(AFTER_ENTER_DELAY * speed)      # cool-down before anything else is typed
