import hashlib
import io
import queue
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import Break_Reminder as br  # noqa: E402
import smart_break_update as up  # noqa: E402

NEW = b"new program" * 1000
UPDATE = up.Update("9.0.0", up.DOWNLOADS + "v9.0.0/SmartBreak.exe", len(NEW), hashlib.sha256(NEW).hexdigest())


def release(tag="v9.0.0", **changes):
    asset = dict(name="SmartBreak.exe", browser_download_url=UPDATE.url, size=UPDATE.size, digest="sha256:" + UPDATE.sha256)
    asset.update(changes)
    return dict(tag_name=tag, assets=[dict(name="Other.exe"), asset])


class VersionTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(up.parse_version("v1.2.0"), (1, 2, 0))
        self.assertEqual(up.parse_version("1.10"), (1, 10, 0))
        for bad in ("", "latest", "v1", "1.2.0-beta", None):
            self.assertIsNone(up.parse_version(bad))

    def test_app_and_installer_versions_agree(self):
        text = (Path(br.__file__).parent / "installer" / "SmartBreak.iss").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'#define MyAppVersion "(.+)"', text).group(1), br.VERSION)
        self.assertIn(up.UNINSTALL_KEY.split("\\")[-1][1:-4], text)      # the same AppId


class PickTest(unittest.TestCase):
    def test_newer_release(self):
        self.assertEqual(up.pick_update(release(), "1.2.0"), UPDATE)

    def test_same_or_older_release(self):
        self.assertIsNone(up.pick_update(release("v1.2.0"), "1.2.0"))
        self.assertIsNone(up.pick_update(release("v1.9.0"), "1.10.0"))

    def test_unsafe_files_are_refused(self):
        for changes in (dict(digest=None), dict(digest="md5:1"), dict(name="BreakReminder.exe"), dict(size=0),
                        dict(browser_download_url="https://example.com/SmartBreak.exe")):
            with self.subTest(changes=changes):
                self.assertIsNone(up.pick_update(release(**changes), "1.2.0"))

    def test_garbage(self):
        for data in ([], {}, {"message": "rate limit"}, {"tag_name": "v9.0.0", "assets": None}):
            with self.subTest(data=data), self.assertRaises(up.UpdateError):
                up.pick_update(data, "1.2.0")

    def test_offline(self):
        with mock.patch.object(up, "_open", side_effect=OSError), self.assertRaises(up.UpdateError):
            up.check("1.2.0")


class FilesTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.exe = self.folder / "SmartBreak.exe"
        self.exe.write_bytes(b"old program")

    def names(self):
        return sorted(p.name for p in self.folder.iterdir())

    def fetch(self, data):
        with mock.patch.object(up, "_open", return_value=io.BytesIO(data)) as opened:
            up.download(UPDATE, self.exe, "1.2.0")
        return opened

    def test_download_install_and_clean_up(self):
        self.fetch(NEW)
        self.assertEqual(self.exe.read_bytes(), b"old program")
        self.assertTrue(up.install(UPDATE, self.exe))
        self.assertEqual(self.exe.read_bytes(), NEW)
        self.assertEqual(self.names(), ["SmartBreak.exe", "SmartBreak.exe.old"])
        up.clean_up(self.exe)
        self.assertEqual(self.names(), ["SmartBreak.exe"])

    def test_finished_download_is_used_again(self):
        self.fetch(NEW)
        self.fetch(b"").assert_not_called()

    def test_wrong_file_is_never_kept(self):
        for data in (b"", NEW[:-1], NEW + b"x", b"x" * len(NEW)):
            with self.subTest(size=len(data)), self.assertRaises(up.UpdateError):
                self.fetch(data)
            self.assertEqual(self.names(), ["SmartBreak.exe"])

    def test_file_changed_after_the_download_is_not_installed(self):
        self.fetch(NEW)
        up.beside(self.exe, ".new").write_bytes(b"x" * len(NEW))
        self.assertFalse(up.install(UPDATE, self.exe))
        self.assertEqual(self.exe.read_bytes(), b"old program")

    def test_failed_swap_puts_the_old_program_back(self):
        self.fetch(NEW)
        real, calls = up.os.replace, []

        def replace(a, b):
            calls.append(a)
            if len(calls) == 2:
                raise OSError
            real(a, b)
        with mock.patch.object(up.os, "replace", replace):
            self.assertFalse(up.install(UPDATE, self.exe))
        self.assertEqual(self.exe.read_bytes(), b"old program")


class ResumeTest(unittest.TestCase):
    def test_round_trip(self):
        app = update_app()
        app.state, app.phase, app.remaining, app.total, app.snoozes = "paused", "work", 754.2, 3600, 1
        app.root.state.return_value = "withdrawn"
        app.restart_into_update()
        app.quit.assert_called_once_with(confirm=False)
        self.assertEqual(br.parse_resume(app.restart_args), dict(
            state="paused", phase="work", remaining=754.2, total=3600, break_total=300, snoozes=1, window="withdrawn", version=br.VERSION))

    def test_bad_values_are_ignored(self):
        self.assertIsNone(br.parse_resume(["--autostart"]))
        for text in ("", "work", "work:work:nan:3600:300:0:normal:1.2.0", "work:work:99:50:300:0:normal:1.2.0",
                     "break:break:9:50:300:0:normal:1.2.0", "work:work:9:50:300:7:normal:1.2.0"):
            self.assertIsNone(br.parse_resume(["--resume=" + text]), text)

    def test_timer_continues(self):
        app = update_app()
        app.tray = None
        app.resume(dict(state="work", phase="work", remaining=600, total=3600, break_total=300, snoozes=2, window="withdrawn",
                        version="0.1.0"))
        self.assertAlmostEqual(app.deadline - time.monotonic(), 600, delta=1)
        self.assertEqual((app.state, app.snoozes, app.warned), ("work", 2, False))
        self.assertEqual(app.start_window, "iconic")        # no tray: never leave the app invisible


def update_app():
    """An App that knows about a new version, without a window."""
    app = br.App.__new__(br.App)
    app.settings = dict(br.DEFAULTS)
    app.root, app.commands = mock.Mock(), queue.Queue()
    app.closing = app.asking_exit = app.update_busy = app.update_ready = False
    app.picker = app.about = app.restart_args = app.tick_id = app.tray = None
    app.next_update_check, app.scale, app.header_update = float("inf"), 1.0, mock.Mock()
    app.update = UPDATE
    for name in ("quit", "notice", "show_toast", "close_overlay", "close_toast", "update_worker"):
        setattr(app, name, mock.Mock())
    app.start_work()
    return app


class UpdateButtonTest(unittest.TestCase):
    def tick(self, app):
        app.restart_into_update = mock.Mock()
        app.follow_updates(time.monotonic())
        return app.restart_into_update.called

    def test_a_new_version_is_only_announced(self):
        app = update_app()
        app.update = None
        app.update_result("checked", UPDATE)
        app.update_result("checked", UPDATE)                # twice a day, but told once
        app.show_toast.assert_called_once()
        app.update_worker.assert_not_called()               # nothing is downloaded
        self.assertFalse(self.tick(app))                    # and nothing is installed
        app.header_update.pack.assert_called()

    def test_plain_exit_installs_nothing(self):
        app = update_app()
        br.App.quit(app, confirm=False)
        self.assertIsNone(app.restart_args)

    def test_button_downloads_then_restarts(self):
        app = update_app()
        with mock.patch.object(up, "can_install", return_value=True):
            app.update_app()
        app.update_worker.assert_called_once()
        app.update_result("ready", UPDATE)
        self.assertTrue(self.tick(app))

    def test_a_running_break_ends_first(self):
        app = update_app()
        app.state = "break"
        app.update_result("ready", UPDATE)
        self.assertFalse(self.tick(app))
        app.state = "work"
        self.assertTrue(self.tick(app))

    def test_failure_is_shown_and_retried_later(self):
        app = update_app()
        app.update_result("failed", "Could not reach GitHub.")
        self.assertEqual(app.update_text, "Could not reach GitHub.")
        self.assertLess(app.next_update_check, time.monotonic() + br.UPDATE_RETRY + 1)
        self.assertFalse(self.tick(app))

    def test_from_source_the_button_opens_the_page(self):
        app = update_app()
        with mock.patch.object(br.webbrowser, "open") as opened:
            app.update_app()
        opened.assert_called_once_with(up.PAGE)
        app.update_worker.assert_not_called()

    def test_checks_can_be_switched_off(self):
        app = update_app()
        app.next_update_check = 0
        app.check_for_update = mock.Mock()
        with mock.patch.object(up, "can_install", return_value=True), mock.patch.object(up, "clean_up"):
            app.settings["update_check"] = False
            app.follow_updates(1)
            app.check_for_update.assert_not_called()
            app.settings["update_check"] = True
            app.follow_updates(1)
            app.check_for_update.assert_called_once()


if __name__ == "__main__":
    unittest.main()
