import sys
import time
import unittest
import tkinter as tk
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import smart_break_ui as ui  # noqa: E402

REQUIRED = {"dark", "style", "bg", "card", "border", "text", "muted", "accent", "accent_hi", "accent_fg", "button",
            "button_hover", "field", "track", "header", "header_text", "header_sub", "header_button", "header_hover",
            "warn", "danger"}
COMBOS = [(style, mode) for style in ui.STYLES for mode in ("light", "dark")]


def luminance(color):
    channels = []
    for v in ui.hex_rgb(color):
        v /= 255
        channels.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


class PaletteTest(unittest.TestCase):
    def test_every_style_has_light_and_dark(self):
        self.assertEqual(set(ui.PALETTES), set(COMBOS))
        self.assertEqual(set(ui.STYLES), set(ui.STYLE_BLURBS))

    def test_required_keys_and_valid_colours(self):
        for combo, pal in ui.PALETTES.items():
            with self.subTest(combo=combo):
                self.assertTrue(REQUIRED <= set(pal), REQUIRED - set(pal))
                for key, value in pal.items():
                    if isinstance(value, str) and key != "style":
                        self.assertRegex(value, r"^#[0-9a-f]{6}$", key)
                self.assertEqual(pal["dark"], combo[1] == "dark")

    def test_style_specific_colours(self):
        for mode in ("light", "dark"):
            self.assertTrue({"shadow", "light"} <= set(ui.PALETTES[("soft", mode)]))
            self.assertTrue({"grad", "blobs"} <= set(ui.PALETTES[("glass", mode)]))
            self.assertTrue({"lcd_bg", "lcd_text", "lcd_dim"} <= set(ui.PALETTES[("skeuo", mode)]))

    def test_text_is_readable(self):
        for combo, p in ui.PALETTES.items():
            with self.subTest(combo=combo):
                self.assertGreaterEqual(contrast(p["text"], p["card"]), 4.5, "text on card")
                self.assertGreaterEqual(contrast(p["muted"], p["card"]), 3.0, "muted text on card")
                self.assertGreaterEqual(contrast(p["header_text"], p["header"]), 4.5, "header text")
                self.assertGreaterEqual(contrast(p["header_text"], p["header_button"]), 3.0, "header buttons")
                self.assertGreaterEqual(contrast(p["accent_fg"], p["accent"]), 3.0, "accent button text")

    def test_lcd_text_is_readable(self):
        for mode in ("light", "dark"):
            p = ui.PALETTES[("skeuo", mode)]
            self.assertGreaterEqual(contrast(p["lcd_text"], p["lcd_bg"]), 7.0)


class ColourHelpersTest(unittest.TestCase):
    def test_mix(self):
        self.assertEqual(ui.mix("#000000", "#ffffff", 0), "#000000")
        self.assertEqual(ui.mix("#000000", "#ffffff", 1), "#ffffff")
        self.assertEqual(ui.mix("#000000", "#ffffff", .5), "#808080")
        self.assertEqual(ui.lighten("#000000", 1), "#ffffff")
        self.assertEqual(ui.darken("#ffffff", 1), "#000000")

    def test_kind_colors(self):
        p = ui.PALETTES[("saas", "light")]
        normal = ui.kind_colors(p, "accent", "normal", p["card"])
        self.assertEqual((normal["face"], normal["text"]), (p["accent"], p["accent_fg"]))
        self.assertEqual(ui.kind_colors(p, "danger", "hover", p["header"])["face"], p["danger"])
        disabled = ui.kind_colors(p, "plain", "disabled", p["card"])
        self.assertNotEqual(disabled["text"], p["text"])
        soft = ui.PALETTES[("soft", "light")]
        self.assertEqual(ui.kind_colors(soft, "tab_on", "normal", soft["bg"])["face"], soft["bg"])   # pressed-in tab


class TkTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            cls.root = tk.Tk()
        except tk.TclError:
            raise unittest.SkipTest("no display for Tk")
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()


@unittest.skipUnless(ui.HAVE_PIL, "Pillow is needed to draw the styles")
class RenderTest(TkTestCase):
    def test_every_style_draws_every_part(self):
        for style, mode in COMBOS:
            with self.subTest(style=style, mode=mode):
                look = ui.Look(style, mode, 1.0)
                p = look.pal
                card = ui.card_image(look, 300, 200)
                m = look.card_margin
                self.assertEqual(card.size, (300 + 2 * m, 200 + 2 * m))
                self.assertEqual(card.mode, "RGBA")
                for kind in ("plain", "accent", "tab", "tab_on", "header", "danger"):
                    for state in ("normal", "hover", "pressed", "disabled"):
                        img = ui.button_image(look, 120, 44, kind, state, state == "normal", p["card"])
                        self.assertEqual(img.size, (120, 44))
                for on in (True, False):
                    for state in ("normal", "disabled"):
                        self.assertEqual(ui.switch_image(look, 60, 40, on, state, on, p["card"]).size, (60, 40))
                for focus in (True, False):
                    self.assertEqual(ui.field_image(look, 100, 40, focus, p["card"]).size, (100, 40))
                for fraction in (0, .001, .5, 1):
                    for key in ("accent", "warn"):
                        self.assertEqual(ui.dial_image(look, 300, fraction, key, p["card"]).size, (300, 300))
                    self.assertEqual(ui.progress_image(look, 300, 34, fraction, p["card"]).size, (300, 34))
                back = ui.backdrop_image(look, 400, 300)
                self.assertTrue(back is None or back.size == (400, 300))
                self.assertEqual(ui.render_preview(style, mode, 236, 142).size, (236, 142))

    def test_dial_changes_with_progress(self):
        look = ui.Look("saas", "light", 1.0)
        full = ui.dial_image(look, 300, 1, "accent", "#ffffff")
        half = ui.dial_image(look, 300, .5, "accent", "#ffffff")
        self.assertNotEqual(full.tobytes(), half.tobytes())

    def test_hud_dial_is_quick_to_draw(self):
        look = ui.Look("hud", "dark", 1.0)
        times = []
        for i in range(5):
            start = time.perf_counter()
            ui.dial_image(look, 300, .4 + i / 100, "accent", look.pal["card"])
            times.append(time.perf_counter() - start)
        self.assertLess(min(times), 0.15)     # below one 200 ms tick

    def test_scaled_looks_draw(self):
        for scale in (0.8, 1.0, 1.5, 2.0):
            look = ui.Look("soft", "dark", scale)
            self.assertEqual(ui.button_image(look, 150, 60, "accent", "normal", False, look.pal["card"]).size, (150, 60))


@unittest.skipUnless(ui.HAVE_PIL, "Pillow is needed to draw the styles")
class CacheTest(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.dict(ui._CACHE, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_memory_is_limited(self):
        for i in range(60):
            ui._cached(("big", i), lambda: ui.Image.new("RGBA", (1000, 1000)))        # 4 MB each
        held = sum(im.width * im.height * len(im.getbands()) for im in ui._CACHE.values())
        self.assertLessEqual(held, 64_000_000)
        self.assertIn(("big", 59), ui._CACHE)

    def test_recently_used_images_stay(self):
        make = lambda: ui.Image.new("RGBA", (1000, 1000))
        first = ui._cached("first", make)
        for i in range(60):
            ui._cached(("big", i), make)
            self.assertIs(ui._cached("first", make), first)

    def test_one_oversized_image_is_still_returned(self):
        image = ui._cached("huge", lambda: ui.Image.new("RGBA", (5000, 4000)))
        self.assertEqual(image.size, (5000, 4000))


class WidgetTest(TkTestCase):
    def build(self, style="saas", mode="light"):
        look = ui.Look(style, mode, 1.0)
        stage = ui.Stage(self.root, look)
        stage.pack()
        return look, stage, stage.column(0)

    def test_button_behaves_like_a_button(self):
        look, stage, frame = self.build()
        calls = []
        button = ui.StyledButton(frame, look, "Go", lambda: calls.append(1), kind="accent")
        button.pack()
        button.invoke()
        self.assertEqual(calls, [1])
        button.configure(state="disabled")
        button.invoke()
        self.assertEqual(calls, [1])
        self.assertEqual(button.state(), ("disabled",))
        button.state(["!disabled"])
        button.configure(text="Stop")
        self.assertEqual(button.itemcget(button._text_item, "text"), "Stop")
        button.invoke()
        self.assertEqual(calls, [1, 1])
        stage.destroy()

    def test_switch_follows_its_variable(self):
        look, stage, frame = self.build("hud", "dark")
        var = tk.BooleanVar(value=False)
        seen = []
        switch = ui.Switch(frame, look, "Option", var, lambda: seen.append(var.get()))
        switch.pack()
        switch.toggle()
        self.assertTrue(var.get())
        var.set(False)                    # changed from outside: the drawing follows
        switch.update_idletasks()
        switch.toggle()
        self.assertEqual(seen, [True, True])
        locked = tk.BooleanVar(value=True)
        disabled = ui.Switch(frame, look, "Locked", locked, state="disabled")
        disabled.toggle()
        self.assertTrue(locked.get())
        switch.destroy()                  # removes its trace from the variable
        self.assertEqual(var.trace_info(), [])
        stage.destroy()

    def test_running_dial_does_not_fill_the_cache(self):
        look, stage, frame = self.build()
        dial = ui.Dial(frame, look)
        before = len(ui._CACHE)
        for i in range(20):
            dial.update_dial(.5 + i / 100, "accent", "30:00", "FOCUS")
        self.assertEqual(len(ui._CACHE), before)
        stage.destroy()

    def test_ctrl_space_only_reaches_the_window(self):
        """Ctrl+Space is the start/pause shortcut; a focused control must not act on it as well."""
        window = tk.Toplevel(self.root, bg="#ffffff")
        self.addCleanup(window.destroy)
        look, calls = ui.Look("saas", "light", 1.0), []
        window.bind("<Control-space>", lambda e: calls.append("shortcut"))
        var = tk.BooleanVar(master=window, value=False)
        for widget in (ui.StyledButton(window, look, "Go", lambda: calls.append("button")),
                       ui.Switch(window, look, "Option", var, lambda: calls.append("switch"))):
            widget.pack()
            window.update()
            widget.focus_force()
            window.update()
            calls.clear()
            widget.event_generate("<Control-space>")
            self.assertEqual(calls, ["shortcut"])
            widget.event_generate("<space>")      # plain Space still works
            self.assertEqual(len(calls), 2)

    def test_dial_progress_and_field(self):
        look, stage, frame = self.build("skeuo", "dark")
        dial = ui.Dial(frame, look)
        dial.pack()
        dial.update_dial(.5, "accent", "30:00", "FOCUS")
        self.assertEqual(dial.itemcget(dial._timer, "text"), "30:00")
        bar = ui.ProgressBar(frame, look)
        bar.pack()
        bar.set(250)                      # clamped
        self.assertEqual(bar._value, 100)
        field = ui.Field(frame, look, lambda parent: tk.Entry(parent, width=6))
        field.pack()
        self.assertGreater(int(field.cget("width")), 0)
        stage.destroy()

    def test_stage_asks_for_the_size_its_content_needs(self):
        look, stage, frame = self.build()
        tk.Frame(frame, width=300, height=200, bg=look.pal["card"]).pack()
        stage.fit()
        self.assertGreaterEqual(int(stage.cget("height")), 200 + 2 * stage.pad)
        stage.destroy()

    def test_everything_still_works_without_pillow(self):
        with mock.patch.object(ui, "HAVE_PIL", False):
            look, stage, frame = self.build("glass", "dark")
            ui.StyledButton(frame, look, "Plain").pack()
            ui.Switch(frame, look, "Switch", tk.BooleanVar(value=True)).pack()
            dial = ui.Dial(frame, look)
            dial.pack()
            dial.update_dial(.3, "warn", "10:00", "PAUSED")
            ui.ProgressBar(frame, look).pack()
            ui.Field(frame, look, lambda parent: tk.Entry(parent)).pack()
            stage.update()
            stage.layout()
            stage.destroy()


if __name__ == "__main__":
    unittest.main()
