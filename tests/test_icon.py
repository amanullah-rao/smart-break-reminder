import json
import sys
import tempfile
import tkinter as tk
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import smart_break_icon as icons  # noqa: E402
import Break_Reminder as br  # noqa: E402


class HourglassStateTest(unittest.TestCase):
    def test_ready_shows_a_full_top_bulb(self):
        self.assertEqual(icons.hourglass_state("idle", "work", 3600, 3600), (1.0, False, False, False))

    def test_work_runs_down_with_the_timer(self):
        fill, on_break, paused, running = icons.hourglass_state("work", "work", 900, 3600)
        self.assertEqual((fill, on_break, paused, running), (0.25, False, False, True))

    def test_break_is_amber_and_runs(self):
        fill, on_break, paused, running = icons.hourglass_state("break", "break", 150, 300)
        self.assertEqual((fill, on_break, paused, running), (0.5, True, False, True))

    def test_pause_freezes_and_remembers_the_phase(self):
        self.assertEqual(icons.hourglass_state("paused", "work", 1800, 3600), (0.5, False, True, False))
        self.assertEqual(icons.hourglass_state("paused", "break", 60, 300), (0.2, True, True, False))

    def test_values_stay_in_range(self):
        self.assertEqual(icons.hourglass_state("work", "work", -5, 3600)[0], 0.0)
        self.assertEqual(icons.hourglass_state("work", "work", 9999, 3600)[0], 1.0)
        self.assertEqual(icons.hourglass_state("work", "work", 5, 0), (1.0, False, False, False))


def count_pixels(image, rgb, box, tolerance=40):
    """Opaque pixels near `rgb` inside box = (left, top, right, bottom) in 0..1 of the image."""
    w, h = image.size
    crop = image.crop((round(box[0] * w), round(box[1] * h), round(box[2] * w), round(box[3] * h)))
    data = crop.tobytes()
    return sum(1 for r, g, b, a in zip(data[0::4], data[1::4], data[2::4], data[3::4])
               if a > 200 and max(abs(r - rgb[0]), abs(g - rgb[1]), abs(b - rgb[2])) < tolerance)


@unittest.skipUnless(icons.HAVE_PIL, "Pillow is needed to draw the icon")
class RenderTest(unittest.TestCase):
    TEAL, AMBER = icons._rgb(icons.WORK), icons._rgb(icons.BREAK)
    TOP, BOTTOM = (0.2, 0.2, 0.8, 0.5), (0.2, 0.55, 0.8, 0.85)

    def test_sizes_and_mode(self):
        for size in (16, 24, 32, 48, 64, 128, 256):
            image = icons.render(size, fill=.5)
            self.assertEqual((image.size, image.mode), ((size, size), "RGBA"))

    def test_corners_are_transparent(self):
        self.assertEqual(icons.render(64, fill=.5).getpixel((0, 0))[3], 0)

    def test_sand_moves_from_top_to_bottom(self):
        full, half, empty = (icons.render(256, fill=f, flow=True) for f in (1.0, .5, .05))
        top = [count_pixels(i, self.TEAL, self.TOP) for i in (full, half, empty)]
        bottom = [count_pixels(i, self.AMBER, self.BOTTOM) for i in (full, half, empty)]
        self.assertGreater(top[0], top[1])
        self.assertGreater(top[1], top[2])
        self.assertLess(bottom[0], bottom[1])
        self.assertLess(bottom[1], bottom[2])

    def test_break_sand_is_amber_on_top(self):
        work = icons.render(256, fill=.8)
        resting = icons.render(256, fill=.8, on_break=True)
        self.assertGreater(count_pixels(work, self.TEAL, self.TOP), 100)
        self.assertEqual(count_pixels(resting, self.TEAL, self.TOP), 0)
        self.assertGreater(count_pixels(resting, self.AMBER, self.TOP), 100)

    def test_paused_is_dimmer_and_has_no_stream(self):
        running = icons.render(128, fill=.5, flow=True, grain=.5)
        paused = icons.render(128, fill=.5, flow=True, grain=.5, paused=True)
        self.assertNotEqual(running.tobytes(), paused.tobytes())
        self.assertLess(count_pixels(paused, self.TEAL, self.TOP, 25), count_pixels(running, self.TEAL, self.TOP, 25))

    def test_a_falling_grain_changes_the_frame(self):
        a, b = (icons.render(64, fill=.6, flow=True, grain=g) for g in (.3, .8))
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_frames_are_cached_but_independent(self):
        first = icons.render(32, fill=.7)
        first.putpixel((16, 16), (1, 2, 3, 255))      # editing a returned frame must not change the cache
        self.assertNotEqual(icons.render(32, fill=.7).getpixel((16, 16)), (1, 2, 3, 255))

    def test_a_frame_is_quick_to_draw(self):
        import time
        start = time.perf_counter()
        for i in range(20):
            icons.render(64, fill=i / 20, flow=True, grain=.5)
        self.assertLess((time.perf_counter() - start) / 20, 0.05)   # well below one 200 ms tick

    def test_save_app_icons(self):
        with tempfile.TemporaryDirectory() as tmp:
            ico, png = Path(tmp) / "i.ico", Path(tmp) / "i.png"
            icons.save_app_icons(ico, png)
            from PIL import Image
            with Image.open(png) as image:
                self.assertEqual(image.size, (256, 256))
            with Image.open(ico) as image:
                self.assertEqual({(16, 16), (32, 32), (256, 256)} & set(image.info["sizes"]), {(16, 16), (32, 32), (256, 256)})


@unittest.skipUnless(sys.platform == "win32" and icons.HAVE_PIL, "Windows taskbar icons")
class WindowIconTest(unittest.TestCase):
    def test_window_and_taskbar_icons_are_replaced(self):
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display for Tk")
        self.addCleanup(root.destroy)
        root.update()
        window = root.winfo_id()
        first = icons.set_window_icons(window, icons.render(32, fill=1.0), icons.render(16, fill=1.0))
        self.assertTrue(all(first))
        self.assertEqual((icons.window_icon_handle(window, True), icons.window_icon_handle(window, False)), first)
        second = icons.set_window_icons(window, icons.render(32, fill=.2), icons.render(16, fill=.2), first)
        self.assertTrue(all(second))
        self.assertEqual((icons.window_icon_handle(window, True), icons.window_icon_handle(window, False)), second)


@unittest.skipUnless(sys.platform == "win32", "Windows only")
class ClassLongTest(unittest.TestCase):
    def test_uses_the_function_this_windows_has(self):
        both = mock.Mock(spec=["SetClassLongPtrW", "SetClassLongW"])
        only_32_bit = mock.Mock(spec=["SetClassLongW"])      # 32-bit user32 has no ...Ptr version
        self.assertIs(icons._class_long_setter(both), both.SetClassLongPtrW)
        self.assertIs(icons._class_long_setter(only_32_bit), only_32_bit.SetClassLongW)


class LiveIconSettingTest(unittest.TestCase):
    def test_setting(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "c.json"
            with mock.patch.object(br, "CONFIG", path):
                self.assertIs(br.load_settings()["icon_live"], True)
                path.write_text(json.dumps({"icon_live": False}), encoding="utf-8")
                self.assertIs(br.load_settings()["icon_live"], False)
                path.write_text(json.dumps({"icon_live": "no"}), encoding="utf-8")
                self.assertIs(br.load_settings()["icon_live"], True)


if __name__ == "__main__":
    unittest.main()
