# KM2DS: play PS5 with keyboard and mouse

KM2DS turns your PC's keyboard and mouse into a **real DualSense controller**. Windows sees `VID_054C & PID_0CE6`, and games show the ✕ ○ □ △ button prompts instead of treating it as an Xbox pad.

Typical use: start Remote Play on the PS5, connect from Windows with a streaming client, run KM2DS, and play games without keyboard/mouse support (GTA6, for example). Only **Veyra** has been tested; the official PS Remote Play client and chiaki-ng are untested.

> **Relation to VIIPER**: the virtual controller is created by the upstream project [VIIPER](https://github.com/DualSenseClient/VIIPER) (GPL-3.0, archived). KM2DS is its keyboard/mouse front end: it translates keyboard and mouse input into DualSense reports, and adds a GUI for setup, key mapping and feel. This project is not VIIPER and does not modify it.

The documentation is written in Chinese; the app itself has an English UI (switch in the top-right corner).

## Highlights

- Full DualSense mapping: buttons, sticks, analog triggers, touchpad, PS button.
- `Pause` switches between keyboard/mouse and a **real controller plugged into the PC** without dropping the stream, so rumble and adaptive triggers keep working.
- Chinese / English UI, first-run setup wizard, on-screen key hints, live key remapping.

## Requirements

Windows 10/11 x64, administrator rights, and network access on first run (two components, about 31 MB in total, downloaded from their upstream releases and verified by SHA256).

## Use it

1. Download the source zip from [Releases](https://github.com/minweiS/KM2DS/releases) (there is no packaged exe yet) and unzip it into a permanent folder.
2. Install Python 3.11, then run `pip install -r requirements.txt` in that folder.
3. Double-click `KM2DS.bat` and approve the administrator prompt.
4. Follow the setup wizard (download the service, install the driver, start the service). A reboot is needed after the driver install.
5. Press **Start / restart** on the overview page, connect your streaming client, then press `ScrollLock` in game to take over the keyboard and mouse. `Pause` switches to a real controller and back.

If you cannot find `KM2DS.bat` after unzipping, you are one folder too high. The detailed guides are in Chinese: [quick start](docs/QUICKSTART.md), [troubleshooting](docs/TROUBLESHOOTING.md).

Default layout (set up for GTA6; change it in the app if you play something else): `WASD` left stick, mouse right stick, left/right mouse button = R2/L2, `Space` `Ctrl` `R` `F` = ✕ ○ □ △, `IJKL` D-pad.

## Run from source

To modify the code or track the latest version, clone the repository. You need Python 3.11 and PyQt5.

```
git clone https://github.com/minweiS/KM2DS.git KM2DS
cd KM2DS
pip install -r requirements.txt
KM2DS.bat
```

Tests: `python -m pytest tests -q`. Build: `powershell -ExecutionPolicy Bypass -File packaging\build.ps1` (needs PyInstaller).

## License

This project is licensed under [GPL-3.0](LICENSE.md): you are free to use, modify and redistribute it, and any redistribution (including a packaged `KM2DS.exe`) must come with the license and the corresponding source code. The GUI library PyQt5 is also GPL-3.0. VIIPER and the usbip-win2 driver are not bundled; see [docs/THIRD-PARTY-NOTICES.md](docs/THIRD-PARTY-NOTICES.md).
