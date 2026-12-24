"""Updates for the Smart Break .exe, taken from the project's GitHub Releases (Python 3.9+).

A release counts as an update when its tag (v1.3.0) is newer than the running version and it has a SmartBreak.exe
file. The file is downloaded next to the running .exe and must match the SHA-256 that GitHub lists for it.
Windows lets a running .exe be renamed but not overwritten, so installing means: SmartBreak.exe -> .old, .new -> .exe.
"""
import hashlib
import json
import os
import re
import subprocess
import sys
import urllib.request
from collections import namedtuple
from pathlib import Path

REPO = "amanullah-rao/smart-break-reminder"
API = f"https://api.github.com/repos/{REPO}/releases/latest"     # never a draft or a pre-release
PAGE = f"https://github.com/{REPO}/releases/latest"
DOWNLOADS = f"https://github.com/{REPO}/releases/download/"
ASSET = "SmartBreak.exe"
MAX_BYTES = 300_000_000
UNINSTALL_KEY = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B1F3C52-5E0A-4D2B-9B8E-3A6C1D4F8E27}_is1"

Update = namedtuple("Update", "version url size sha256")


class UpdateError(Exception):
    pass


def can_install():
    """Only the packaged Windows .exe can replace itself; from source, use git."""
    return sys.platform == "win32" and bool(getattr(sys, "frozen", False))


def parse_version(text):
    """'v1.2.0' -> (1, 2, 0), or None when it is not a plain version number."""
    match = re.fullmatch(r"v?(\d+)\.(\d+)(?:\.(\d+))?", str(text).strip())
    return tuple(int(part or 0) for part in match.groups()) if match else None


def _open(url, version):
    request = urllib.request.Request(url, headers={"User-Agent": f"SmartBreak/{version}"})
    return urllib.request.urlopen(request, timeout=20)


def pick_update(release, current):
    """The Update in GitHub's release data, or None when there is nothing newer to install."""
    try:
        new, now = parse_version(release["tag_name"]), parse_version(current)
        if not new or not now or new <= now:
            return None
        for asset in release["assets"]:
            digest = re.fullmatch(r"sha256:([0-9a-f]{64})", str(asset.get("digest")).lower())
            if (asset["name"] == ASSET and digest and asset["browser_download_url"].startswith(DOWNLOADS)
                    and 0 < asset["size"] <= MAX_BYTES):
                return Update(".".join(map(str, new)), asset["browser_download_url"], asset["size"], digest.group(1))
    except (KeyError, TypeError, AttributeError) as exc:
        raise UpdateError("GitHub sent an unexpected answer.") from exc
    return None


def check(current):
    try:
        with _open(API, current) as response:
            release = json.loads(response.read(5_000_000))
    except (OSError, ValueError) as exc:
        raise UpdateError("Could not reach GitHub.") from exc
    return pick_update(release, current)


def beside(exe, suffix):
    exe = Path(exe)
    return exe.with_name(exe.name + suffix)


def file_matches(path, update):
    try:
        if path.stat().st_size != update.size:
            return False
        digest = hashlib.sha256()
        with path.open("rb") as f:
            for block in iter(lambda: f.read(1 << 20), b""):
                digest.update(block)
        return digest.hexdigest() == update.sha256
    except OSError:
        return False


def download(update, exe, current):
    """Put the checked new program next to `exe` as .new. A finished earlier download is used again."""
    ready, part = beside(exe, ".new"), beside(exe, ".part")
    if file_matches(ready, update):
        return ready
    try:
        with _open(update.url, current) as response, part.open("wb") as f:
            left = update.size
            while left >= 0:
                block = response.read(1 << 18)
                if not block:
                    break
                left -= len(block)
                f.write(block)
        if not file_matches(part, update):
            raise UpdateError("The download was damaged and has been deleted.")
        os.replace(part, ready)
        return ready
    except OSError as exc:
        raise UpdateError("The update could not be downloaded.") from exc
    finally:
        remove(part)


def install(update, exe):
    """Swap the new program in. True on success; on any failure the old program stays in place.

    Call this last, right before the process ends: a packaged app loads modules from its own .exe file."""
    exe, ready, old = Path(exe), beside(exe, ".new"), beside(exe, ".old")
    if not file_matches(ready, update):
        remove(ready)
        return False
    try:
        os.replace(exe, old)
    except OSError:
        return False
    try:
        os.replace(ready, exe)
        return True
    except OSError:
        os.replace(old, exe)
        return False


def launch(exe, args):
    """Start the program again as a fresh process (not as a part of this packaged one)."""
    env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
    subprocess.Popen([str(exe), *args], env=env, cwd=str(Path(exe).parent), close_fds=True)


def remove(path):
    try:
        path.unlink()
    except OSError:
        pass


def clean_up(exe):
    """Delete the previous version. It can still be closing, so this is tried again later."""
    remove(beside(exe, ".old"))


def sync_installed_version(exe, version):
    """Show the right version in Windows' list of apps when the installed copy updated itself."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0,
                            winreg.KEY_QUERY_VALUE | winreg.KEY_SET_VALUE) as key:
            folder = winreg.QueryValueEx(key, "InstallLocation")[0]
            if (os.path.normcase(os.path.normpath(folder)) == os.path.normcase(str(Path(exe).parent))
                    and winreg.QueryValueEx(key, "DisplayVersion")[0] != version):
                winreg.SetValueEx(key, "DisplayVersion", 0, winreg.REG_SZ, version)
                winreg.SetValueEx(key, "DisplayName", 0, winreg.REG_SZ, f"Smart Break version {version}")
    except OSError:
        pass    # portable copy
