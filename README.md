# Phone Xbox Controller: use your phone as a gamepad for PC games

Turn two phones into two virtual Xbox 360 controllers on your Windows PC over local Wi-Fi or a USB cable. Use your phone as a wireless gamepad for PC games, with two-player couch co-op support. Works with any game that accepts an Xbox 360 controller, such as Tekken 7, FIFA, and other Steam or Windows games.

- Two independent virtual controllers (Player 1 and Player 2)
- Multi-touch safe: every button change sends the full button state
- Game rumble is sent back to the phone as vibration
- USB cable mode through ADB (no Wi-Fi needed)

## Requirements

- Windows 10 or 11 (64-bit)
- Python 3.10 or newer, with "Add python.exe to PATH" ticked during install
- Both phones and the PC on the same Wi-Fi (for Wi-Fi mode)
- Internet connection for the one-time setup

## Setup (one time)

1. Download this repo as a ZIP (green **Code** button > **Download ZIP**) and extract it.
2. Open the extracted folder in **Command Prompt** or **PowerShell**. (Tip: type `cmd` in the folder's address bar and press Enter.)
3. Run the setup script:

   ```
   powershell -ExecutionPolicy Bypass -File setup.ps1
   ```

   This script will:
   - check Python
   - install Python packages from `requirements.txt`
   - download Android platform-tools (adb) into `platform-tools/`
   - download and start the ViGEmBus driver installer. **Click "Yes" when Windows asks for Administrator permission** and follow the installer. Restart the PC if a virtual controller does not appear afterwards.

## Run the server

```
python server.py
```

The console shows a link and a QR code, for example `http://192.168.1.10:5000`.

- **Wi-Fi mode:** open that link on both phones (or scan the QR code).
- **USB mode:** enable *USB debugging* on the phone (Developer options), connect it with a cable, accept the debugging prompt on the phone, then restart `python server.py`. Open `http://localhost:5000` on the phone.

Each phone picks **Player 1** or **Player 2**. Windows will show them as Xbox 360 controllers in *Set up USB game controllers* (`joy.cpl`).

Press `Ctrl+C` in the console to stop the server.

## GTA 5 remote (whole game from the phone, no mouse or keyboard)

Open `http://<pc-ip>:5000/gta5` on the phone (the console prints this link too), or tap **Switch to GTA 5 layout** on the player screen. There is no player screen here: GTA is single player, so the page takes controller 1 by itself. The Tekken layout stays at `/`.

**Playing (controller)**

- **Move stick:** touch any empty spot on the left half and drag. The stick appears under your finger.
- **Look stick:** touch any empty spot on the right half and drag. Both sticks work at the same time.
- **Buttons:** LT, LB, RB, RT, A, B, X, Y, D-pad, Select, Start, L3 and R3 (stick clicks). GTA's own menus work with these too.

**Layouts for vehicles**

The row of icons under the Cheats button (🚶 🚗 🏍️ 🚤 🚁 ✈️) switches the screen to that vehicle's layout: bigger pedals for ground vehicles (red LT = brake, green RT = gas), bigger yaw keys for helicopter and plane, and every button shows what it does there (Horn, Handbrake, Throttle up, Landing gear ...). The captions follow GTA V's default Xbox controller scheme.

The page cannot see inside the game, so it guesses: each time you press **Y** (get in / get out) it flips between On foot and the last vehicle layout you used. If it guesses wrong (for example you got into a helicopter), tap the right icon once; it remembers that vehicle for the next Y. You can turn the guessing off in Settings.

**Everything else (top centre of the screen)**

- **🎮 Cheats:** every GTA V PC cheat as a button, in groups (Player, Wanted, Weapons, Vehicles, World & Fun). Tap one and the PC opens the cheat box (`~`), types the code and presses Enter.
- **⛶ Fullscreen:** always visible. It also tries once by itself on your first tap. On iPhone, Safari has no fullscreen: use Share > Add to Home Screen and open it from there.
- **🖱️ Mouse:** the phone becomes a touchpad. Drag = move the cursor, tap = left click, two-finger tap = right click, two fingers up/down = scroll. There are buttons for left/right click, scroll and a "hold" switch for dragging.
- **⌨️ Keyboard:** a full on-screen keyboard (letters, digits, symbols, F1-F12, arrows, Home/End/PgUp/PgDn, Ins/Del, Caps). Shift, Ctrl and Alt apply to the next key you press.
- **Game keys tab:** one-tap buttons for the default GTA V PC keys that are not on a controller (interaction menu, switch character, weapon slots 1-9, camera, special ability, ...).
- **Settings tab:** vibration, look speed (pad), mouse speed (touchpad).

Notes:

- Cheats, mouse and keyboard need Windows. GTA V must be the active window on the PC, so don't click elsewhere on the PC while playing. The `~` key assumes a US keyboard layout.
- Cheats work in Story Mode free roam only. They do not work during missions, and using one turns off auto-save. Do not use them in GTA Online.
- **The cheat box is a toggle.** `~` opens it and a second `~` closes it. If the PC presses `~` while the box is already open, the cheat's letters go to the game as real keys (for example `P` opens the pause menu and Enter then picks Map). To avoid that the server remembers whether it thinks the box is open and only presses `~` when it is closed. The **📦 Cheat box** button at the top of the Cheats screen shows that guess. If it is wrong (the box is visible on the PC but the button says "closed", or the other way round) tap it once to fix it. In Settings, **After a cheat the PC box** tells the server whether the box closes itself after Enter (default) or stays open. Watch the PC screen after your first cheat to see which one is true for your game.
- **🔧 Fix cheats (wizard):** if cheats still misbehave, open this tab with GTA active on the PC. It asks 3 short questions (did the `~` box appear? was TURTLE typed fully? is the box still there after Enter?) and sets the entry mode, the typing speed and the after-Enter behaviour for you. If your game has no cheat box at all, it switches to **direct typing** (the letters are typed straight into the game, no `~` and no Enter). You can also switch this by hand in Settings > **Cheat entry**.
- After every cheat the server waits about a second before it types anything else, so the next cheat's `~` cannot collide with a box that is still closing.
- **Cheat typing speed** (Settings) is Slow by default. If cheats still misfire or lose a letter, set it to Very slow. You can also raise `KEY_HOLD`, `KEY_GAP` and `CONSOLE_DELAY` at the top of `pc_keys.py`.
- To add or remove cheats, edit `cheats.json` (no restart needed). Only plain letters and digits are accepted. The phone can only trigger codes listed in that file, and only the keys and mouse buttons built into `pc_keys.py`.
- If you run the game as Administrator, run `python server.py` as Administrator too, otherwise Windows blocks the typed keys and mouse moves.
- If you close the page while a mouse button is held, the server lets it go, so nothing stays stuck.

## Troubleshooting

| Problem | Fix |
|---|---|
| `Could not import vgamepad` | Run `python -m pip install -r requirements.txt` again. |
| `Could not create virtual controllers` | ViGEmBus driver is missing. Run `setup.ps1` again, then restart the PC. |
| Phone cannot open the link | Check both devices are on the same Wi-Fi. Try the other IP addresses printed in the console. Allow Python through Windows Firewall when asked. |
| Game does not see the controller | Start the server before opening the game, and make sure the game is set to use an Xbox 360 controller. |

## Project layout

```
phone-gamepad/
├── server.py          # FastAPI + WebSocket server, virtual gamepad logic
├── pc_keys.py         # Keyboard typing for GTA 5 cheats (Windows, ctypes)
├── cheats.json        # GTA 5 cheat list shown on the phone (editable)
├── templates/
│   ├── index.html     # Phone controller UI (Tekken layout)
│   └── gta5.html      # Phone remote (GTA 5: pad + mouse + keyboard + cheats)
├── requirements.txt   # Python packages
├── setup.ps1          # One-time setup (downloads adb and ViGEmBus)
├── .gitignore
└── README.md
```

## FAQ

**Can I use my phone as a controller for my PC?**
Yes. Open the link printed by `python server.py` in the phone browser. No app install is needed.

**Can two phones control a PC game together?**
Yes. Two phones become Player 1 and Player 2, each with its own virtual Xbox 360 controller. Useful for local two-player games.

**Does it work without Wi-Fi?**
Yes, with a USB cable on Android. Enable USB debugging and the server forwards the port over ADB.

**Why does my game not detect the controller?**
Start `python server.py` before opening the game. Make sure the game uses an Xbox 360 controller layout. The ViGEmBus driver must be installed.

**Is this an Xbox controller emulator?**
It emulates the Xbox 360 controller type, using the ViGEmBus driver. It is not affiliated with Microsoft or Xbox.

**Does it work on iPhone?**
The Wi-Fi mode works in Safari. The USB mode uses ADB and works with Android phones only. Vibration (rumble) feedback depends on the browser.

**Is it low latency?**
It uses native WebSockets and sends the full button state on every change, so input is fast and button combos do not drop.

**Which games work?**
Any Windows game or emulator that supports an Xbox 360 controller, for example Steam games with controller support, Tekken 7, and racing or fighting games.

## Keywords

phone gamepad, use phone as controller, phone to PC controller, virtual Xbox 360 controller, virtual gamepad Windows, ViGEmBus, vgamepad Python, remote gamepad over Wi-Fi, two player couch co-op PC, Android controller for PC, ADB USB gamepad, Xbox 360 controller emulator Python

## Author

**Muhammad Bilal** ([@Bilal-Sardar](https://github.com/Bilal-Sardar))

Created and maintained by Muhammad Bilal. Feedback, issues, and pull requests are welcome.

## Credits

- [ViGEmBus](https://github.com/nefarius/ViGEmBus) by Nefarius (virtual gamepad driver)
- [vgamepad](https://github.com/yannbouteiller/vgamepad) (Python binding)
- [Android SDK Platform-Tools](https://developer.android.com/tools/releases/platform-tools) (Apache 2.0)

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
