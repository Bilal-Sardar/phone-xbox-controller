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
KEY_HOLD = 0.06        # how long each key stays pressed
KEY_GAP = 0.05         # pause between two keys
CONSOLE_DELAY = 0.35   # wait after "~" for the console box to open
ENTER_DELAY = 0.12     # wait before the final Enter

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

# Named keys the phone is allowed to press (Keys tab in the GTA 5 layout).
NAMED_KEYS = {
    "enter":     (0x1C, False),
    "esc":       (0x01, False),
    "space":     (0x39, False),
    "tab":       (0x0F, False),
    "backspace": (0x0E, False),
    "tilde":     (0x29, False),   # ` / ~ key (opens the GTA V cheat box, US layout)
    "up":        (0x48, True),
    "down":      (0x50, True),
    "left":      (0x4B, True),
    "right":     (0x4D, True),
}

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


def tap(key) -> None:
    """Press and release one key. `key` is a (scan_code, extended) tuple."""
    scan, ext = key
    _send(scan, ext, up=False)
    time.sleep(KEY_HOLD)
    _send(scan, ext, up=True)
    time.sleep(KEY_GAP)


def press_named(name: str) -> None:
    """Tap one of NAMED_KEYS. Raises KeyError for anything not in the list."""
    tap(NAMED_KEYS[name])


def type_cheat(code: str) -> None:
    """GTA V (PC): open the console with ~, type the code, press Enter."""
    code = code.lower()
    keys = [CHAR_KEYS[ch] for ch in code]      # KeyError = unsupported character
    tap(NAMED_KEYS["tilde"])
    time.sleep(CONSOLE_DELAY)
    for k in keys:
        tap(k)
    time.sleep(ENTER_DELAY)
    tap(NAMED_KEYS["enter"])
