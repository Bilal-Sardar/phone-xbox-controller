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
├── templates/
│   └── index.html     # Phone controller UI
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
