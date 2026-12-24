"""Smart Break - reliable desktop work/break reminder (Python 3.9+).
Run: python Break_Reminder.py
Optional tray: python -m pip install -r requirements.txt
Tests: python -m unittest discover tests
Windows executable:
python -m PyInstaller --onefile --windowed --clean --name SmartBreak --icon assets/smart_break.ico --add-data "assets;assets" --collect-submodules pystray --hidden-import pystray._win32 --hidden-import PIL._tkinter_finder Break_Reminder.py
"""
import ctypes
import json
import math
import os
import platform
import queue
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import datetime, timedelta
from pathlib import Path
from tkinter import ttk, messagebox

import smart_break_icon as icons
import smart_break_ui as ui
import smart_break_update as updates

NAME = "Smart Break"
VERSION = "1.3.0"
SYSTEM = platform.system()
CONFIG = Path.home() / ".break_reminder_config.json"
HISTORY = Path.home() / ".break_reminder_history.json"
LOCK = Path.home() / ".smart_break.lock"
SHOW_FLAG = Path.home() / ".smart_break.show"   # a second launch drops this to wake the first
REGKEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
DEFAULTS = dict(work_minutes=60, break_minutes=5, repeat=True,
                startup=False, sound="chime", close_action="ask", theme="system", style="saas",
                idle_detect=True, warn_before=True, respect_fullscreen=True, icon_live=True, update_check=True)
CLOSE_LABELS = {"ask": "Ask me every time",
                "tray": "Hide to system tray",
                "exit": "Exit the program"}
THEME_LABELS = {"light": "☀ Light", "dark": "☾ Dark", "system": "Auto"}
# assets/ sits next to this file, or inside the PyInstaller bundle (--add-data)
ASSETS = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) / "assets"
APP_ICON = ASSETS / "smart_break.ico"
TRAY_ICON = ASSETS / "smart_break.png"
HISTORY_LIMIT = 500          # entries kept on disk
SNOOZE_SECONDS = 300
MAX_SNOOZES = 2              # in a row, per break
WARN_SECONDS = 60            # heads-up this long before a break
MIN_AWAY_SECONDS = 60        # being away shorter than this never counts as a break
UPDATE_EVERY = 12 * 3600     # look for a new version this often
UPDATE_RETRY = 3600          # and this soon after a failed look
EVENT_LABELS = {"completed": "Break completed", "skipped": "Break skipped",
                "snoozed": "Break snoozed", "natural": "Rested away from the screen"}


def valid_minutes(value):
    number = float(value)
    if not math.isfinite(number) or not 0.05 <= number <= 1440:
        raise ValueError("Minutes must be between 0.05 and 1440.")
    return number


def read_json(path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def write_json(path, data):
    temp = path.with_suffix(path.suffix + ".tmp")
    try:
        with temp.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        temp.replace(path)
    finally:
        try:
            temp.unlink(missing_ok=True)
        except OSError:
            pass


def load_settings():
    result = DEFAULTS.copy()
    saved = read_json(CONFIG, {})
    if not isinstance(saved, dict):
        return result
    for key in ("work_minutes", "break_minutes"):
        try:
            result[key] = valid_minutes(saved.get(key, result[key]))
        except (ValueError, TypeError, OverflowError):
            pass
    for key in ("repeat", "startup", "idle_detect", "warn_before", "respect_fullscreen", "icon_live", "update_check"):
        if isinstance(saved.get(key), bool):
            result[key] = saved[key]
    if saved.get("sound") in ("off", "beep", "chime"):
        result["sound"] = saved["sound"]
    if saved.get("close_action") in CLOSE_LABELS:
        result["close_action"] = saved["close_action"]
    elif saved.get("close_to_tray") is True:      # migrate older settings file
        result["close_action"] = "tray"
    if saved.get("theme") in THEME_LABELS:
        result["theme"] = saved["theme"]
    if saved.get("style") in ui.STYLES:
        result["style"] = saved["style"]
    return result


def load_history():
    raw = read_json(HISTORY, [])
    result = []
    if not isinstance(raw, list):
        return result
    for item in raw:
        try:
            if isinstance(item, str):  # migrate earlier app history
                stamp, label = item.split(" - ", 1)
                stamp = datetime.strptime(stamp, "%d-%m-%Y %H:%M").isoformat()
                event = {"Break completed": "completed", "Break skipped": "skipped"}.get(label)
            elif isinstance(item, dict):
                stamp, event = item["timestamp"], item["event"]
                datetime.fromisoformat(stamp)
            else:
                continue
            if event in EVENT_LABELS:
                result.append(dict(timestamp=stamp, event=event))
        except (KeyError, ValueError, TypeError):
            continue
    return result[:HISTORY_LIMIT]


def completed_today(history, today=None):
    today = today or datetime.now().date().isoformat()
    return sum(h["event"] in ("completed", "natural") and h["timestamp"][:10] == today for h in history)


def system_prefers_dark():
    """True when Windows apps are set to dark mode."""
    if SYSTEM != "Windows":
        return False
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize") as key:
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
    except OSError:
        return False


def resolve_theme(choice, system_dark):
    """'system' follows Windows; returns 'light' or 'dark'."""
    if choice == "system":
        return "dark" if system_dark else "light"
    return choice


def windows_setup():
    """Sharp text on scaled (125% / 150%) displays, and our own taskbar icon
    instead of python.exe's when run from source."""
    if SYSTEM != "Windows":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SmartBreak.App")
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def style_title_bar(window, dark):
    """Dark or light Windows title bar (Windows 10 20H1+ / 11; ignored elsewhere)."""
    if SYSTEM != "Windows":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1 if dark else 0)
        for attribute in (20, 19):   # DWMWA_USE_IMMERSIVE_DARK_MODE, and its pre-20H1 number
            if ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                                         ctypes.sizeof(value)) == 0:
                break
        # NOMOVE | NOSIZE | NOZORDER | NOACTIVATE | FRAMECHANGED: repaint the frame now
        ctypes.windll.user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x37)
    except Exception:
        pass


class LastInputInfo(ctypes.Structure):
    _fields_ = [("cbSize", ctypes.c_uint), ("dwTime", ctypes.c_uint)]


def idle_seconds():
    """Seconds since the last keyboard or mouse input (Windows only, else None)."""
    if SYSTEM != "Windows":
        return None
    try:
        info = LastInputInfo()
        info.cbSize = ctypes.sizeof(info)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000
    except Exception:
        return None


def fullscreen_busy():
    """True while a full-screen app or a presentation is in front (Windows only)."""
    if SYSTEM != "Windows":
        return False
    try:
        state = ctypes.c_int()
        if ctypes.windll.shell32.SHQueryUserNotificationState(ctypes.byref(state)) != 0:
            return False
        return state.value in (2, 3, 4)   # busy / Direct3D full screen / presentation mode
    except Exception:
        return False


def away_threshold(break_seconds):
    """How long the keyboard must stay untouched for it to count as a break."""
    return max(break_seconds, MIN_AWAY_SECONDS)


def tooltip_text(state, remaining, deferred=False):
    if state == "work":
        if deferred:
            return "Break waiting for your full-screen app"
        return "Next break in under 1 min" if remaining <= 60 else f"Next break in {math.ceil(remaining / 60)} min"
    if state == "break":
        return f"On break, {fmt(remaining)} left"
    if state == "paused":
        return f"Paused, {fmt(remaining)} left"
    return "Ready"


def work_area(window):
    """(left, top, right, bottom) of the screen without the taskbar."""
    if SYSTEM == "Windows":
        try:
            from ctypes import wintypes
            rect = wintypes.RECT()
            if ctypes.windll.user32.SystemParametersInfoW(0x30, 0, ctypes.byref(rect), 0):   # SPI_GETWORKAREA
                return rect.left, rect.top, rect.right, rect.bottom
        except Exception:
            pass
    return 0, 0, window.winfo_screenwidth(), window.winfo_screenheight() - 48


def no_activate(window):
    """Stop a pop-up from taking keyboard focus or showing in the taskbar (Windows)."""
    if SYSTEM != "Windows":
        return
    try:
        window.update_idletasks()
        hwnd = ctypes.windll.user32.GetAncestor(window.winfo_id(), 2) or window.winfo_id()   # GA_ROOT
        style = ctypes.windll.user32.GetWindowLongW(hwnd, -20)                                # GWL_EXSTYLE
        ctypes.windll.user32.SetWindowLongW(hwnd, -20, style | 0x08000000 | 0x80)             # NOACTIVATE | TOOLWINDOW
    except Exception:
        pass


def signal_running_instance(timeout=3.0):
    """Ask the copy that is already running to show its window. True if it answered."""
    try:
        if SYSTEM == "Windows":
            ctypes.windll.user32.AllowSetForegroundWindow(-1)   # let the other copy come to the front
        SHOW_FLAG.write_text("show", encoding="utf-8")
    except Exception:
        return False
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not SHOW_FLAG.exists():
            return True
        time.sleep(0.1)
    try:
        SHOW_FLAG.unlink(missing_ok=True)
    except OSError:
        pass
    return False


def consume_show_request():
    """True once if another launch asked this copy to show itself."""
    try:
        SHOW_FLAG.unlink()
        return True
    except OSError:
        return False


class InstanceLock:
    """OS-released file lock; no network or background server needed."""
    def __init__(self):
        self.file = None

    def acquire(self):
        self.file = LOCK.open("a+b")
        if self.file.seek(0, 2) == 0:
            self.file.write(b"0")
            self.file.flush()
        self.file.seek(0)
        try:
            if SYSTEM == "Windows":
                import msvcrt
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            self.file.close()
            self.file = None
            return False

    def close(self):
        if self.file:
            self.file.close()
            self.file = None


def startup_command():
    if getattr(sys, "frozen", False):
        args = [sys.executable, "--autostart"]
    else:
        exe = Path(sys.executable)
        pythonw = exe.with_name("pythonw.exe")
        args = [str(pythonw if pythonw.exists() else exe), str(Path(__file__).resolve()), "--autostart"]
    return subprocess.list2cmdline(args)


def startup_entry():
    """The command Windows runs at login for Smart Break, or None."""
    if SYSTEM != "Windows":
        return None
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, REGKEY) as key:
            return str(winreg.QueryValueEx(key, "BreakReminder")[0])
    except OSError:
        return None


def sync_startup():
    """Is start at login on? An entry whose program was moved or deleted is pointed at this copy;
    one that starts another working copy is left alone."""
    entry = startup_entry()
    if entry is None:
        return False
    paths = [quoted or plain for quoted, plain in re.findall(r'"([^"]*)"|(\S+)', entry)]
    if not all(os.path.exists(path) for path in paths if path != "--autostart"):
        try:
            set_startup(True)
        except OSError:
            pass
    return True


def set_startup(enabled):
    import winreg
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, REGKEY, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, "BreakReminder", 0, winreg.REG_SZ, startup_command())
        else:
            try:
                winreg.DeleteValue(key, "BreakReminder")
            except FileNotFoundError:
                pass


def parse_resume(argv):
    """The timer handed over by the version before an update, or None.
    --resume=state:phase:remaining:total:break_total:snoozes:window:old version"""
    text = next((arg[9:] for arg in argv if arg.startswith("--resume=")), None)
    if text is None:
        return None
    try:
        state, phase, remaining, total, break_total, snoozes, window, version = text.split(":")
        remaining, total, break_total, snoozes = float(remaining), float(total), float(break_total), int(snoozes)
        if (state in ("idle", "work", "paused") and phase in ("work", "break") and 0 <= remaining <= total <= 86400
                and 0 < break_total <= 86400 and 0 <= snoozes <= MAX_SNOOZES):
            return dict(state=state, phase=phase, remaining=remaining, total=total, break_total=break_total,
                        snoozes=snoozes, window=window, version=version)
    except ValueError:
        pass
    return None


def fmt(seconds):
    minutes, seconds = divmod(max(0, math.ceil(seconds)), 60)
    return f"{minutes:02d}:{seconds:02d}"


class App:
    def __init__(self, root):
        self.root = root
        self.settings = load_settings()
        self.settings["startup"] = sync_startup()
        self.history = load_history()
        self.state = "idle"
        self.phase = "work"
        self.remaining = self.settings["work_minutes"] * 60
        self.total = self.remaining
        self.break_total = self.settings["break_minutes"] * 60
        self.deadline = 0
        self.last_wall = time.time()
        self.overlay = None
        self.tray = None
        self.tray_thread = None
        self.tray_error = ""
        self.commands = queue.Queue()   # thread-safe messages from tray / sound threads
        self.closing = False
        self.asking_exit = False     # the "Exit?" question is open
        self.notice_until = 0
        self.sound_busy = threading.Lock()
        self.tick_id = None
        self.snoozes = 0
        self.history_win = None
        self.history_box = None
        self.next_theme_check = 0
        self.busy = False            # a full-screen app / presentation is in front
        self.next_busy_check = 0
        self.busy_ended = float("-inf")   # when the last full-screen app closed
        self.away = False            # user has been off the keyboard long enough to count as a break
        self.next_idle_check = 0
        self.deferred = False        # break is due but waiting for a full-screen app to end
        self.warned = False          # the 1-minute heads-up was already given this cycle
        self.cycle_start = time.monotonic()
        self.toast = None
        self.toast_id = None
        self.tray_title = ""
        self.icon_key = None         # what the live tray / taskbar icon currently shows
        self._icon_photos = []       # (non-Windows) keeps Tk images alive
        self._hicons = ()            # (Windows) icon handles currently on the window
        self.update = None           # a newer version on GitHub
        self.update_busy = False     # looking for or downloading one right now
        self.update_ready = False    # the user pressed Update and the download is checked
        self.update_text = ""        # what the About window says about it
        self.about = None
        self.restart_args = None     # set: install the update after closing, and start again with these
        self.next_update_check = time.monotonic() + 20
        self.system_dark = system_prefers_dark()
        self.picker = None
        self.stage = None
        # 1.0 at 100% display scaling, 1.5 at 150%, ... (fonts scale on their own).
        # On short screens, shrink spacing so the window still fits above the taskbar.
        dpi_scale = max(1.0, root.winfo_fpixels("1i") / 96)
        screen_h = root.winfo_screenheight()
        self.scale = max(0.8, min(dpi_scale, (screen_h - 120 * dpi_scale) / 780))
        self.make_look()

        # Form values live outside build() so a theme switch keeps unsaved typing.
        self.work_var = tk.StringVar(value=f"{self.settings['work_minutes']:g}")
        self.break_var = tk.StringVar(value=f"{self.settings['break_minutes']:g}")
        self.repeat_var = tk.BooleanVar(value=self.settings["repeat"])
        self.startup_var = tk.BooleanVar(value=self.settings["startup"])
        self.close_var = tk.StringVar(value=CLOSE_LABELS[self.settings["close_action"]])
        self.sound_var = tk.StringVar(value=self.settings["sound"])
        self.idle_var = tk.BooleanVar(value=self.settings["idle_detect"])
        self.warn_var = tk.BooleanVar(value=self.settings["warn_before"])
        self.fullscreen_var = tk.BooleanVar(value=self.settings["respect_fullscreen"])
        self.live_icon_var = tk.BooleanVar(value=self.settings["icon_live"])
        self.update_var = tk.BooleanVar(value=self.settings["update_check"])

        root.title(NAME)
        try:
            if SYSTEM == "Windows":
                root.iconbitmap(default=str(APP_ICON))
            else:
                root.iconphoto(True, tk.PhotoImage(file=str(TRAY_ICON)))
        except (tk.TclError, OSError):
            pass   # icon file missing; Tk keeps its default
        self.build()
        self.fit_window()
        self.setup_tray()
        root.protocol("WM_DELETE_WINDOW", self.close_window)
        root.bind("<Control-space>", lambda e: self.toggle())
        root.bind("<Control-s>", lambda e: self.save())
        root.bind("<Control-h>", lambda e: self.show_history())
        resumed = parse_resume(sys.argv)
        self.start_window = resumed["window"] if resumed else "normal"
        if resumed:
            self.resume(resumed)
        self.tick()
        if "--autostart" in sys.argv:
            root.after(600, self.autostart)

    def px(self, pixels):
        """Scale a 100%-display pixel size to the current display."""
        return round(pixels * self.scale)

    # ------------------------------------------------------------ look
    def make_look(self):
        style = self.settings["style"] if ui.HAVE_PIL else "saas"
        self.look = ui.Look(style, resolve_theme(self.settings["theme"], self.system_dark), self.scale)
        self.c = self.look.pal

    def apply_style(self):
        """ttk only styles the few native widgets we still use: entries, drop-downs and the scrollbar."""
        c, px = self.c, self.px
        style = ttk.Style(self.root)
        style.theme_use("clam")
        flat = dict(bordercolor=c["field"], lightcolor=c["field"], darkcolor=c["field"])
        calm = {name: [("focus", c["field"])] for name in ("bordercolor", "lightcolor", "darkcolor")}
        style.configure("Field.TEntry", padding=px(4), fieldbackground=c["field"], foreground=c["text"],
                        insertcolor=c["text"], borderwidth=0, **flat)
        style.map("Field.TEntry", **calm)
        style.configure("Field.TCombobox", padding=px(4), fieldbackground=c["field"], foreground=c["text"],
                        background=c["field"], arrowcolor=c["accent"], borderwidth=0, arrowsize=px(14), **flat)
        style.map("Field.TCombobox", fieldbackground=[("readonly", c["field"])], foreground=[("readonly", c["text"])],
                  selectbackground=[("readonly", c["field"])], selectforeground=[("readonly", c["text"])],
                  background=[("active", c["field"]), ("readonly", c["field"])], arrowcolor=[("active", c["text"])],
                  **calm)
        # the combobox drop-down list is a plain Tk listbox
        for option, value in (("background", c["field"]), ("foreground", c["text"]),
                              ("selectBackground", c["accent"]), ("selectForeground", c["accent_fg"])):
            self.root.option_add(f"*TCombobox*Listbox.{option}", value)
        style.configure("Vertical.TScrollbar", background=c["button"], troughcolor=c["card"], arrowcolor=c["muted"],
                        bordercolor=c["card"], lightcolor=c["button"], darkcolor=c["button"])
        style.map("Vertical.TScrollbar", background=[("active", c["button_hover"])])

    def set_theme(self, choice):
        self.settings["theme"] = choice
        self.persist()
        self.rebuild()

    def set_style(self, choice):
        self.settings["style"] = choice
        self.persist()
        self.rebuild()

    def rebuild(self):
        """Redraw every window in the current look; timer state is untouched."""
        self.make_look()
        history_open, overlay_open = self.history_win is not None, self.overlay is not None
        self.close_history()
        self.close_overlay()
        self.close_toast()
        self.picker = None
        for child in self.root.winfo_children():
            child.destroy()
        self.build()
        self.fit_window()
        self.render()
        style_title_bar(self.root, self.c["dark"])
        if overlay_open:
            self.show_overlay()
        if history_open:
            self.show_history()

    def fit_window(self):
        """Make the window big enough for the current style's content, within the screen.
        It never gets smaller than it already is, so a size the user chose is kept."""
        root, px = self.root, self.px
        root.update_idletasks()
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        need_w, need_h = root.winfo_reqwidth(), root.winfo_reqheight()
        cur_w, cur_h = (root.winfo_width(), root.winfo_height()) if root.winfo_viewable() else (0, 0)
        root.geometry(f"{min(max(px(960), need_w, cur_w), screen_w - 40)}x{min(max(px(730), need_h, cur_h), screen_h - 80)}")
        root.minsize(min(need_w, screen_w - 40), min(need_h, screen_h - 80))

    def button(self, parent, text, command, kind="plain", **options):
        return ui.StyledButton(parent, self.look, text, command, kind=kind, **options)

    def label(self, parent, text="", size=11, bold=False, muted=False, **options):
        return tk.Label(parent, text=text, bg=parent.cget("bg"), fg=self.c["muted"] if muted else self.c["text"],
                        font=self.look.font(size, bold), **options)

    # ------------------------------------------------------------ layout
    def build(self):
        look, c, px = self.look, self.c, self.px
        self.apply_style()
        self.root.configure(bg=c["bg"])

        header = tk.Frame(self.root, bg=c["header"], padx=px(24), pady=px(8))
        header.pack(fill="x")
        titles = tk.Frame(header, bg=c["header"])
        titles.pack(side="left")
        tk.Label(titles, text="Smart Break", bg=c["header"], fg=c["header_text"], font=look.font(24, True)).pack(anchor="w")
        tk.Label(titles, text="Focus well. Rest often. Feel better.", bg=c["header"], fg=c["header_sub"],
                 font=look.font(11)).pack(anchor="w", pady=(px(2), 0))
        for text, command, kind in (("Exit", self.quit, "danger"), ("About", self.show_about, "header")):
            self.button(header, text, command, kind, size=10, padx=12, pady=5).pack(side="right")
        if ui.HAVE_PIL:
            self.button(header, f"Style: {ui.STYLES[look.style]}  \u25be", self.show_styles, "header", size=10,
                        padx=12, pady=5).pack(side="right", padx=(0, px(4)))
        self.header_update = self.button(header, "Update app", self.update_from_header, "accent", size=10, padx=12, pady=5)
        if self.update:
            self.header_update.pack(side="right", padx=(0, px(4)))   # hidden until a new version is out
        themes = tk.Frame(header, bg=c["header"])
        themes.pack(side="right", padx=(0, px(10)))
        for key, label in THEME_LABELS.items():
            self.button(themes, label, lambda k=key: self.set_theme(k),
                        "tab_on" if self.settings["theme"] == key else "tab", size=10, padx=12, pady=5).pack(side="left")
        strip = ui.accent_strip(self.root, look)
        if strip is not None:
            strip.pack(fill="x")

        self.stage = ui.Stage(self.root, look)
        self.stage.pack(fill="both", expand=True)
        left, right = self.stage.column(0), self.stage.column(1)

        self.dial = ui.Dial(left, look, 300)
        self.dial.pack(pady=(px(2), px(6)))
        self.status = self.label(left, wraplength=px(300), justify="center")
        self.status.pack(fill="x", pady=px(6))
        buttons = tk.Frame(left, bg=c["card"])
        buttons.pack(fill="x", pady=px(2))
        self.start_button = self.button(buttons, "Start focus", self.toggle, "accent", pady=7)
        self.start_button.pack(side="left", fill="x", expand=True)
        self.button(buttons, "Reset", self.reset, pady=7).pack(side="left")
        self.stats = self.label(left, muted=True)
        self.stats.pack(fill="x", pady=(px(8), px(2)))
        self.label(left, "Ctrl+Space to start or pause", size=9, muted=True).pack(pady=px(2))

        self.label(right, "Your routine", size=16, bold=True).pack(anchor="w")
        presets = tk.Frame(right, bg=c["card"])
        presets.pack(fill="x", pady=(px(6), px(2)))
        for w, b in ((25, 5), (50, 10), (60, 5)):
            self.button(presets, f"{w} / {b}", lambda w=w, b=b: self.preset(w, b), pady=5).pack(side="left", expand=True, fill="x")
        for label, var in (("Work (minutes)", self.work_var), ("Break (minutes)", self.break_var)):
            row = tk.Frame(right, bg=c["card"])
            row.pack(fill="x", pady=px(1))
            self.label(row, label).pack(side="left")
            field = ui.Field(row, look, lambda parent, v=var: ttk.Entry(
                parent, textvariable=v, width=7, justify="center", style="Field.TEntry", font=look.font(11)))
            field.pack(side="right")
            # Tk entries treat Ctrl+H as Backspace; open history without deleting a digit.
            field.widget.bind("<Control-h>", lambda e: (self.show_history(), "break")[1])
        self.button(right, "Save durations", self.save, "accent", pady=6).pack(fill="x", pady=(px(2), 0))
        self.label(right, "Duration changes apply to the next focus cycle.", size=9, muted=True,
                   wraplength=px(330)).pack(anchor="w", pady=(0, px(4)))
        options = tk.Frame(right, bg=c["card"])
        options.pack(fill="x")
        options.columnconfigure(0, weight=1, uniform="options")
        options.columnconfigure(1, weight=1, uniform="options")
        windows = SYSTEM == "Windows"
        for index, (label, var, command, available) in enumerate((
                ("Repeat cycle", self.repeat_var, self.preferences, True),
                ("Start at login", self.startup_var, self.change_startup, windows),
                ("Away counts as break", self.idle_var, self.preferences, windows),
                ("Warn before break", self.warn_var, self.preferences, True),
                ("Hold in full-screen", self.fullscreen_var, self.preferences, windows),
                ("Live icon", self.live_icon_var, self.preferences, icons.HAVE_PIL))):
            ui.Switch(options, look, label, var, command, state="normal" if available else "disabled").grid(
                row=index // 2, column=index % 2, sticky="w")

        close_row = tk.Frame(right, bg=c["card"])
        close_row.pack(fill="x", pady=(px(4), 0))
        self.label(close_row, "When closing", size=10).pack(side="left")
        field = ui.Field(close_row, look, lambda parent: ttk.Combobox(
            parent, textvariable=self.close_var, values=list(CLOSE_LABELS.values()), state="readonly", width=19,
            style="Field.TCombobox", font=look.font(10)))
        field.pack(side="right")
        field.widget.bind("<<ComboboxSelected>>", lambda e: self.preferences())

        sound = tk.Frame(right, bg=c["card"])
        sound.pack(fill="x")
        self.label(sound, "Sound", size=10).pack(side="left")
        field = ui.Field(sound, look, lambda parent: ttk.Combobox(
            parent, textvariable=self.sound_var, values=("off", "beep", "chime"), state="readonly", width=7,
            style="Field.TCombobox", font=look.font(10)))
        field.pack(side="left", padx=px(8))
        field.widget.bind("<<ComboboxSelected>>", lambda e: self.preferences())
        self.button(sound, "Test", self.play_sound, padx=14, pady=5).pack(side="right")

        tk.Frame(right, bg=c["track"] if look.style == "soft" else c["border"], height=1).pack(fill="x", pady=px(3))
        recent_row = tk.Frame(right, bg=c["card"])
        recent_row.pack(fill="x")
        self.label(recent_row, "Recent activity", size=12, bold=True).pack(side="left")
        self.button(recent_row, "View all  \u203a", self.show_history, "link", size=10, padx=4, pady=2).pack(side="right")
        self.recent = self.label(right, size=10, muted=True, wraplength=px(330), justify="left", anchor="nw", height=3)
        self.recent.pack(anchor="w", fill="x", pady=(px(2), 0))   # always 3 lines tall, so the layout never jumps
        self.refresh_history()
        self.stage.fit()

    def persist(self):
        try:
            write_json(CONFIG, self.settings)
            return True
        except OSError as exc:
            messagebox.showwarning("Settings not saved", f"Changes work for this session only.\n\n{exc}", parent=self.root)
            return False

    def tray_missing_popup(self):
        messagebox.showinfo(
            NAME,
            "System tray support is missing.\n\n"
            f"Reason: {self.tray_error or 'unknown'}\n\n"
            f"Python used by this app:\n{sys.executable}\n\n"
            "Install it with:\n"
            f"\"{sys.executable}\" -m pip install --user pystray six pillow\n\n"
            "Then restart the app.",
            parent=self.root,
        )

    def preferences(self):
        label_to_key = {label: key for key, label in CLOSE_LABELS.items()}
        action = label_to_key.get(self.close_var.get(), "ask")
        if action == "tray" and not self.tray:
            action = "ask"
            self.close_var.set(CLOSE_LABELS["ask"])
            self.tray_missing_popup()
        self.settings.update(repeat=self.repeat_var.get(), sound=self.sound_var.get(),
                             close_action=action, idle_detect=self.idle_var.get(),
                             warn_before=self.warn_var.get(), respect_fullscreen=self.fullscreen_var.get(),
                             icon_live=self.live_icon_var.get(), update_check=self.update_var.get())
        self.next_busy_check = 0   # re-check full-screen right away if that option changed
        self.icon_key = None
        if not self.settings["icon_live"]:
            self.restore_static_icon()
        self.persist()

    def change_startup(self):
        old = self.settings["startup"]
        try:
            set_startup(self.startup_var.get())
        except OSError as exc:
            self.startup_var.set(old)
            messagebox.showerror("Startup change failed", str(exc), parent=self.root)
            return
        self.settings["startup"] = self.startup_var.get()
        self.persist()

    def save(self, quiet=False):
        try:
            w, b = valid_minutes(self.work_var.get()), valid_minutes(self.break_var.get())
        except (ValueError, TypeError, OverflowError):
            messagebox.showerror("Invalid duration", "Enter finite minutes between 0.05 and 1440.", parent=self.root)
            return False
        self.settings.update(work_minutes=w, break_minutes=b)
        saved = self.persist()
        if self.state == "idle":
            self.remaining = w * 60
            self.total = self.remaining
        if saved and not quiet:
            self.notice("Durations saved. Active timer is unchanged." if self.state != "idle" else "Durations saved.")
        return True  # valid in-memory values remain usable if disk save fails

    def preset(self, work, brk):
        self.work_var.set(str(work))
        self.break_var.set(str(brk))
        self.save()

    def notice(self, text):
        self.notice_until = time.monotonic() + 4
        self.status.configure(text=text)

    # ------------------------------------------------------------ timer
    def start_work(self):
        self.phase = "work"
        self.snoozes = 0             # a fresh cycle, also after time away from the keyboard
        self.total = self.settings["work_minutes"] * 60
        self.break_total = self.settings["break_minutes"] * 60
        self.remaining = self.total
        self.deadline = time.monotonic() + self.remaining
        self.last_wall = time.time()
        self.cycle_start = time.monotonic()
        self.warned = self.deferred = self.away = False
        self.state = "work"

    def toggle(self):
        now = time.monotonic()
        if self.state == "idle":
            if not self.save(quiet=True):
                return
            self.start_work()
        elif self.state == "work":
            self.remaining = max(0, self.deadline - now)
            self.state = "paused"
        elif self.state == "paused":
            self.state = self.phase
            self.deadline = now + self.remaining
            self.last_wall = time.time()
            if self.phase == "break":
                self.show_overlay()
        self.notice_until = 0
        self.render()

    def reset(self):
        if self.state != "idle" and not messagebox.askyesno("Reset timer?", "Discard this timer and return to Ready?", parent=self.root):
            return
        self.close_overlay()
        self.go_idle()
        self.notice_until = 0
        self.render()

    def go_idle(self):
        self.state = "idle"
        self.phase = "work"
        self.snoozes = 0
        self.warned = self.deferred = self.away = False
        self.total = self.remaining = self.settings["work_minutes"] * 60

    def handle_commands(self):
        """Run messages sent from the tray / sound threads on the Tk thread."""
        while not self.closing:
            try:
                command = self.commands.get_nowait()
            except queue.Empty:
                break
            if isinstance(command, tuple):
                self.update_result(*command)
            elif command == "show":
                self.show_window()
            elif command == "toggle":
                self.toggle()
            elif command == "bell":
                self.root.bell()
            elif command == "quit":
                # Not from inside tick(): waiting for the answer would stop the timer and look like sleep.
                self.root.after(0, self.quit)

    def follow_system_theme(self):
        """In Auto mode, switch when Windows switches between light and dark."""
        now = time.monotonic()
        if self.settings["theme"] != "system" or now < self.next_theme_check:
            return
        self.next_theme_check = now + 3
        dark = system_prefers_dark()
        if dark != self.system_dark and self.root.grab_current() is None:   # not while a dialog is open
            self.system_dark = dark
            self.rebuild()

    def tick(self):
        if self.closing:
            return
        try:
            self.handle_commands()
            if self.closing:
                return
            self.follow_system_theme()
            if consume_show_request():   # the app was launched again: come to the front
                self.show_window()
            wall, now = time.time(), time.monotonic()
            gap = wall - self.last_wall
            self.last_wall = wall
            if self.state in ("work", "break"):
                if gap > 30:  # computer slept or the app was frozen
                    self.wake_up(gap)
                else:
                    self.refresh_busy(now)
                    self.check_idle(now)
                    self.remaining = max(0, self.deadline - now)
                    if self.remaining <= 0:
                        if self.state == "break":
                            self.finish_break("completed")
                        elif self.busy:
                            self.deferred = True    # wait: the break pops up once the full-screen app ends
                        else:
                            self.begin_break()
                    else:
                        self.check_warning()
            self.render()
            self.follow_updates(now)
        finally:
            if not self.closing:
                self.tick_id = self.root.after(200, self.tick)

    def refresh_busy(self, now):
        """Is a full-screen app or a presentation in front? Asked every 2 seconds."""
        if now < self.next_busy_check:
            return
        self.next_busy_check = now + 2
        was_busy = self.busy
        self.busy = self.settings["respect_fullscreen"] and fullscreen_busy()
        if was_busy and not self.busy:
            self.busy_ended = now

    def check_idle(self, now):
        """Time off the keyboard counts as a break; when the user is back, the cycle starts over."""
        if self.state != "work" or not self.settings["idle_detect"] or self.busy:
            self.away = False   # (watching a full-screen video is not rest)
            return
        if now >= self.next_idle_check:
            self.next_idle_check = now + 1
            idle = idle_seconds()
            if idle is None:
                return
            idle = min(idle, now - self.busy_ended)   # rest starts after the full-screen app, not during it
            if idle >= away_threshold(self.break_total):
                if not self.away:
                    self.away = True
                    if idle <= now - self.cycle_start + 2:   # left during this cycle, not an old absence
                        self.record("natural")
            elif self.away:
                next_step = self.start_over()
                self.notice(f"Welcome back. {next_step}")
                self.show_toast("Welcome back", f"Your time away counted as a break. {next_step}")
                return
        if self.away:
            self.deadline = now + self.total   # hold the timer while away

    def check_warning(self):
        """One gentle heads-up a minute before the break."""
        if (self.state != "work" or self.warned or not 0 < self.remaining <= WARN_SECONDS
                or self.total <= 2 * WARN_SECONDS):
            return
        self.warned = True
        if self.settings["warn_before"] and not self.busy and not self.away:
            self.show_toast("Break in 1 minute", "Finish what you are doing. Your break starts soon.")

    def show_toast(self, title, text, seconds=8, command=None):
        """Small themed note in the corner of the screen. It never takes focus; a click dismisses it
        and runs `command`."""
        self.close_toast()
        c, px = self.c, self.px
        win = self.toast = tk.Toplevel(self.root)
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=c["card"], highlightthickness=1, highlightbackground=c["border"])
        tk.Frame(win, bg=c["accent"], width=px(5)).pack(side="left", fill="y")
        body = tk.Frame(win, bg=c["card"], padx=px(16), pady=px(12), cursor="hand2")
        body.pack(side="left")
        tk.Label(body, text=title, bg=c["card"], fg=c["text"], font=self.look.font(11, True)).pack(anchor="w")
        tk.Label(body, text=text, bg=c["card"], fg=c["muted"], font=self.look.font(10), justify="left",
                 wraplength=px(280)).pack(anchor="w", pady=(px(2), 0))
        for widget in (win, body, *body.winfo_children()):
            widget.bind("<Button-1>", lambda e: (self.close_toast(), command and command()))
        no_activate(win)
        win.update_idletasks()
        left, top, right, bottom = work_area(win)
        win.geometry(f"+{right - win.winfo_reqwidth() - px(16)}+{bottom - win.winfo_reqheight() - px(16)}")
        win.deiconify()
        self.toast_id = self.root.after(int(seconds * 1000), self.close_toast)

    def close_toast(self):
        if self.toast_id:
            self.root.after_cancel(self.toast_id)
            self.toast_id = None
        if self.toast:
            self.toast.destroy()
            self.toast = None

    def update_tray_title(self):
        """Hover text of the tray icon, e.g. 'Smart Break - Next break in 23 min'."""
        if not self.tray:
            return
        text = f"{NAME} — {tooltip_text(self.state, self.remaining, self.deferred)}"
        if text != self.tray_title:
            self.tray_title = text
            try:
                self.tray.title = text
            except Exception:
                pass

    def start_over(self):
        """After a rest: a new cycle, or Ready when Repeat is off. Returns a sentence for the user."""
        if self.repeat_var.get():
            self.start_work()
            return "A fresh focus cycle has started."
        self.go_idle()
        return "Start a focus cycle when ready."

    def wake_up(self, gap):
        """Away at least a full break: that was rest, so start over. Shorter: pause."""
        self.close_overlay()
        if gap >= self.break_total:
            self.notice(f"Welcome back. {self.start_over()}")
        else:
            # keep the last displayed balance
            self.phase = self.state
            self.state = "paused"
            self.show_window()
            self.notice("Interruption detected. Resume when ready.")

    def render(self):
        fraction = min(1, max(0, self.remaining / max(1, self.total)))
        labels = {"idle": "READY", "work": "FOCUS", "paused": "PAUSED", "break": "RECHARGE"}
        self.dial.update_dial(fraction, "warn" if self.state == "paused" else "accent", fmt(self.remaining), labels[self.state])
        self.start_button.configure(text={"idle": "Start focus", "work": "Pause", "paused": "Resume", "break": "On break"}[self.state], state="disabled" if self.state == "break" else "normal")
        if time.monotonic() >= self.notice_until:
            text = {"idle": "Ready when you are.", "paused": "Paused. Resume when ready.", "break": "Look away, stretch and breathe."}.get(self.state)
            if self.state == "work":
                at = datetime.now() + timedelta(seconds=self.remaining)
                text = f"Next break at {at:%H:%M}"
                if self.deferred:
                    text = "Break is waiting until your full-screen app closes."
                elif self.away:
                    text = "Away from the keyboard. This counts as a break."
            self.status.configure(text=text)
        count = completed_today(self.history)
        self.stats.configure(text=f"Today: {count} completed break{'s' if count != 1 else ''}")
        if self.overlay:
            self.break_label.configure(text=fmt(self.remaining))
            self.break_progress.set(100 * fraction)
        self.update_tray_title()
        self.update_live_icon()

    def update_live_icon(self):
        """Tray and taskbar icon: the hourglass runs with the timer (sand left on top, sand gone below)."""
        if not (self.settings["icon_live"] and icons.HAVE_PIL):
            return
        fill, on_break, paused, running = icons.hourglass_state(self.state, self.phase, self.remaining, self.total)
        grain = int(time.monotonic() * 2) % 3 if running and fill > 0.02 else None   # a falling grain, 2 frames a second
        key = (round(fill * 48), on_break, paused, running, grain)
        if key == self.icon_key:
            return
        self.icon_key = key
        frame = dict(fill=round(fill * 48) / 48, on_break=on_break, paused=paused, flow=running,
                     grain=None if grain is None else (.3, .55, .8)[grain])
        if self.tray:
            try:
                self.tray.icon = icons.render(64, **frame)
            except Exception:
                pass
        try:
            if self.root.state() != "withdrawn":   # the taskbar button only exists while the window does
                self.set_window_icon(frame)
        except (tk.TclError, OSError):
            pass

    def set_window_icon(self, frame):
        if SYSTEM == "Windows":
            self._hicons = icons.set_window_icons(self.root.winfo_id(), icons.render(32, **frame),
                                                  icons.render(16, **frame), self._hicons)
        else:
            self._icon_photos = [icons.tk_photo(icons.render(size, **frame), self.root) for size in (16, 32, 48)]
            self.root.iconphoto(False, *self._icon_photos)

    def restore_static_icon(self):
        """Back to the fixed hourglass (Live icon switched off)."""
        try:
            if self.tray:
                from PIL import Image
                self.tray.icon = Image.open(TRAY_ICON)
            if icons.HAVE_PIL:
                self.set_window_icon(dict(fill=.62))   # the same hourglass as the .ico
            elif SYSTEM == "Windows":
                self.root.iconbitmap(str(APP_ICON))
        except Exception:
            pass

    def begin_break(self):
        self.state = self.phase = "break"
        self.deferred = self.away = False
        self.total = self.break_total
        self.remaining = self.total
        self.deadline = time.monotonic() + self.total
        self.show_overlay()
        self.play_sound()

    # ------------------------------------------------------------ updates
    def follow_updates(self, now):
        """Called every tick: look for a new version now and then. Installing is always the user's choice."""
        if self.closing:
            return
        if self.settings["update_check"] and updates.can_install() and now >= self.next_update_check:
            updates.clean_up(sys.executable)
            self.check_for_update()
        if self.update_ready and self.state != "break" and not self.asking_exit:   # a running break ends first
            self.restart_into_update()

    def update_worker(self, job):
        """Run `job` off the Tk thread. It returns a message for update_result."""
        def worker():
            try:
                message = job()
            except updates.UpdateError as exc:
                message = ("failed", str(exc))
            except Exception:
                message = ("failed", "The update did not work. Try the download page.")
            self.commands.put(message)

        self.update_busy = True
        threading.Thread(target=worker, daemon=True).start()

    def check_for_update(self):
        if self.update_busy:
            return
        self.next_update_check = time.monotonic() + UPDATE_EVERY
        self.update_worker(lambda: ("checked", updates.check(VERSION)))
        self.say_update("Looking for a new version\u2026")

    def update_app(self):
        """The Update button: install the new version, or look for one."""
        if self.update_busy or self.update_ready:
            return
        if not self.update:
            self.check_for_update()
        elif not updates.can_install():      # run from source: nothing to replace
            webbrowser.open(updates.PAGE)
        else:
            update = self.update
            self.update_worker(lambda: ("ready", updates.download(update, sys.executable, VERSION) and update))
            self.say_update(f"Downloading version {update.version}\u2026")

    def update_result(self, result, detail):
        self.update_busy = False
        if result == "failed":
            self.next_update_check = time.monotonic() + UPDATE_RETRY
            self.say_update(detail)
        elif result == "ready":
            self.update_ready = True         # the next tick restarts into it
            self.say_update("It will be installed after this break." if self.state == "break" else "Restarting\u2026")
        elif detail is None:
            self.update = None
            self.say_update("You have the latest version.")
        else:
            new = self.update is None or self.update.version != detail.version
            self.update = detail
            self.say_update(f"Version {detail.version} is available.")
            if new and self.settings["update_check"] and self.about is None:
                self.show_toast("Update available", f"Smart Break {detail.version} is out. Click here to see it.",
                                seconds=15, command=self.open_update)

    def update_from_header(self):
        self.show_about()       # it shows how the download is going, or why it failed
        self.update_app()

    def open_update(self):
        self.show_window()
        self.show_about()

    def say_update(self, text):
        """Show the news in the About window, and the Update button in the header once there is something to install."""
        self.update_text = text
        try:
            if self.about is not None:
                self.update_label.configure(text=text)
                self.update_button.configure(text="Update app" if self.update else "Check for updates",
                                             state="disabled" if self.update_busy or self.update_ready else "normal")
            if self.update:
                self.header_update.pack(side="right", padx=(0, self.px(4)))
            else:
                self.header_update.pack_forget()
        except tk.TclError:
            pass

    def restart_into_update(self):
        remaining = max(0, self.deadline - time.monotonic()) if self.state == "work" else self.remaining
        self.restart_args = [f"--resume={self.state}:{self.phase}:{remaining:.1f}:{max(self.total, remaining):.1f}:"
                             f"{self.break_total:.1f}:{self.snoozes}:{self.root.state()}:{VERSION}"]
        self.quit(confirm=False)

    def resume(self, saved):
        """Continue the timer from before the update."""
        self.state, self.phase = saved["state"], saved["phase"]
        self.break_total, self.snoozes = saved["break_total"], saved["snoozes"]
        if self.state != "idle":
            self.remaining, self.total = saved["remaining"], saved["total"]
        self.deadline = time.monotonic() + self.remaining
        self.cycle_start = time.monotonic() - (self.total - self.remaining)   # so time away is still recognised
        self.warned = self.remaining <= WARN_SECONDS
        if saved["window"] == "withdrawn" and not self.tray:
            self.start_window = "iconic"
        updated = saved["version"] != VERSION
        self.notice(f"Smart Break is now version {VERSION}." if updated else "The update could not be installed.")

    # ------------------------------------------------------------ windows
    def place_window(self, win, over_root=False):
        """Center a pop-up on the main window (or the screen), style its title bar, raise it."""
        win.update_idletasks()
        width, height = win.winfo_reqwidth(), win.winfo_reqheight()
        if over_root and self.root.winfo_viewable():
            x = self.root.winfo_rootx() + (self.root.winfo_width() - width) // 2
            y = self.root.winfo_rooty() + (self.root.winfo_height() - height) // 2
        else:
            x = (win.winfo_screenwidth() - width) // 2
            y = (win.winfo_screenheight() - height) // 2
        win.geometry(f"+{max(0, x)}+{max(0, y)}")
        style_title_bar(win, self.c["dark"])
        win.lift()

    def show_overlay(self):
        if self.overlay:
            return
        look, c, px = self.look, self.c, self.px
        ov = self.overlay = tk.Toplevel(self.root)
        ov.title("Time to recharge")
        ov.configure(bg=c["bg"])
        ov.resizable(False, False)
        ov.attributes("-topmost", True)
        # X / Escape do nothing: a break should be snoozed or skipped on purpose.
        ov.protocol("WM_DELETE_WINDOW", lambda: None)
        stage = ui.Stage(ov, look, columns=1, margin=px(16))
        stage.pack(fill="both", expand=True)
        frame = stage.column(0)
        self.label(frame, "Time to recharge", size=25, bold=True).pack(pady=(px(6), px(10)))
        self.label(frame, "Look away from the screen.\nRelax your shoulders and breathe.", muted=True,
                   justify="center").pack()
        self.break_label = tk.Label(frame, text=fmt(self.remaining), bg=c["card"], fg=c["accent"],
                                    font=look.font(50, True, mono=look.style in ("hud", "skeuo")))
        self.break_label.pack(pady=px(14))
        self.break_progress = ui.ProgressBar(frame, look, length=340)
        self.break_progress.pack(fill="x", pady=px(4))
        self.break_progress.set(100 * self.remaining / self.total)
        row = tk.Frame(frame, bg=c["card"])
        row.pack(pady=(px(14), px(4)))
        left = MAX_SNOOZES - self.snoozes
        snooze = self.button(row, f"Snooze {SNOOZE_SECONDS // 60} min ({left} left)" if left else "No snoozes left",
                             self.snooze, state="normal" if left else "disabled")
        snooze.pack(side="left", padx=px(4))
        self.button(row, "Skip break", lambda: self.finish_break("skipped")).pack(side="left", padx=px(4))
        stage.fit()
        self.place_window(ov)

    def close_overlay(self):
        if self.overlay:
            self.overlay.destroy()
            self.overlay = None

    def record(self, event):
        self.history.insert(0, dict(timestamp=datetime.now().isoformat(timespec="seconds"), event=event))
        del self.history[HISTORY_LIMIT:]
        try:
            write_json(HISTORY, self.history)
        except OSError:
            self.notice("Activity could not be saved to disk.")
        self.refresh_history()

    def snooze(self):
        if self.state != "break" or self.snoozes >= MAX_SNOOZES:
            return
        self.snoozes += 1
        self.close_overlay()
        self.record("snoozed")
        self.state = self.phase = "work"
        self.total = self.remaining = SNOOZE_SECONDS
        self.deadline = time.monotonic() + SNOOZE_SECONDS
        self.last_wall = time.time()
        self.cycle_start = time.monotonic()
        self.warned = self.deferred = self.away = False
        # Preserve the planned break duration; snooze is not a fresh work cycle.
        self.render()

    def finish_break(self, event):
        if self.state != "break":
            return
        self.close_overlay()
        self.record(event)
        self.snoozes = 0
        if event == "completed":
            self.play_sound()
        if self.repeat_var.get():
            self.start_work()
        else:
            self.go_idle()
        self.render()

    def history_line(self, entry):
        stamp = datetime.fromisoformat(entry["timestamp"])
        return f"{stamp:%d %b, %H:%M}  —  {EVENT_LABELS[entry['event']]}"

    def refresh_history(self):
        self.recent.configure(text="\n".join(self.history_line(h) for h in self.history[:3]) or "Your first break starts a healthier habit.")
        if self.history_box:
            box = self.history_box
            box.delete(0, "end")
            for h in self.history[:200]:
                box.insert("end", self.history_line(h))
            if not self.history:
                box.insert("end", "No activity yet.")

    def show_history(self):
        if self.history_win:   # one history window; bring it forward
            self.history_win.deiconify()
            self.history_win.lift()
            self.history_win.focus_force()
            return
        look, c, px = self.look, self.c, self.px
        win = self.history_win = tk.Toplevel(self.root)
        win.title("Activity history \u2014 latest 200")
        win.configure(bg=c["bg"])
        win.geometry(f"{px(560)}x{px(460)}")
        stage = ui.Stage(win, look, columns=1, margin=px(16))
        stage.pack(fill="both", expand=True)
        frame = stage.column(0)
        scroll = ttk.Scrollbar(frame)
        scroll.pack(side="right", fill="y")
        box = self.history_box = tk.Listbox(frame, font=look.font(11), relief="flat", bd=0, highlightthickness=0,
                                            bg=c["card"], fg=c["text"], selectbackground=c["accent"],
                                            selectforeground=c["accent_fg"], activestyle="none",
                                            yscrollcommand=scroll.set)
        box.pack(fill="both", expand=True)
        scroll.configure(command=box.yview)
        win.protocol("WM_DELETE_WINDOW", self.close_history)
        win.bind("<Escape>", lambda e: self.close_history())
        self.refresh_history()
        style_title_bar(win, c["dark"])

    def close_history(self):
        if self.history_win:
            self.history_win.destroy()
            self.history_win = self.history_box = None

    def show_about(self):
        if self.about is not None:
            self.about.lift()
            return
        look, c, px = self.look, self.c, self.px
        dlg = tk.Toplevel(self.root)
        dlg.title(f"About {NAME}")
        dlg.configure(bg=c["bg"])
        dlg.resizable(False, False)
        dlg.transient(self.root)
        stage = ui.Stage(dlg, look, columns=1, margin=px(16))
        stage.pack(fill="both", expand=True)
        frame = stage.column(0)
        self.label(frame, NAME, size=18, bold=True).pack(anchor="w")
        self.label(frame, f"Version {VERSION}  \u00b7  Original app by Amanullah", size=10, muted=True).pack(
            anchor="w", pady=(px(2), px(12)))
        keys = tk.Frame(frame, bg=c["card"])
        keys.pack(anchor="w")
        for row, (key, action) in enumerate((("Ctrl+Space", "start / pause"), ("Ctrl+S", "save durations"),
                                             ("Ctrl+H", "history"))):
            self.label(keys, key, size=10, bold=True).grid(row=row, column=0, sticky="w", padx=(0, px(18)))
            self.label(keys, action, size=10).grid(row=row, column=1, sticky="w")
        self.label(frame, "A wellness reminder, not medical advice.", size=9, muted=True).pack(
            anchor="w", pady=(px(12), px(12)))
        ui.Switch(frame, look, "Tell me about new versions", self.update_var, self.preferences,
                  state="normal" if updates.can_install() else "disabled").pack(anchor="w")
        row = tk.Frame(frame, bg=c["card"])
        row.pack(fill="x", pady=(px(2), px(12)))
        self.update_button = self.button(row, "Check for updates", self.update_app, size=10, padx=12, pady=5)
        self.update_button.pack(side="left")
        self.update_label = self.label(row, size=9, muted=True, wraplength=px(210), justify="left", width=32, anchor="w")
        self.update_label.pack(side="left", padx=(px(8), 0))
        self.about = dlg
        dlg.bind("<Destroy>", lambda e: setattr(self, "about", None) if e.widget is dlg else None)
        self.say_update(self.update_text)
        row = tk.Frame(frame, bg=c["card"])
        row.pack(fill="x")
        self.button(row, "Download page", lambda: webbrowser.open(updates.PAGE)).pack(side="left")
        self.button(row, "Developer GitHub", lambda: webbrowser.open("https://github.com/amanullah-rao")).pack(side="left")
        close = self.button(row, "Close", dlg.destroy, "accent")
        close.pack(side="right", padx=(px(8), 0))
        dlg.bind("<Escape>", lambda e: dlg.destroy())
        stage.fit()
        self.place_window(dlg, over_root=True)
        close.focus_set()
        try:
            dlg.grab_set()
        except tk.TclError:
            pass

    def show_styles(self):
        """A small gallery: click a picture to switch the whole app to that style."""
        if self.picker:
            self.picker.lift()
            return
        look, c, px = self.look, self.c, self.px
        win = self.picker = tk.Toplevel(self.root)
        win.title("Choose a style")
        win.configure(bg=c["bg"])
        win.resizable(False, False)
        win.transient(self.root)
        stage = ui.Stage(win, look, columns=1, margin=px(16))
        stage.pack(fill="both", expand=True)
        frame = stage.column(0)
        self.label(frame, "Choose a style", size=18, bold=True).pack(anchor="w")
        self.label(frame, "It applies right away, in light and in dark.", size=10, muted=True).pack(
            anchor="w", pady=(px(2), px(10)))
        grid = tk.Frame(frame, bg=c["card"])
        grid.pack()
        tile_w, tile_h = px(236), px(142)
        mode = "dark" if look.dark else "light"
        self._tile_images = []
        for index, key in enumerate(ui.STYLES):
            cell = tk.Frame(grid, bg=c["card"], padx=px(6), pady=px(6))
            cell.grid(row=index // 3, column=index % 3, sticky="n")
            tile = tk.Canvas(cell, width=tile_w, height=tile_h, bg=c["card"], bd=0, cursor="hand2",
                             highlightthickness=px(2), highlightbackground=c["accent"] if key == look.style else c["card"],
                             highlightcolor=c["accent"])
            tile.pack()
            image = ui.preview_photo(key, mode, tile_w - 2 * px(2), tile_h - 2 * px(2), tile)
            self._tile_images.append(image)
            tile.create_image(px(2), px(2), anchor="nw", image=image)
            name = self.label(cell, ui.STYLES[key] + ("  \u2713" if key == look.style else ""), size=11, bold=True)
            name.pack(anchor="w", pady=(px(4), 0))
            blurb = self.label(cell, ui.STYLE_BLURBS[key], size=9, muted=True, wraplength=tile_w, justify="left")
            blurb.pack(anchor="w")
            for widget in (tile, name, blurb):
                widget.bind("<Button-1>", lambda e, k=key: self.set_style(k))
        row = tk.Frame(frame, bg=c["card"])
        row.pack(fill="x", pady=(px(10), 0))
        self.button(row, "Close", self.close_picker, "accent").pack(side="right")
        win.protocol("WM_DELETE_WINDOW", self.close_picker)
        win.bind("<Escape>", lambda e: self.close_picker())
        stage.fit()
        self.place_window(win, over_root=True)

    def close_picker(self):
        if self.picker:
            self.picker.destroy()
            self.picker = None

    def play_sound(self):
        sound = self.sound_var.get()
        if sound == "off" or not self.sound_busy.acquire(blocking=False):
            return

        def worker():
            try:
                if SYSTEM == "Windows":
                    import winsound
                    winsound.Beep(880 if sound == "chime" else 1000, 220)
                    if sound == "chime":
                        winsound.Beep(1175, 260)
                elif SYSTEM == "Darwin":
                    subprocess.run(
                        ["afplay", "/System/Library/Sounds/" + ("Glass.aiff" if sound == "chime" else "Ping.aiff")],
                        check=True, timeout=6, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                else:
                    filename = "complete.oga" if sound == "chime" else "bell.oga"
                    subprocess.run(
                        ["paplay", "/usr/share/sounds/freedesktop/stereo/" + filename],
                        check=True, timeout=6, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except Exception:
                self.commands.put("bell")
            finally:
                self.sound_busy.release()

        threading.Thread(target=worker, daemon=True).start()

    def setup_tray(self):
        try:
            import pystray
            from PIL import Image, ImageDraw
            try:
                image = Image.open(TRAY_ICON)
            except OSError:   # fallback: simple drawn clock
                image = Image.new("RGB", (64, 64), ui.PALETTES[("saas", "light")]["header"])
                draw = ImageDraw.Draw(image)
                draw.ellipse((9, 9, 55, 55), outline=ui.PALETTES[("saas", "light")]["accent"], width=6)
                draw.line((32, 18, 32, 33, 43, 39), fill="white", width=4)

            def make_action(name):
                def action(icon, item):
                    self.commands.put(name)   # handled safely on the Tk thread
                return action

            menu = pystray.Menu(
                pystray.MenuItem("Show Smart Break", make_action("show"), default=True),
                pystray.MenuItem("Start / Pause / Resume", make_action("toggle")),
                pystray.MenuItem("Exit", make_action("quit")),
            )
            self.tray = pystray.Icon("smart_break", image, NAME, menu)

            def tray_loop():
                try:
                    self.tray.run()
                except Exception:
                    pass

            self.tray_thread = threading.Thread(target=tray_loop, daemon=True)
            self.tray_thread.start()
        except Exception as exc:
            self.tray_error = f"{type(exc).__name__}: {exc}"
            if self.tray:
                try:
                    self.tray.stop()
                except Exception:
                    pass
            self.tray = None
            self.tray_thread = None

    def show_window(self):
        if self.closing:
            return
        try:
            self.icon_key = None   # redraw the taskbar icon for the window that is coming back
            self.root.deiconify()
            self.root.state("normal")
            self.root.lift()
            self.root.attributes("-topmost", True)   # Windows may refuse focus; topmost still gets us seen
            self.root.after(300, lambda: None if self.closing else self.root.attributes("-topmost", False))
            self.root.focus_force()
        except Exception:
            pass

    def autostart(self):
        self.toggle()
        if self.tray and self.settings["close_action"] == "tray":
            self.root.withdraw()
        else:
            self.root.iconify()

    # ------------------------------------------------------------ closing
    def ask_close_action(self):
        """Popup shown when the user closes the window. Returns (choice, remember)."""
        result = {"choice": None, "remember": False}
        look, c, px = self.look, self.c, self.px
        dlg = tk.Toplevel(self.root)
        dlg.title("Close Smart Break?")
        dlg.configure(bg=c["bg"])
        dlg.resizable(False, False)
        dlg.transient(self.root)
        remember = tk.BooleanVar(value=False)

        def choose(choice):
            result["choice"] = choice
            result["remember"] = remember.get()
            dlg.destroy()

        stage = ui.Stage(dlg, look, columns=1, margin=px(16))
        stage.pack(fill="both", expand=True)
        frame = stage.column(0)
        self.label(frame, "Close Smart Break?", size=16, bold=True).pack(anchor="w")
        self.label(frame, "Hide it to the system tray so your reminders\nkeep running, or exit the program completely.",
                   size=10, muted=True, justify="left").pack(anchor="w", pady=(px(6), px(12)))
        self.button(frame, "Hide to system tray", lambda: choose("tray"), "accent",
                    state="normal" if self.tray else "disabled").pack(fill="x")
        if not self.tray:
            self.label(frame, "System tray is not available in this install.", size=9, muted=True).pack(anchor="w")
        self.button(frame, "Exit completely", lambda: choose("exit")).pack(fill="x")
        self.button(frame, "Cancel", lambda: choose(None)).pack(fill="x")
        ui.Switch(frame, look, "Remember my choice", remember).pack(anchor="w", pady=(px(8), 0))

        dlg.protocol("WM_DELETE_WINDOW", lambda: choose(None))
        dlg.bind("<Escape>", lambda e: choose(None))
        stage.fit()
        self.place_window(dlg, over_root=True)
        dlg.focus_force()
        try:
            dlg.grab_set()
        except tk.TclError:
            pass
        self.root.wait_window(dlg)
        return result["choice"], result["remember"]

    def close_window(self):
        """Called when the user clicks the window's X button."""
        action = self.settings.get("close_action", "ask")
        if action == "tray" and not self.tray:
            action = "ask"          # tray not available, so ask instead
        if action == "ask":
            choice, remember = self.ask_close_action()
            if self.closing or choice is None:
                return              # cancelled
            if remember:
                self.settings["close_action"] = choice
                self.close_var.set(CLOSE_LABELS[choice])
                self.persist()
        else:
            choice = action

        if choice == "tray":
            self.root.withdraw()
        else:
            # No second question if the user just clicked "Exit completely".
            self.quit(confirm=(action == "exit"))

    def quit(self, confirm=True):
        if self.closing or self.asking_exit:
            return
        if confirm and self.state != "idle":
            self.show_window()   # make sure the question is visible even if hidden to tray
            self.asking_exit = True
            try:
                if not messagebox.askyesno("Exit Smart Break?", "The current timer will stop. Exit?", parent=self.root):
                    return
            finally:
                self.asking_exit = False
        self.closing = True
        if self.tick_id:
            self.root.after_cancel(self.tick_id)
        self.close_overlay()
        self.close_toast()
        self.close_picker()
        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass
            self.tray = None
        self.tray_thread = None
        self.root.destroy()


def main():
    windows_setup()
    lock = InstanceLock()
    app = None
    root = tk.Tk()
    root.withdraw()
    try:
        if not lock.acquire():
            # Already running: bring that window to the front instead of showing an error.
            # (A silent autostart launch just exits.)
            if "--autostart" not in sys.argv and not signal_running_instance():
                messagebox.showinfo(NAME, "Smart Break is already running but not responding. "
                                          "Check its window or system tray.", parent=root)
            root.destroy()
            return
        try:
            SHOW_FLAG.unlink(missing_ok=True)   # forget a request left over from an earlier run
        except OSError:
            pass
        if updates.can_install():
            updates.clean_up(sys.executable)
            updates.sync_installed_version(sys.executable, VERSION)
        app = App(root)
        if app.start_window == "iconic":
            root.iconify()
        elif app.start_window != "withdrawn":
            root.deiconify()
        style_title_bar(root, app.c["dark"])
        root.mainloop()
    finally:
        lock.close()
    if app and app.restart_args:     # the user chose Update; everything else has stopped by now
        updates.install(app.update, sys.executable)
        updates.launch(sys.executable, app.restart_args)   # also when the swap failed: the old program is still there


if __name__ == "__main__":
    main()
