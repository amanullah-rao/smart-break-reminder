import json
import queue
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import Break_Reminder as br  # noqa: E402


class ValidMinutesTest(unittest.TestCase):
    def test_accepts_range(self):
        self.assertEqual(br.valid_minutes("25"), 25)
        self.assertEqual(br.valid_minutes(0.05), 0.05)
        self.assertEqual(br.valid_minutes(1440), 1440)

    def test_rejects_bad_values(self):
        for value in ("0", "0.01", "1441", "-5", "nan", "inf", "abc", ""):
            with self.subTest(value=value), self.assertRaises(ValueError):
                br.valid_minutes(value)


class FmtTest(unittest.TestCase):
    def test_format(self):
        self.assertEqual(br.fmt(0), "00:00")
        self.assertEqual(br.fmt(59.2), "01:00")   # rounds up so 00:00 means done
        self.assertEqual(br.fmt(3600), "60:00")
        self.assertEqual(br.fmt(-3), "00:00")


class FileTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = Path(self.dir.name) / "data.json"

    def test_write_json_round_trip(self):
        br.write_json(self.path, {"a": 1})
        self.assertEqual(br.read_json(self.path, None), {"a": 1})
        self.assertFalse(self.path.with_suffix(".json.tmp").exists())

    def test_read_json_default_on_garbage(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(br.read_json(self.path, []), [])

    def test_load_settings_validates(self):
        self.path.write_text(json.dumps({"work_minutes": 50, "break_minutes": "nan", "repeat": "yes",
                                         "sound": "beep", "close_action": "bogus", "close_to_tray": True}),
                             encoding="utf-8")
        with mock.patch.object(br, "CONFIG", self.path):
            settings = br.load_settings()
        self.assertEqual(settings["work_minutes"], 50)
        self.assertEqual(settings["break_minutes"], br.DEFAULTS["break_minutes"])
        self.assertIs(settings["repeat"], True)
        self.assertEqual(settings["sound"], "beep")
        self.assertEqual(settings["close_action"], "tray")

    def test_load_history_migrates_and_filters(self):
        self.path.write_text(json.dumps([
            {"timestamp": "2026-10-22T09:00:00", "event": "completed"},
            "21-10-2026 18:30 - Break skipped",
            {"timestamp": "bad", "event": "completed"},
            {"timestamp": "2026-10-20T09:00:00", "event": "unknown"},
            42,
        ]), encoding="utf-8")
        with mock.patch.object(br, "HISTORY", self.path):
            history = br.load_history()
        self.assertEqual(history, [
            {"timestamp": "2026-10-22T09:00:00", "event": "completed"},
            {"timestamp": "2026-10-21T18:30:00", "event": "skipped"},
        ])

    def test_load_history_is_trimmed(self):
        entries = [{"timestamp": "2026-10-22T09:00:00", "event": "completed"}] * (br.HISTORY_LIMIT + 50)
        self.path.write_text(json.dumps(entries), encoding="utf-8")
        with mock.patch.object(br, "HISTORY", self.path):
            self.assertEqual(len(br.load_history()), br.HISTORY_LIMIT)


class ThemeTest(unittest.TestCase):
    def test_resolve_theme(self):
        self.assertEqual(br.resolve_theme("light", True), "light")
        self.assertEqual(br.resolve_theme("dark", False), "dark")
        self.assertEqual(br.resolve_theme("system", True), "dark")
        self.assertEqual(br.resolve_theme("system", False), "light")

    def test_load_settings_theme(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            with mock.patch.object(br, "CONFIG", path):
                self.assertEqual(br.load_settings()["theme"], "system")   # default
                path.write_text(json.dumps({"theme": "dark"}), encoding="utf-8")
                self.assertEqual(br.load_settings()["theme"], "dark")
                path.write_text(json.dumps({"theme": "purple"}), encoding="utf-8")
                self.assertEqual(br.load_settings()["theme"], "system")

    def test_style_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            with mock.patch.object(br, "CONFIG", path):
                self.assertEqual(br.load_settings()["style"], "saas")      # default
                path.write_text(json.dumps({"style": "hud"}), encoding="utf-8")
                self.assertEqual(br.load_settings()["style"], "hud")
                path.write_text(json.dumps({"style": "retro"}), encoding="utf-8")
                self.assertEqual(br.load_settings()["style"], "saas")


class CompletedTodayTest(unittest.TestCase):
    def test_counts_only_completed_today(self):
        history = [
            {"timestamp": "2026-10-22T10:00:00", "event": "completed"},
            {"timestamp": "2026-10-22T09:00:00", "event": "skipped"},
            {"timestamp": "2026-10-22T08:00:00", "event": "completed"},
            {"timestamp": "2026-10-21T08:00:00", "event": "completed"},
        ]
        self.assertEqual(br.completed_today(history, "2026-10-22"), 2)
        self.assertEqual(br.completed_today([], "2026-10-22"), 0)


class NaturalBreakTest(unittest.TestCase):
    def test_counts_as_a_break_today(self):
        history = [{"timestamp": "2026-10-22T10:00:00", "event": "natural"},
                   {"timestamp": "2026-10-22T09:00:00", "event": "snoozed"}]
        self.assertEqual(br.completed_today(history, "2026-10-22"), 1)

    def test_every_event_has_a_label(self):
        self.assertEqual(set(br.EVENT_LABELS), {"completed", "skipped", "snoozed", "natural"})

    def test_history_file_keeps_natural_events(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "h.json"
            path.write_text(json.dumps([{"timestamp": "2026-10-22T10:00:00", "event": "natural"}]), encoding="utf-8")
            with mock.patch.object(br, "HISTORY", path):
                self.assertEqual(br.load_history()[0]["event"], "natural")


class SmartSettingsTest(unittest.TestCase):
    def load(self, saved):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            path.write_text(json.dumps(saved), encoding="utf-8")
            with mock.patch.object(br, "CONFIG", path):
                return br.load_settings()

    def test_default_on(self):
        settings = self.load({})
        for key in ("idle_detect", "warn_before", "respect_fullscreen"):
            self.assertIs(settings[key], True)

    def test_saved_values_and_garbage(self):
        settings = self.load({"idle_detect": False, "warn_before": "no", "respect_fullscreen": False})
        self.assertIs(settings["idle_detect"], False)
        self.assertIs(settings["warn_before"], True)      # not a bool: ignored
        self.assertIs(settings["respect_fullscreen"], False)


class TrayTextTest(unittest.TestCase):
    def test_tooltip(self):
        self.assertEqual(br.tooltip_text("idle", 3600), "Ready")
        self.assertEqual(br.tooltip_text("work", 23 * 60), "Next break in 23 min")
        self.assertEqual(br.tooltip_text("work", 22 * 60 + 1), "Next break in 23 min")   # rounds up
        self.assertEqual(br.tooltip_text("work", 45), "Next break in under 1 min")
        self.assertEqual(br.tooltip_text("work", 0, deferred=True), "Break waiting for your full-screen app")
        self.assertEqual(br.tooltip_text("break", 125), "On break, 02:05 left")
        self.assertEqual(br.tooltip_text("paused", 600), "Paused, 10:00 left")


class AwayThresholdTest(unittest.TestCase):
    def test_threshold(self):
        self.assertEqual(br.away_threshold(300), 300)    # a 5 minute break needs 5 minutes away
        self.assertEqual(br.away_threshold(3), 60)       # tiny test breaks never trigger on 3 seconds


def timer_app(repeat=True):
    """An App with only its timer logic: no window, no tray, nothing written to disk."""
    app = br.App.__new__(br.App)
    app.settings = dict(br.DEFAULTS)
    app.repeat_var = mock.Mock(**{"get.return_value": repeat})
    app.root, app.commands = mock.Mock(), queue.Queue()
    app.closing = app.busy = app.asking_exit = False
    app.overlay = app.update = None
    app.update_ready = False
    app.next_update_check = float("inf")
    app.next_idle_check = app.next_busy_check = 0
    app.busy_ended = float("-inf")
    for name in ("record", "notice", "show_toast", "show_window", "show_overlay", "play_sound", "render",
                 "follow_system_theme"):
        setattr(app, name, mock.Mock())
    app.start_work()
    return app


class AwayTest(unittest.TestCase):
    def leave_and_return(self, app):
        now = time.monotonic()
        app.cycle_start = now - 1000
        with mock.patch.object(br, "idle_seconds", return_value=app.break_total + 1):
            app.check_idle(now)
        self.assertTrue(app.away)
        app.record.assert_called_once_with("natural")
        with mock.patch.object(br, "idle_seconds", return_value=0):
            app.check_idle(now + 2)
        self.assertFalse(app.away)

    def test_natural_break_restores_the_snoozes(self):
        app = timer_app()
        app.snoozes = br.MAX_SNOOZES
        self.leave_and_return(app)
        self.assertEqual((app.state, app.snoozes), ("work", 0))

    def test_repeat_off_waits_for_the_user(self):
        app = timer_app(repeat=False)
        self.leave_and_return(app)
        self.assertEqual(app.state, "idle")

    def test_watching_full_screen_is_not_rest(self):
        """A break held back by a video appears when the video ends, even with no hand on the keyboard."""
        app = timer_app()
        now = time.monotonic()
        app.busy, app.deferred = True, True
        app.cycle_start, app.deadline = now - 4000, now - 5
        with mock.patch.object(br, "idle_seconds", return_value=1200), \
                mock.patch.object(br, "fullscreen_busy", return_value=False), \
                mock.patch.object(br, "consume_show_request", return_value=False):
            app.tick()
        self.assertEqual(app.state, "break")
        app.record.assert_not_called()

    def test_resting_after_full_screen_still_counts(self):
        app = timer_app()
        now = time.monotonic()
        app.cycle_start = now - 4000
        app.busy = True
        with mock.patch.object(br, "fullscreen_busy", return_value=False):
            app.refresh_busy(now)
        with mock.patch.object(br, "idle_seconds", return_value=5000):
            app.check_idle(now + app.break_total - 5)
            self.assertFalse(app.away)
            app.check_idle(now + app.break_total + 5)
            self.assertTrue(app.away)


class TrayExitTest(unittest.TestCase):
    def test_a_slow_answer_is_not_mistaken_for_sleep(self):
        app = timer_app()
        clock = [time.time()]
        app.last_wall = clock[0]
        app.quit = mock.Mock(side_effect=lambda: clock.__setitem__(0, clock[0] + 400))   # box open for 400 s, then No
        app.commands.put("quit")
        app.wake_up = mock.Mock()
        with mock.patch.object(br.time, "time", lambda: clock[0]), \
                mock.patch.object(br, "consume_show_request", return_value=False):
            app.tick()
        app.wake_up.assert_not_called()
        self.assertIn(mock.call(0, app.quit), app.root.after.call_args_list)     # asked outside the tick

    def test_only_one_exit_question_at_a_time(self):
        app = timer_app()

        def answer_no(*args, **kwargs):
            app.quit()                       # tray > Exit again while the first box is open
            return False
        with mock.patch.object(br.messagebox, "askyesno", side_effect=answer_no) as ask:
            app.quit()
            self.assertEqual(ask.call_count, 1)
            app.quit()                       # after No it can be asked again
            self.assertEqual(ask.call_count, 2)
        self.assertFalse(app.closing)


class StartupEntryTest(unittest.TestCase):
    def sync(self, value):
        with mock.patch.object(br, "SYSTEM", "Windows"), mock.patch.object(br, "startup_entry", return_value=value), \
                mock.patch.object(br, "set_startup") as write:
            return br.sync_startup(), write

    def test_no_entry(self):
        enabled, write = self.sync(None)
        self.assertFalse(enabled)
        write.assert_not_called()

    def test_entry_of_a_moved_copy_is_repaired(self):
        enabled, write = self.sync('"C:\\no such folder\\SmartBreak.exe" --autostart')
        self.assertTrue(enabled)
        write.assert_called_once_with(True)

    def test_entry_of_another_working_copy_is_kept(self):
        for value in (br.startup_command(), br.subprocess.list2cmdline([sys.executable, "--autostart"])):
            enabled, write = self.sync(value)
            self.assertTrue(enabled)
            write.assert_not_called()

    def test_failed_repair_does_not_stop_the_app(self):
        with mock.patch.object(br, "startup_entry", return_value="C:\\gone.exe --autostart"), \
                mock.patch.object(br, "set_startup", side_effect=OSError):
            self.assertTrue(br.sync_startup())


class SecondLaunchTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        patcher = mock.patch.object(br, "SHOW_FLAG", Path(self.dir.name) / "show")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_nobody_answers(self):
        self.assertFalse(br.signal_running_instance(timeout=0.3))
        self.assertFalse(br.SHOW_FLAG.exists())          # does not leave a stale request behind

    def test_running_copy_answers(self):
        def running_copy():
            for _ in range(50):
                if br.consume_show_request():
                    return
                time.sleep(0.05)
        thread = threading.Thread(target=running_copy)
        thread.start()
        self.assertTrue(br.signal_running_instance(timeout=3))
        thread.join()

    def test_consume_only_once(self):
        br.SHOW_FLAG.write_text("show", encoding="utf-8")
        self.assertTrue(br.consume_show_request())
        self.assertFalse(br.consume_show_request())


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class WindowsHelpersTest(unittest.TestCase):
    def test_idle_seconds(self):
        idle = br.idle_seconds()
        self.assertIsInstance(idle, float)
        self.assertGreaterEqual(idle, 0)

    def test_fullscreen_busy_returns_bool(self):
        self.assertIsInstance(br.fullscreen_busy(), bool)


if __name__ == "__main__":
    unittest.main()
