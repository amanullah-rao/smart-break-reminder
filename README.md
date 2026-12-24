# Smart Break

A simple desktop reminder that helps you rest your eyes. Set a work time (for
example 60 minutes). When it ends, a pop-up appears on top of everything with a
sound and a countdown telling you to take a short break (for example 5 minutes).

## Features

- Circular countdown timer with Start / Pause / Resume / Reset
- Break pop-up that stays on top of your work, with sound and progress bar
- Snooze a break for 5 minutes (up to 2 times in a row) or skip it
- Quick presets: 25/5, 50/10, 60/5, plus custom durations
- Hide to system tray, or exit completely (choose when closing, or remember it)
- Start automatically when Windows opens
- Handles sleep: if the computer was away for at least a break's length, a fresh
  focus cycle starts; a shorter interruption pauses the timer
- Notices when you step away: time off the keyboard and mouse as long as a break
  counts as one, and a fresh focus cycle starts when you are back (with Repeat off, the timer goes back to Ready)
- A small heads-up one minute before each break
- Holds the break while a full-screen app or a presentation is in front, and shows it afterwards
- A live hourglass icon in the tray and on the taskbar: the sand in the top bulb is the time left, the sand
  below is the time gone. Teal sand is work, amber sand is a break; a paused timer fades and stops.
- Hover the tray icon to see the time left until the next break
- Opening the app again brings the running window to the front
- Away detection, the heads-up, the full-screen hold and the live icon each have a switch in the settings
  (away detection and the full-screen hold work on Windows only)
- Light, Dark and Auto themes (Auto follows the Windows setting, including the title bar)
- Five visual styles, each in light and dark. Press **Style** in the header to preview and pick one:
  **Modern** (clean cards and soft shadows), **Soft UI** (neumorphism), **Glass** (frosted cards over a
  gradient), **3D** (physical buttons and a glowing LCD dial) and **HUD** (sci-fi neon)
- Sharp on high-DPI (125% / 150%) displays
- Tells you when a new version is out (the .exe versions look here on GitHub twice a day; switch it off in
  **About**). Nothing is installed until you press **Update app**: it downloads the new version, checks its
  SHA-256 and restarts, and the running timer carries over
- Break history (latest 500 kept) and "breaks completed today" counter
- Keyboard shortcuts: `Ctrl+Space` start/pause, `Ctrl+S` save, `Ctrl+H` history

## Download (Windows)

Get one of these from the [Releases](../../releases) page. No Python needed.

- **`SmartBreak-Setup-<version>.exe`**: the installer. It installs for your user only (no administrator
  permission), adds a Start Menu entry (and a desktop shortcut if you tick it) and an uninstaller in
  Windows *Apps*. Installing a newer version over an older one keeps your settings and history.
- **`SmartBreak.exe`**: portable. Double-click it, nothing is installed.

Version 1.2.0 and older have no Update button: install a newer version once by hand.

Windows may show a SmartScreen warning because the app is not code-signed. Click **More info**, then
**Run anyway**.

## Run from source

Requires Python 3.9+.

```bash
pip install -r requirements.txt
python Break_Reminder.py
```

`pillow` draws the styles and `pystray` adds the system tray. Both are optional: without Pillow the app
uses a plain flat look, and without pystray the tray option is disabled.
(Tk cannot blur, so Glass is a close imitation of frosted glass rather than a real blur.)

## Run the tests

```bash
python -m unittest discover tests
```

## Build the .exe yourself

```bash
pip install pyinstaller
pyinstaller --onefile --windowed --clean --name SmartBreak ^
  --icon assets/smart_break.ico --add-data "assets;assets" ^
  --collect-submodules pystray --hidden-import pystray._win32 ^
  --hidden-import PIL._tkinter_finder Break_Reminder.py
```

The executable will be in the `dist` folder.

To build the installer, install [Inno Setup 6](https://jrsoftware.org/isinfo.php) and run, from the
project folder:

```bash
iscc installer\SmartBreak.iss
```

It packs `dist\SmartBreak.exe` into `installer\Output\SmartBreak-Setup-<version>.exe`.

### Publishing a version

Running copies offer the latest GitHub release as an update, so:

1. Raise `VERSION` in `Break_Reminder.py` and `MyAppVersion` in `installer/SmartBreak.iss` (same number).
2. Build the .exe and the installer.
3. Create a release with the tag `v<version>` (for example `v1.3.0`) and attach a file named exactly
   `SmartBreak.exe`, plus the installer. Drafts and pre-releases are ignored.

The fixed icon (used by the .exe, shortcuts and installer) lives in `assets/`. It is drawn by
`smart_break_icon.py`, which also draws the live tray and taskbar frames. After changing the drawing, run
`python tools/make_icon.py` to write the icon files again.

## Settings location

Settings and history are saved in your user folder:
`.break_reminder_config.json` and `.break_reminder_history.json`.

## License

MIT. See [LICENSE](LICENSE).

*Smart Break is a wellness reminder, not medical advice.*
