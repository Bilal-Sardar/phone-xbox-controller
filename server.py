"""
Phone Gamepad Server
====================
Turns two phones (mobile browsers) into two virtual Xbox 360 controllers on a
Windows PC, over local Wi-Fi.

  * FastAPI + native WebSockets  -> very low latency, no external JS needed
  * vgamepad (ViGEmBus)          -> two independent virtual Xbox 360 pads
  * Phones send a full button-state bitmask on every change, so multi-touch
    combos (e.g. Forward + X+Y) can never "drop" a button.

Run:  python server.py
      (optional, for a scannable QR code in the console:  pip install qrcode)
"""

import asyncio
import json
import math
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, JSONResponse, Response

import pc_keys   # keyboard typing for the GTA 5 cheat buttons (Windows only)

try:
    import vgamepad as vg
except Exception as exc:  # pragma: no cover
    print(f"\n[ERROR] Could not import vgamepad: {exc}")
    print("        Install it with:  pip install vgamepad   (Windows only)\n")
    sys.exit(1)

# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #
HOST = "0.0.0.0"          # listen on all network interfaces
PORT = 5000
IDLE_TIMEOUT = 4.0        # seconds of silence before a phone is treated as gone
                          # (phones send a heartbeat every 1 s)

BASE_DIR = Path(__file__).resolve().parent
INDEX_FILE = BASE_DIR / "templates" / "index.html"
GTA5_FILE = BASE_DIR / "templates" / "gta5.html"
CHEATS_FILE = BASE_DIR / "cheats.json"

# --------------------------------------------------------------------------- #
# Button bitmask shared with the frontend (keep in sync with index.html)
# --------------------------------------------------------------------------- #
UP, DOWN, LEFT, RIGHT = 1 << 0, 1 << 1, 1 << 2, 1 << 3
A, B, X, Y = 1 << 4, 1 << 5, 1 << 6, 1 << 7
LB, RB, LT, RT = 1 << 8, 1 << 9, 1 << 10, 1 << 11
BACK, START = 1 << 12, 1 << 13
L3, R3 = 1 << 14, 1 << 15          # stick clicks (used by the GTA 5 layout)
ALL_BITS = (1 << 16) - 1

_X = vg.XUSB_BUTTON
# (bit, XUSB button flag) - LT/RT are analog triggers, handled separately.
BIT_TO_XUSB = [
    (UP, int(_X.XUSB_GAMEPAD_DPAD_UP)),
    (DOWN, int(_X.XUSB_GAMEPAD_DPAD_DOWN)),
    (LEFT, int(_X.XUSB_GAMEPAD_DPAD_LEFT)),
    (RIGHT, int(_X.XUSB_GAMEPAD_DPAD_RIGHT)),
    (A, int(_X.XUSB_GAMEPAD_A)),
    (B, int(_X.XUSB_GAMEPAD_B)),
    (X, int(_X.XUSB_GAMEPAD_X)),
    (Y, int(_X.XUSB_GAMEPAD_Y)),
    (LB, int(_X.XUSB_GAMEPAD_LEFT_SHOULDER)),
    (RB, int(_X.XUSB_GAMEPAD_RIGHT_SHOULDER)),
    (BACK, int(_X.XUSB_GAMEPAD_BACK)),
    (START, int(_X.XUSB_GAMEPAD_START)),
    (L3, int(_X.XUSB_GAMEPAD_LEFT_THUMB)),
    (R3, int(_X.XUSB_GAMEPAD_RIGHT_THUMB)),
]


def stick_value(v) -> int:
    """-1.0 .. 1.0 (from the phone) -> XInput int16, safely clamped."""
    v = float(v)
    if not math.isfinite(v):
        return 0
    return max(-32767, min(32767, int(round(v * 32767))))


# --------------------------------------------------------------------------- #
# Player slot = one virtual pad + the phone currently controlling it
# --------------------------------------------------------------------------- #
LOOP: asyncio.AbstractEventLoop | None = None   # set when the first phone connects


class Slot:
    def __init__(self, number: int):
        self.number = number
        self.pad = vg.VX360Gamepad()
        self.ws: WebSocket | None = None
        self.cid: str | None = None
        self.mask = 0
        self.sticks = (0, 0, 0, 0)       # LX, LY, RX, RY as int16
        self._last_rumble = (0, 0)
        # Game rumble -> phone vibration (callback runs on a ViGEm driver thread)
        self.pad.register_notification(callback_function=self._on_rumble)
        self._wake()

    def _wake(self):
        """Some games only notice a new pad after the first input."""
        self.pad.press_button(button=_X.XUSB_GAMEPAD_A)
        self.pad.update()
        time.sleep(0.08)
        self.release()

    def apply(self, mask: int):
        mask &= ALL_BITS
        if mask == self.mask:
            return
        self.mask = mask
        buttons = 0
        for bit, xbtn in BIT_TO_XUSB:
            if mask & bit:
                buttons |= xbtn
        report = self.pad.report
        report.wButtons = buttons
        report.bLeftTrigger = 255 if mask & LT else 0
        report.bRightTrigger = 255 if mask & RT else 0
        self.pad.update()

    def apply_sticks(self, lx, ly, rx, ry):
        """Analog sticks, each -1.0 .. 1.0 (Y: +1 = up)."""
        vals = (stick_value(lx), stick_value(ly), stick_value(rx), stick_value(ry))
        if vals == self.sticks:
            return
        self.sticks = vals
        report = self.pad.report
        report.sThumbLX, report.sThumbLY, report.sThumbRX, report.sThumbRY = vals
        self.pad.update()

    def release(self):
        """Release every button / trigger / stick."""
        self.mask = 0
        self.sticks = (0, 0, 0, 0)
        self._last_rumble = (0, 0)
        self.pad.reset()
        self.pad.update()

    def _on_rumble(self, client, target, large_motor, small_motor, led_number, user_data):
        """The game set rumble on this virtual pad -> forward it to the phone."""
        rumble = (int(large_motor), int(small_motor))
        if rumble == self._last_rumble:
            return
        self._last_rumble = rumble
        ws, loop = self.ws, LOOP
        if ws is None or loop is None:
            return
        asyncio.run_coroutine_threadsafe(
            safe_send(ws, {"t": "r", "l": rumble[0], "s": rumble[1]}), loop
        )

    def take(self, ws: WebSocket, cid: str | None):
        self.release()
        self.ws = ws
        self.cid = cid

    def free(self):
        self.release()
        self.ws = None
        self.cid = None


SLOTS: dict[int, Slot] = {}
CLIENTS: set[WebSocket] = set()

app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
async def safe_send(ws: WebSocket, data: dict):
    try:
        await ws.send_text(json.dumps(data, separators=(",", ":")))
    except Exception:
        pass


def slots_payload() -> dict:
    return {"t": "slots", "p1": SLOTS[1].ws is not None, "p2": SLOTS[2].ws is not None}


async def broadcast_slots():
    payload = slots_payload()
    await asyncio.gather(*(safe_send(c, payload) for c in list(CLIENTS)))


_CODE_RE = re.compile(r"^[A-Za-z0-9]{1,32}$")


def load_cheats() -> dict:
    """Read cheats.json fresh each time (edit it while the server runs).
    Entries with a bad code are dropped, so only plain letters/digits can ever
    reach the keyboard."""
    try:
        data = json.loads(CHEATS_FILE.read_text(encoding="utf-8"))
    except Exception as exc:
        print(f"[cheats] could not read cheats.json: {exc}")
        return {"categories": [], "note": "", "keyboard": pc_keys.AVAILABLE}
    cats = []
    for cat in data.get("categories", []):
        good = [c for c in cat.get("cheats", [])
                if isinstance(c.get("code"), str) and _CODE_RE.match(c["code"])
                and all(ch in pc_keys.CHAR_KEYS for ch in c["code"].lower())]
        if good:
            cats.append({**cat, "cheats": good})
    data["categories"] = cats
    data["keyboard"] = pc_keys.AVAILABLE
    return data


def allowed_cheat_codes() -> set[str]:
    return {c["code"].upper() for cat in load_cheats()["categories"] for c in cat["cheats"]}


TYPING_LOCK: asyncio.Lock | None = None
TYPING_PENDING = 0
MAX_PENDING = 30

# Cheat typing speed chosen on the phone: Normal / Slow / Very slow
SPEEDS = (1.0, 1.7, 2.6)

# GTA V's cheat box is a toggle: "~" opens it, and a second "~" closes it again.
# If we press "~" while it is already open, the letters of the cheat go to the
# game as real key presses (P = pause menu, W = walk ...). So we keep track of
# what we THINK its state is. The phone can correct it (the "Cheat box" pill).
#   open          - assumed state right now
#   after_enter_open - does the box stay open after Enter? (phone setting;
#                      default: it closes itself)
#   direct         - "type directly" mode: no cheat box at all, just the letters
#                    (some game versions take cheats typed straight into the game)
CONSOLE = {"open": False, "after_enter_open": False, "direct": False}


def console_payload() -> dict:
    return {"t": "console", "open": CONSOLE["open"], "direct": CONSOLE["direct"],
            "after_enter": "open" if CONSOLE["after_enter_open"] else "closed"}


def speed_from(msg) -> float:
    try:
        return SPEEDS[max(0, min(len(SPEEDS) - 1, int(msg.get("speed", 0))))]
    except (TypeError, ValueError):
        return SPEEDS[0]


async def announce_console():
    for c in list(CLIENTS):
        await safe_send(c, console_payload())


async def run_typing(ws: WebSocket, kind: str, value: str, mods=(), speed: float = 1.0):
    """Type a cheat / press a key on the PC without blocking the pad input.
    Requests queue up in order, so fast typing on the phone keeps every letter."""
    global TYPING_LOCK, TYPING_PENDING
    if TYPING_LOCK is None:
        TYPING_LOCK = asyncio.Lock()
    reply = {"t": "typed", "kind": kind, "v": value}
    if TYPING_PENDING >= MAX_PENDING:
        await safe_send(ws, {**reply, "ok": False, "msg": "Too many keys queued, slow down"})
        return
    TYPING_PENDING += 1
    try:
        async with TYPING_LOCK:
            try:
                if kind == "cheat" and CONSOLE["direct"]:
                    await asyncio.to_thread(pc_keys.type_cheat, value, False, speed, False)
                    print(f"[cheat] typed {value} directly (no cheat box), speed x{speed}")
                elif kind == "cheat":
                    open_console = not CONSOLE["open"]
                    await asyncio.to_thread(pc_keys.type_cheat, value, open_console, speed)
                    CONSOLE["open"] = CONSOLE["after_enter_open"]
                    print(f"[cheat] typed {value} (console {'opened' if open_console else 'was already open'}, speed x{speed})")
                    await announce_console()
                else:
                    await asyncio.to_thread(pc_keys.press_key, value, tuple(mods), speed)
                    # keep our idea of the cheat box in step with manual keys
                    if value in ("grave", "tilde") and not mods:
                        CONSOLE["open"] = not CONSOLE["open"]
                        await announce_console()
                    elif value == "esc" and CONSOLE["open"]:
                        CONSOLE["open"] = False
                        await announce_console()
                    elif value == "enter" and CONSOLE["open"]:
                        CONSOLE["open"] = CONSOLE["after_enter_open"]
                        await announce_console()
                await safe_send(ws, {**reply, "ok": True})
            except Exception as exc:
                print(f"[keyboard] {exc}")
                await safe_send(ws, {**reply, "ok": False, "msg": str(exc)})
    finally:
        TYPING_PENDING -= 1


async def run_click(button: str):
    """A full mouse click (down, short pause, up)."""
    try:
        pc_keys.mouse_button(button, True)
        await asyncio.sleep(0.04)
        pc_keys.mouse_button(button, False)
    except Exception as exc:
        print(f"[mouse] {exc}")


def clamp_int(v, lim: int) -> int:
    v = float(v)
    if not math.isfinite(v):
        return 0
    return max(-lim, min(lim, int(round(v))))


def get_local_ip() -> str:
    """Primary LAN IPv4 (no packet is actually sent)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        try:
            return socket.gethostbyname(socket.gethostname())
        except Exception:
            return "127.0.0.1"
    finally:
        s.close()


def get_other_ips(primary: str) -> list[str]:
    ips = set()
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith(("127.", "169.254.")) and ip != primary:
                ips.add(ip)
    except Exception:
        pass
    return sorted(ips)


def tune_windows():
    """Lower latency: finer Windows timer + slightly higher priority for this
    process, so a heavy game (Tekken 7) can't starve the server."""
    try:
        import ctypes
        ctypes.windll.winmm.timeBeginPeriod(1)                      # 1 ms timer ticks (default ~15 ms)
        k32 = ctypes.windll.kernel32
        k32.SetPriorityClass(k32.GetCurrentProcess(), 0x00008000)   # ABOVE_NORMAL_PRIORITY_CLASS
    except Exception:
        pass


def setup_usb() -> list[str]:
    """USB cable mode (Android). If adb is available and phones are plugged in
    with USB debugging ON, forward PORT over the cable so each phone can open
    http://localhost:PORT  (no Wi-Fi involved at all)."""
    adb = shutil.which("adb") or shutil.which("adb", path=str(BASE_DIR / "platform-tools"))
    if not adb:
        return []
    done = []
    try:
        out = subprocess.run([adb, "devices"], capture_output=True, text=True, timeout=10).stdout
        for ln in out.splitlines():
            parts = ln.split()
            if len(parts) == 2 and parts[1] == "device":
                r = subprocess.run([adb, "-s", parts[0], "reverse", f"tcp:{PORT}", f"tcp:{PORT}"],
                                   capture_output=True, text=True, timeout=10)
                if r.returncode == 0:
                    done.append(parts[0])
    except Exception:
        pass
    return done


def qr_to_text(matrix, quiet: int = 3, indent: str = "      ") -> str:
    """Turn a QR matrix (True = dark module) into terminal text.

    Two module-rows are packed into one text line with half-block characters.
    LIGHT modules are drawn as filled blocks, so the code looks right on the
    usual dark terminal (the light border = QR quiet zone)."""
    n = len(matrix)
    size = n + quiet * 2

    def dark(r: int, c: int) -> bool:
        r -= quiet
        c -= quiet
        return 0 <= r < n and 0 <= c < n and bool(matrix[r][c])

    lines = []
    for r in range(0, size, 2):
        row = []
        for c in range(size):
            top, bottom = dark(r, c), dark(r + 1, c)
            if not top and not bottom:
                row.append("█")      # full block
            elif not top and bottom:
                row.append("▀")      # upper half block
            elif top and not bottom:
                row.append("▄")      # lower half block
            else:
                row.append(" ")
        lines.append(indent + "".join(row))
    return "\n".join(lines)


def print_qr(url: str):
    """Print a scannable QR code for `url` in the terminal (needs: pip install qrcode)."""
    try:
        import qrcode
    except Exception:
        print("  (QR code: run  pip install qrcode  and restart this script to get a scannable QR here)\n")
        return
    try:
        qr = qrcode.QRCode(border=0, error_correction=qrcode.constants.ERROR_CORRECT_M)
        qr.add_data(url)
        qr.make(fit=True)
        text = qr_to_text(qr.get_matrix())
        print(text + "\n")
    except UnicodeEncodeError:
        print("  (this terminal can't display the QR code - just type the link above)\n")
    except Exception as exc:
        print(f"  (could not draw the QR code: {exc})\n")


# --------------------------------------------------------------------------- #
# HTTP routes
# --------------------------------------------------------------------------- #
@app.get("/")
async def index():
    # Read on every request so you can edit index.html without restarting.
    html = INDEX_FILE.read_text(encoding="utf-8")
    return HTMLResponse(html, headers={"Cache-Control": "no-store"})


@app.get("/gta5")
async def gta5():
    return HTMLResponse(GTA5_FILE.read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"})


@app.get("/cheats.json")
async def cheats_json():
    return JSONResponse(load_cheats(), headers={"Cache-Control": "no-store"})


@app.get("/favicon.ico")
async def favicon():
    return Response(status_code=204)


# --------------------------------------------------------------------------- #
# WebSocket: one connection per phone
#
#   phone -> server
#     {"t":"join","player":1|2,"force":bool,"cid":"..."}
#     {"t":"s","m":<bitmask>}           full button state (sent on every change)
#     {"t":"a","lx":..,"ly":..,"rx":..,"ry":..}   analog sticks, -1..1 (GTA 5)
#     {"t":"cheat","v":"TURTLE","speed":0|1|2}   type a cheat from cheats.json (GTA 5)
#     {"t":"console","open":true,"after_enter":"closed","direct":false}   tell the server what the cheat box looks like
#     -> {"t":"console","open":bool,"after_enter":"open"|"closed","direct":bool}   (server's idea of it)
#     {"t":"key","v":"a","mods":["shift"]}   tap a key, optional Shift/Ctrl/Alt (GTA 5 keyboard)
#     {"t":"mm","dx":..,"dy":..}        mouse move (relative), {"t":"mc","b":"left"} click,
#     {"t":"mb","b":"left","d":1|0}     button down/up, {"t":"mw","d":1|-1} wheel   (GTA 5 mouse mode)
#     {"t":"p","ts":<number>}           heartbeat / latency probe
#     {"t":"leave"}
#   server -> phone
#     {"t":"slots","p1":bool,"p2":bool}
#     {"t":"joined","player":n} | {"t":"denied","player":n} | {"t":"kicked"}
#     {"t":"pong","ts":<number>}
#     {"t":"r","l":0-255,"s":0-255}     game rumble (large / small motor)
# --------------------------------------------------------------------------- #
@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    global LOOP
    LOOP = asyncio.get_running_loop()
    await ws.accept()
    CLIENTS.add(ws)
    me: Slot | None = None
    mouse_held: set[str] = set()     # buttons this phone holds down (released on disconnect)
    ip = ws.client.host if ws.client else "?"
    await safe_send(ws, slots_payload())

    try:
        while True:
            try:
                raw = await asyncio.wait_for(ws.receive_text(), timeout=IDLE_TIMEOUT)
            except asyncio.TimeoutError:
                print(f"[timeout] {ip} went silent - releasing its buttons")
                break

            try:
                msg = json.loads(raw)
            except ValueError:
                continue
            kind = msg.get("t")

            if kind == "s":
                if me is not None and me.ws is ws:
                    try:
                        me.apply(int(msg.get("m", 0)))
                    except (TypeError, ValueError):
                        pass

            elif kind == "a":
                if me is not None and me.ws is ws:
                    try:
                        me.apply_sticks(msg.get("lx", 0), msg.get("ly", 0),
                                        msg.get("rx", 0), msg.get("ry", 0))
                    except (TypeError, ValueError):
                        pass

            elif kind in ("cheat", "key"):
                # Only a joined phone may type, and only whitelisted things:
                # codes from cheats.json, or one of the named keys.
                if me is None or me.ws is not ws:
                    continue
                v = str(msg.get("v", ""))
                mods = msg.get("mods") or []
                mods_ok = isinstance(mods, list) and all(m in pc_keys.MODIFIERS for m in mods)
                if kind == "cheat" and v.upper() in allowed_cheat_codes():
                    asyncio.create_task(run_typing(ws, "cheat", v.upper(), (), speed_from(msg)))
                elif kind == "key" and v in pc_keys.ALL_KEYS and mods_ok:
                    asyncio.create_task(run_typing(ws, "key", v, mods, speed_from(msg)))
                else:
                    await safe_send(ws, {"t": "typed", "kind": kind, "v": v, "ok": False, "msg": "Not allowed"})

            elif kind == "console":
                # The phone tells us what it SEES: the cheat box is open / closed.
                if me is None or me.ws is not ws:
                    continue
                if "open" in msg:
                    CONSOLE["open"] = bool(msg["open"])
                if msg.get("after_enter") in ("open", "closed"):
                    CONSOLE["after_enter_open"] = msg["after_enter"] == "open"
                if "direct" in msg:
                    CONSOLE["direct"] = bool(msg["direct"])
                await announce_console()

            elif kind in ("mm", "mc", "mb", "mw"):
                # Mouse (phone used as a touchpad). Only a joined phone, only
                # clamped numbers and the three known buttons.
                if me is None or me.ws is not ws:
                    continue
                try:
                    b = msg.get("b", "left")
                    if kind == "mm":
                        pc_keys.mouse_move(clamp_int(msg.get("dx", 0), 400), clamp_int(msg.get("dy", 0), 400))
                    elif b not in pc_keys.MOUSE_BUTTONS and kind in ("mc", "mb"):
                        continue
                    elif kind == "mc":
                        asyncio.create_task(run_click(b))
                    elif kind == "mb":
                        down = bool(msg.get("d"))
                        pc_keys.mouse_button(b, down)
                        (mouse_held.add if down else mouse_held.discard)(b)
                    else:   # mw
                        pc_keys.mouse_wheel(clamp_int(msg.get("d", 0), 5))
                except (TypeError, ValueError):
                    pass
                except Exception as exc:
                    print(f"[mouse] {exc}")

            elif kind == "p":
                await safe_send(ws, {"t": "pong", "ts": msg.get("ts")})

            elif kind == "join":
                try:
                    number = int(msg.get("player"))
                except (TypeError, ValueError):
                    continue
                slot = SLOTS.get(number)
                if slot is None:
                    continue
                force = bool(msg.get("force"))
                cid = msg.get("cid")

                taken_by_other = slot.ws is not None and slot.ws is not ws
                same_device = slot.cid is not None and slot.cid == cid
                if taken_by_other and not (force or same_device):
                    await safe_send(ws, {"t": "denied", "player": number})
                    continue

                if me is not None and me is not slot and me.ws is ws:
                    me.free()  # switching slots
                if taken_by_other:
                    await safe_send(slot.ws, {"t": "kicked"})

                slot.take(ws, cid)
                me = slot
                print(f"[join] Player {number} <- {ip}")
                await safe_send(ws, {"t": "joined", "player": number})
                await safe_send(ws, console_payload())
                await broadcast_slots()

            elif kind == "leave":
                if me is not None and me.ws is ws:
                    me.free()
                    print(f"[leave] Player {me.number} ({ip})")
                    me = None
                    await broadcast_slots()

    except WebSocketDisconnect:
        pass
    except Exception as exc:
        print(f"[error] {ip}: {exc}")
    finally:
        CLIENTS.discard(ws)
        for b in list(mouse_held):          # never leave a mouse button stuck down
            try:
                pc_keys.mouse_button(b, False)
            except Exception:
                pass
        if me is not None and me.ws is ws:
            me.free()  # releases every button on the virtual pad
            print(f"[disconnect] Player {me.number} ({ip}) - pad released")
            await broadcast_slots()
        try:
            await ws.close()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #
def main():
    tune_windows()
    try:
        SLOTS[1] = Slot(1)  # created first -> Windows "Controller 1"
        SLOTS[2] = Slot(2)  # created second -> "Controller 2"
    except Exception as exc:
        print(f"\n[ERROR] Could not create virtual controllers: {exc}")
        print("        The ViGEmBus driver is probably missing.")
        print("        Install it from https://github.com/nefarius/ViGEmBus/releases")
        print("        then restart your PC and run this script again.\n")
        sys.exit(1)

    ip = get_local_ip()
    others = get_other_ips(ip)
    line = "=" * 58
    print(f"\n{line}")
    print("  Phone Gamepad Server - 2 virtual Xbox 360 pads ready")
    print(line)
    print("  Open this on BOTH phones (same Wi-Fi as this PC), or just scan the QR:\n")
    print(f"      http://{ip}:{PORT}\n")
    print_qr(f"http://{ip}:{PORT}")
    print(f"  GTA 5 remote (pad + mouse + keyboard + cheats):  http://{ip}:{PORT}/gta5\n")
    if not pc_keys.AVAILABLE:
        print("  [note] keyboard / mouse / cheats need Windows - they will not work here.\n")
    if others:
        print("  If that doesn't load, try one of these instead:")
        for o in others:
            print(f"      http://{o}:{PORT}")
        print()
    usb = setup_usb()
    if usb:
        print(f"  USB cable mode ready ({len(usb)} phone). On the cabled phone open:\n")
        print(f"      http://localhost:{PORT}\n")
        print_qr(f"http://localhost:{PORT}")
    else:
        print("  USB cable mode: off (needs adb + USB debugging + cable, then restart this script)\n")
    print("  Press Ctrl+C to stop.")
    print(f"{line}\n")

    try:
        uvicorn.run(app, host=HOST, port=PORT, log_level="warning")
    finally:
        for slot in SLOTS.values():
            try:
                slot.release()
            except Exception:
                pass


if __name__ == "__main__":
    main()
