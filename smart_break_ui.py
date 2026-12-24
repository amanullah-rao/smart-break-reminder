"""Visual styles for Smart Break (Python 3.9+).

Five looks, each with a light and a dark variant:
  saas   Modern: clean cards, soft shadows, gradient accents
  soft   Soft UI (neumorphism): controls moulded out of one surface
  glass  Glassmorphism: frosted cards over a colourful gradient
  skeuo  3D: physical buttons, switches and a glowing LCD dial
  hud    Sci-fi HUD: neon outlines, glow and a tick-mark dial

Tk cannot blur or shade by itself, so every card, button, switch and dial is
drawn with Pillow into an image that sits on a canvas. Without Pillow the
widgets fall back to flat rounded shapes and still work.
"""
import math
import tkinter as tk
from tkinter import font as tkfont

try:
    from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageTk
    HAVE_PIL = True
    LANCZOS = getattr(Image, "Resampling", Image).LANCZOS
    ROTATE_90 = getattr(Image, "Transpose", Image).ROTATE_90
except Exception:   # Pillow missing or broken
    HAVE_PIL = False

STYLES = {"saas": "Modern", "soft": "Soft UI", "glass": "Glass", "skeuo": "3D", "hud": "HUD"}
STYLE_BLURBS = {
    "saas": "Clean cards, soft shadows and gradient accents.",
    "soft": "Neumorphism: raised and pressed controls moulded from one surface.",
    "glass": "Frosted glass cards over a colourful gradient.",
    "skeuo": "Physical buttons and switches, and a glowing LCD dial.",
    "hud": "Sci-fi HUD: neon outlines, glow and a tick-mark dial.",
}
SS = 3   # supersampling factor for smooth edges


# --------------------------------------------------------------------------- palettes
def _p(**kw):
    return kw


PALETTES = {
    ("saas", "light"): _p(
        dark=False, bg="#edf2f8", card="#ffffff", border="#e2e8f0", text="#0f2742", muted="#64748b",
        accent="#0d9488", accent_hi="#2dd4bf", accent_fg="#ffffff", button="#f1f5f9", button_hover="#e2e8f0",
        field="#f8fafc", track="#e3eaf3", header="#0f2742", header_text="#ffffff", header_sub="#a8c4de",
        header_button="#1d3f64", header_hover="#2a5584", warn="#d97706", danger="#dc2626"),
    ("saas", "dark"): _p(
        dark=True, bg="#0a101c", card="#131c2d", border="#22304a", text="#e6edf7", muted="#8d9db5",
        accent="#14b8a6", accent_hi="#5eead4", accent_fg="#052e2b", button="#1b273d", button_hover="#25344f",
        field="#0d1524", track="#20304a", header="#070c16", header_text="#e6edf7", header_sub="#7fb3cf",
        header_button="#192740", header_hover="#243a5a", warn="#f59e0b", danger="#ef4444"),
    ("soft", "light"): _p(
        dark=False, bg="#e3e8ef", card="#e3e8ef", border="#d3dae4", text="#3b4a5c", muted="#76859a",
        accent="#0f9d8a", accent_hi="#34d3bd", accent_fg="#ffffff", button="#e3e8ef", button_hover="#e9eef5",
        field="#e3e8ef", track="#d3dae4", header="#e3e8ef", header_text="#2f3d4f", header_sub="#76859a",
        header_button="#e3e8ef", header_hover="#e9eef5", warn="#d97706", danger="#d64545",
        shadow="#a3b1c6", light="#ffffff"),
    ("soft", "dark"): _p(
        dark=True, bg="#2b303b", card="#2b303b", border="#232832", text="#e6ebf2", muted="#9aa6b8",
        accent="#2dd4bf", accent_hi="#7ae9d8", accent_fg="#06312d", button="#2b303b", button_hover="#323847",
        field="#2b303b", track="#232832", header="#2b303b", header_text="#e6ebf2", header_sub="#9aa6b8",
        header_button="#2b303b", header_hover="#323847", warn="#f59e0b", danger="#f26b6b",
        shadow="#1a1e26", light="#3b4254"),
    ("glass", "light"): _p(
        dark=False, bg="#c9b8dc", card="#ece6f4", border="#ffffff", text="#26224a", muted="#625f85",
        accent="#5b5fe8", accent_hi="#22c5e8", accent_fg="#ffffff", button="#f7f3fb", button_hover="#ffffff",
        field="#f6f1fa", track="#d8cde8", header="#2e2a5e", header_text="#ffffff", header_sub="#b9b4ec",
        header_button="#4a4283", header_hover="#5c539b", warn="#d97f00", danger="#e11d48",
        grad=["#ffd3a8", "#ff9fb8", "#a99bff", "#7cc7ff"], blobs=["#ffb199", "#c084fc", "#67e8f9"]),
    ("glass", "dark"): _p(
        dark=True, bg="#1f214e", card="#2e316a", border="#ffffff", text="#f2f2ff", muted="#a9acdc",
        accent="#8b7cff", accent_hi="#22d3ee", accent_fg="#ffffff", button="#3d417f", button_hover="#4b4f94",
        field="#272a5c", track="#3f4380", header="#14123a", header_text="#f2f2ff", header_sub="#a9acdc",
        header_button="#2a2870", header_hover="#38368f", warn="#fbbf24", danger="#fb7185",
        grad=["#0f0c29", "#302b63", "#24243e", "#1a2a6c"], blobs=["#7f5af0", "#2cb1bc", "#ff4d8d"]),
    ("skeuo", "light"): _p(
        dark=False, bg="#c5cbd3", card="#e7eaee", border="#8d97a4", text="#27303c", muted="#5a6574",
        accent="#0e9f8a", accent_hi="#46e0c9", accent_fg="#ffffff", button="#dfe3e8", button_hover="#eaedf1",
        field="#f1f3f6", track="#b4bcc6", header="#3b4350", header_text="#f3f5f7", header_sub="#b4bcc7",
        header_button="#566070", header_hover="#677284", warn="#d98200", danger="#cc3b30",
        lcd_bg="#0c1d1b", lcd_text="#4ff5d8", lcd_dim="#15413b"),
    ("skeuo", "dark"): _p(
        dark=True, bg="#22262c", card="#30353c", border="#101215", text="#e8ecf1", muted="#98a2b0",
        accent="#19c3aa", accent_hi="#62f0da", accent_fg="#03211d", button="#3b4149", button_hover="#474e58",
        field="#1f2328", track="#14171b", header="#181b20", header_text="#e8ecf1", header_sub="#98a2b0",
        header_button="#363c45", header_hover="#454d58", warn="#f0a020", danger="#e5534b",
        lcd_bg="#06100e", lcd_text="#5bffe0", lcd_dim="#0f3530"),
    ("hud", "light"): _p(
        dark=False, bg="#e4eefa", card="#f4f9ff", border="#9cc0e8", text="#082a52", muted="#4a6f9c",
        accent="#0b5ed7", accent_hi="#00aacc", accent_fg="#ffffff", button="#e1edfb", button_hover="#d2e5fa",
        field="#ffffff", track="#c9dcf3", header="#0a2a55", header_text="#eaf4ff", header_sub="#8db6e6",
        header_button="#143d78", header_hover="#1c5099", warn="#c26a00", danger="#d1274b"),
    ("hud", "dark"): _p(
        dark=True, bg="#030912", card="#06131f", border="#0e3a4d", text="#d4f7ff", muted="#6aa0b0",
        accent="#19e3ff", accent_hi="#00ffa6", accent_fg="#021117", button="#0a2230", button_hover="#0d3347",
        field="#04101a", track="#0b2a38", header="#02060c", header_text="#d4f7ff", header_sub="#4aa3b8",
        header_button="#082433", header_hover="#0c3a52", warn="#ffb020", danger="#ff4d6d"),
}


for (_style, _mode), _pal in PALETTES.items():
    _pal["style"] = _style


# --------------------------------------------------------------------------- colour helpers
def hex_rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    ra, rb = hex_rgb(a), hex_rgb(b)
    return "#%02x%02x%02x" % tuple(round(x * (1 - t) + y * t) for x, y in zip(ra, rb))


def lighten(color, t):
    return mix(color, "#ffffff", t)


def darken(color, t):
    return mix(color, "#000000", t)


def inset(box, n):
    return box[0] + n, box[1] + n, box[2] - n, box[3] - n


class Look:
    """One style in one mode, at one display scale: palette, fonts and sizes."""

    def __init__(self, style, mode, scale=1.0):
        self.style, self.mode, self.scale = style, mode, scale
        self.pal = PALETTES[(style, mode)]
        self.key = (style, mode, round(scale, 3))
        families = set(tkfont.families())
        self.family = "Segoe UI" if "Segoe UI" in families else "Helvetica"
        if style == "hud" and "Bahnschrift" in families:
            self.family = "Bahnschrift"
        self.mono = "Consolas" if "Consolas" in families else "Courier"

    def px(self, value):
        return max(1, round(value * self.scale))

    def font(self, size, bold=False, mono=False):
        return (self.mono if mono else self.family, size, "bold" if bold else "normal")

    # sizes that depend on the style
    @property
    def dark(self):
        return self.pal["dark"]

    @property
    def card_margin(self):        # room around a card for its shadow or glow
        return self.px({"saas": 26, "soft": 34, "glass": 28, "skeuo": 20, "hud": 20}[self.style])

    @property
    def card_radius(self):
        return self.px({"saas": 18, "soft": 26, "glass": 24, "skeuo": 14, "hud": 0}[self.style])

    @property
    def card_pad(self):           # content padding inside a card (outside the edge effects)
        return self.px(22)

    def btn_margin_for(self, kind):
        """Room around a button for its shadow or glow (plain buttons of some styles have none)."""
        plain, fancy = {"saas": (3, 10), "soft": (10, 10), "glass": (4, 12), "skeuo": (7, 7), "hud": (9, 9)}[self.style]
        return self.px(fancy if kind in ("accent", "tab_on") else plain)

    @property
    def switch_margin(self):
        return self.px({"saas": 5, "soft": 6, "glass": 7, "skeuo": 5, "hud": 8}[self.style])

    @property
    def field_margin(self):
        return self.px({"saas": 4, "soft": 6, "glass": 5, "skeuo": 6, "hud": 7}[self.style])

    @property
    def lcd(self):                # the dial text sits on a dark LCD in the 3D style
        return self.style == "skeuo"

    def dial_text(self):
        return self.pal["lcd_text"] if self.lcd else self.pal["text"]

    def dial_sub(self):
        return mix(self.pal["lcd_text"], self.pal["lcd_bg"], .35) if self.lcd else self.pal["muted"]


def kind_colors(p, kind, state, bgc):
    """Face colours and text colour of a button of this kind in this state."""
    accent = kind in ("accent", "tab_on")
    if kind == "tab_on" and p["style"] == "soft":   # the pressed-in tab keeps the surface colour
        face, hi, text, hover = p["bg"], p["bg"], p["accent"], p["button_hover"]
        accent = False
    elif accent:
        face, hi, text, hover = p["accent"], p["accent_hi"], p["accent_fg"], None
    elif kind in ("tab", "header", "danger"):
        face, hi, text, hover = p["header_button"], p["header_button"], p["header_text"], p["header_hover"]
    else:
        face, hi, text, hover = p["button"], p["button"], p["text"], p["button_hover"]
    if state == "hover":
        if kind == "danger":
            face = hi = p["danger"]
            text = "#ffffff"
        elif accent:
            face, hi = lighten(face, .12), lighten(hi, .12)
        else:
            face = hi = hover
    elif state == "pressed":
        if kind == "danger":
            face = hi = darken(p["danger"], .1)
            text = "#ffffff"
        else:
            face, hi = darken(face, .1), darken(hi, .1)
    elif state == "disabled":
        face, hi, text = mix(face, bgc, .55), mix(hi, bgc, .55), mix(text, bgc, .5)
    return dict(face=face, hi=hi, text=text)


# --------------------------------------------------------------------------- Pillow primitives
_CACHE = {}                 # oldest use first
CACHE_BYTES = 48_000_000    # the app stays open all day, so limit memory rather than the number of images


def _image_bytes(image):
    return image.width * image.height * len(image.getbands())


def _cached(key, make):
    image = _CACHE.pop(key, None)
    if image is None:
        image = make()
        room = CACHE_BYTES - _image_bytes(image)
        held = sum(map(_image_bytes, _CACHE.values()))
        while _CACHE and held > room:
            held -= _image_bytes(_CACHE.pop(next(iter(_CACHE))))
    _CACHE[key] = image
    return image


def _mask(w, h, draw_fn):
    big = Image.new("L", (w * SS, h * SS), 0)
    draw_fn(ImageDraw.Draw(big), SS)
    return big.resize((w, h), LANCZOS)


def m_rr(w, h, box, r):
    return _mask(w, h, lambda d, s: d.rounded_rectangle([v * s for v in box], radius=max(0, r) * s, fill=255))


def m_chamfer(w, h, box, c):
    x1, y1, x2, y2 = box
    pts = [(x1 + c, y1), (x2 - c, y1), (x2, y1 + c), (x2, y2 - c), (x2 - c, y2), (x1 + c, y2), (x1, y2 - c), (x1, y1 + c)]
    return _mask(w, h, lambda d, s: d.polygon([(x * s, y * s) for x, y in pts], fill=255))


def m_ellipse(w, h, box):
    return _mask(w, h, lambda d, s: d.ellipse([v * s for v in box], fill=255))


def m_shape(look, w, h, box, r):
    """Chamfered box for the HUD style, rounded box for the others."""
    return m_chamfer(w, h, box, r) if look.style == "hud" else m_rr(w, h, box, r)


def m_arc(w, h, cx, cy, radius, thick, start, end, caps=True):
    """Stroke of a circle arc (degrees clockwise from 3 o'clock) centred on `radius`."""
    def draw(d, s):
        outer = radius + thick / 2
        box = [(cx - outer) * s, (cy - outer) * s, (cx + outer) * s, (cy + outer) * s]
        if end - start >= 359.5:
            d.ellipse(box, outline=255, width=round(thick * s))
            return
        d.arc(box, start, end, fill=255, width=round(thick * s))
        if caps:
            for angle in (start, end):
                x, y = cx + radius * math.cos(math.radians(angle)), cy + radius * math.sin(math.radians(angle))
                d.ellipse([(x - thick / 2) * s, (y - thick / 2) * s, (x + thick / 2) * s, (y + thick / 2) * s], fill=255)
    return _mask(w, h, draw)


def sub(a, b):
    return ImageChops.subtract(a, b)


def fill_layer(mask, color, alpha=1.0):
    r, g, b = hex_rgb(color)
    layer = Image.new("RGBA", mask.size, (r, g, b, 0))
    a = round(255 * alpha)
    layer.putalpha(mask if a >= 255 else mask.point(lambda v: v * a // 255))
    return layer


def _ramp(w, h, v1, v2, mode="v"):
    """An 'L' image that goes from v1 to v2 (top to bottom, left to right, or diagonally)."""
    base = Image.linear_gradient("L")
    if mode == "h":
        m = base.transpose(ROTATE_90).resize((w, h))
    elif mode == "d":
        m = ImageChops.add(base.transpose(ROTATE_90).resize((w, h)), base.resize((w, h)), scale=2)
    else:
        m = base.resize((w, h))
    return Image.composite(Image.new("L", (w, h), v2), Image.new("L", (w, h), v1), m)


def _gradient(w, h, c1, c2, mode="v"):
    m = _ramp(w, h, 0, 255, mode)
    return Image.composite(Image.new("RGBA", (w, h), hex_rgb(c2) + (255,)),
                           Image.new("RGBA", (w, h), hex_rgb(c1) + (255,)), m)


def grad_layer(mask, c1, c2, mode="v", alpha=1.0):
    layer = _gradient(mask.size[0], mask.size[1], c1, c2, mode)
    a = round(255 * alpha)
    layer.putalpha(mask if a >= 255 else mask.point(lambda v: v * a // 255))
    return layer


def shadow(mask, dx, dy, blur, color, alpha):
    moved = ImageChops.offset(mask, dx, dy)
    if blur:
        moved = moved.filter(ImageFilter.GaussianBlur(blur))
    return fill_layer(moved, color, alpha)


def inner_shadow(mask, dx, dy, blur, color, alpha):
    """Shade the inside of a shape along the edge facing away from (dx, dy)."""
    outside = ImageChops.invert(ImageChops.offset(mask, dx, dy))
    if blur:
        outside = outside.filter(ImageFilter.GaussianBlur(blur))
    return fill_layer(ImageChops.multiply(outside, mask), color, alpha)


def gloss(mask, w, h, box, alpha, share=.55):
    """A white sheen across the upper part of a shape."""
    top = Image.new("L", (w, h), 0)
    height = max(1, round((box[3] - box[1]) * share))
    top.paste(_ramp(w, height, 255, 0), (0, round(box[1])))
    return fill_layer(ImageChops.multiply(mask, top), "#ffffff", alpha)


def _compose(size, layers):
    out = Image.new("RGBA", size, (0, 0, 0, 0))
    for layer in layers:
        out.alpha_composite(layer)
    return out


def _over(bgc, layers, size):
    out = Image.new("RGBA", size, hex_rgb(bgc) + (255,))
    for layer in layers:
        out.alpha_composite(layer)
    return out.convert("RGB")


def _photo(image, master):
    return ImageTk.PhotoImage(image, master=master)


# --------------------------------------------------------------------------- cards and backdrops
def _card(look, w, h):
    p, px, style = look.pal, look.px, look.style
    m = look.card_margin
    W, H = w + 2 * m, h + 2 * m
    box = (m, m, m + w, m + h)
    r = look.card_radius
    layers = []
    if style == "hud":
        shape = m_chamfer(W, H, box, px(12))
        accent = p["accent"]
        layers.append(shadow(sub(shape, m_chamfer(W, H, inset(box, px(2)), px(10))), 0, 0, px(5), accent, .55 if p["dark"] else .30))
        layers.append(fill_layer(shape, p["card"]))
        edge = sub(shape, m_chamfer(W, H, inset(box, max(1, px(1.5))), px(11)))
        layers.append(fill_layer(edge, accent, .85))
        faint = sub(m_chamfer(W, H, inset(box, px(6)), px(8)), m_chamfer(W, H, inset(box, px(7)), px(7)))
        layers.append(fill_layer(faint, accent, .18))

        def brackets(d, s):
            n, t, o = px(22), px(3), px(0)
            x1, y1, x2, y2 = box
            for (cx, cy, dx, dy) in ((x1, y1, 1, 1), (x2, y1, -1, 1), (x1, y2, 1, -1), (x2, y2, -1, -1)):
                d.line([(cx + dx * n) * s, (cy + o) * s, (cx + o) * s, (cy + o) * s, (cx + o) * s, (cy + dy * n) * s],
                       fill=255, width=round(t * s), joint="curve")
        layers.append(fill_layer(_mask(W, H, brackets), accent, 1.0))
    elif style == "soft":
        shape = m_rr(W, H, box, r)
        d, b = px(11), px(12)
        layers.append(shadow(shape, d, d, b, p["shadow"], .85 if not p["dark"] else .95))
        layers.append(shadow(shape, -d, -d, b, p["light"], 1.0 if not p["dark"] else .9))
        layers.append(fill_layer(shape, p["card"]))
    elif style == "glass":
        shape = m_rr(W, H, box, r)
        ink = "#1b1040"
        layers.append(shadow(shape, 0, px(12), px(22), ink, .50 if p["dark"] else .28))
        layers.append(fill_layer(shape, p["card"]))
        band = sub(shape, m_rr(W, H, inset(box, px(14)), max(1, r - px(14))))
        glow = ImageChops.multiply(band.filter(ImageFilter.GaussianBlur(px(7))), shape)
        layers.append(fill_layer(glow, "#ffffff", .16 if p["dark"] else .55))
        edge = sub(shape, m_rr(W, H, inset(box, max(1, px(1.5))), r - 1))
        ramp = _ramp(W, H, 255, 60, "d")
        layers.append(fill_layer(ImageChops.multiply(edge, ramp), "#ffffff", .75 if not p["dark"] else .55))
    elif style == "skeuo":
        shape = m_rr(W, H, box, r)
        layers.append(shadow(shape, 0, px(6), px(9), "#000000", .55 if p["dark"] else .32))
        layers.append(fill_layer(shape, p["border"]))
        face_box = inset(box, max(1, px(1.2)))
        face = m_rr(W, H, face_box, r - 1)
        layers.append(fill_layer(face, p["card"]))
        b = px(3)
        light = sub(face, ImageChops.offset(face, b, b))
        dark = sub(face, ImageChops.offset(face, -b, -b))
        layers.append(fill_layer(light, "#ffffff", .16 if p["dark"] else .95))
        layers.append(fill_layer(dark, "#000000", .40 if p["dark"] else .20))
    else:   # saas
        shape = m_rr(W, H, box, r)
        ink = "#000000" if p["dark"] else "#1e293b"
        layers.append(shadow(shape, 0, px(8), px(16), ink, .55 if p["dark"] else .14))
        layers.append(shadow(shape, 0, px(1), px(3), ink, .35 if p["dark"] else .07))
        layers.append(fill_layer(shape, p["card"]))
        layers.append(fill_layer(sub(shape, m_rr(W, H, inset(box, 1), r - 1)), p["border"]))
    return _compose((W, H), layers)


def card_image(look, w, h):
    return _cached(("card", look.key, w, h), lambda: _card(look, w, h))


def _multi_gradient(w, h, colors):
    ramp = _ramp(w, h, 0, 255, "d")
    rgb = [hex_rgb(c) for c in colors]
    n = len(rgb) - 1
    channels = []
    for ch in range(3):
        lut = []
        for t in range(256):
            pos = t / 255 * n
            i = min(int(pos), n - 1)
            f = pos - i
            lut.append(round(rgb[i][ch] * (1 - f) + rgb[i + 1][ch] * f))
        channels.append(ramp.point(lut))
    return Image.merge("RGB", channels)


def _glass_backdrop(look, W, H):
    p = look.pal
    sw, sh = max(8, W // 5), max(8, H // 5)
    base = _multi_gradient(sw, sh, p["grad"]).convert("RGBA")
    blobs = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
    spots = ((.12, .18, .42), (.88, .30, .36), (.35, .92, .45), (.80, .85, .30))
    for (fx, fy, fr), color in zip(spots, p["blobs"] + [p["blobs"][0]]):
        d = ImageDraw.Draw(blobs)
        r = fr * min(sw, sh)
        d.ellipse([fx * sw - r, fy * sh - r, fx * sw + r, fy * sh + r], fill=hex_rgb(color) + (255,))
    blobs = blobs.filter(ImageFilter.GaussianBlur(min(sw, sh) / 5))
    blobs.putalpha(blobs.getchannel("A").point(lambda v: v * (.50 if p["dark"] else .55) // 1))
    base.alpha_composite(blobs)
    return base.convert("RGB").resize((W, H), Image.BICUBIC)


def _hud_backdrop(look, W, H):
    p = look.pal
    img = Image.new("RGB", (W, H), hex_rgb(p["bg"]))
    d = ImageDraw.Draw(img)
    step = look.px(28)
    line = mix(p["bg"], p["accent"], .08 if p["dark"] else .12)
    for x in range(0, W, step):
        d.line([(x, 0), (x, H)], fill=hex_rgb(line))
    for y in range(0, H, step):
        d.line([(0, y), (W, y)], fill=hex_rgb(line))
    return img


def backdrop_image(look, W, H):
    """Window background behind the cards, or None when a flat colour is enough."""
    if look.style == "glass":
        return _cached(("bg", look.key, W // 4, H // 4), lambda: _glass_backdrop(look, W, H)).resize((W, H))
    if look.style == "hud":
        return _cached(("bg", look.key, W, H), lambda: _hud_backdrop(look, W, H))
    return None


# --------------------------------------------------------------------------- buttons
def _button_layers(look, W, H, kind, state, c):
    p, px, style = look.pal, look.px, look.style
    mg = look.btn_margin_for(kind)
    box = (mg, mg, W - mg, H - mg)
    accent = kind in ("accent", "tab_on") and not (style == "soft" and kind == "tab_on")
    pressed, disabled = state == "pressed", state == "disabled"
    layers = []
    if style == "soft":
        r = px(14 if kind in ("plain", "accent") else 11)
        shape = m_rr(W, H, box, r)
        big = kind in ("plain", "accent")
        d, b = px(4 if big else 3), px(3.5 if big else 3)
        face = c["face"]
        inverted = (pressed or kind == "tab_on") and not disabled
        if accent and kind == "accent":
            fill = grad_layer(shape, c["hi"], c["face"], "d")
        else:
            fill = fill_layer(shape, face)
        if inverted and kind != "accent":
            layers += [fill_layer(shape, face), inner_shadow(shape, d, d, b, p["shadow"], .9),
                       inner_shadow(shape, -d, -d, b, p["light"], .95)]
        elif pressed and kind == "accent":
            layers += [fill, inner_shadow(shape, d, d, b, "#000000", .35), inner_shadow(shape, -d, -d, b, p["light"], .35)]
        else:
            if not disabled:
                layers += [shadow(shape, d, d, b, p["shadow"], .85), shadow(shape, -d, -d, b, p["light"], 1.0)]
            layers.append(fill)
    elif style == "glass":
        r = px(13)
        shape = m_rr(W, H, box, r)
        if accent:
            if not disabled:
                layers.append(shadow(shape, 0, px(4), px(3.5), c["face"], .45))
            layers.append(grad_layer(shape, c["hi"], c["face"], "d"))
            layers.append(gloss(shape, W, H, box, .34))
        else:
            layers.append(fill_layer(shape, c["face"]))
            layers.append(gloss(shape, W, H, box, .20 if not p["dark"] else .10))
        edge = sub(shape, m_rr(W, H, inset(box, max(1, px(1.2))), r - 1))
        layers.append(fill_layer(ImageChops.multiply(edge, _ramp(W, H, 255, 70, "d")), "#ffffff", .55 if not disabled else .2))
    elif style == "skeuo":
        r = px(9)
        shape = m_rr(W, H, box, r)
        rim = darken(c["face"], .45) if accent else p["border"]
        face_box = inset(box, max(1, px(1.2)))
        face = m_rr(W, H, face_box, r - 1)
        top, bottom = (c["hi"], c["face"]) if accent else (lighten(c["face"], .55), darken(c["face"], .10))
        if accent:
            top, bottom = lighten(c["hi"], .15), darken(c["face"], .08)
        if pressed:
            top, bottom = bottom, darken(top, .05)
        if not pressed and not disabled:
            layers.append(shadow(shape, 0, px(2), px(3), "#000000", .40 if p["dark"] else .30))
        layers.append(fill_layer(shape, rim))
        layers.append(grad_layer(face, top, bottom, "v"))
        if pressed:
            layers.append(inner_shadow(face, 0, px(3), px(3), "#000000", .38))
        else:
            hl = sub(face, ImageChops.offset(face, 0, max(1, px(1.2))))
            layers.append(fill_layer(hl, "#ffffff", .85 if not p["dark"] or accent else .22))
            layers.append(gloss(face, W, H, face_box, .38 if accent else .16, share=.5))
    elif style == "hud":
        shape = m_chamfer(W, H, box, px(8))
        glow = p["accent"] if kind != "danger" else p["danger"]
        if accent:
            fill = fill_layer(shape, c["face"])
            if not disabled:
                layers.append(shadow(shape, 0, 0, px(4), c["face"], .65))
            layers.append(fill)
        else:
            t = {"normal": .08, "hover": .20, "pressed": .32, "disabled": .04}[state]
            if kind == "tab_on":
                t = .30
            tint = glow if kind != "danger" or state in ("hover", "pressed") else p["accent"]
            face_color = mix(p["card"] if kind == "plain" else p["header"], tint, t)
            if state == "hover" and not disabled:
                layers.append(shadow(shape, 0, 0, px(4), tint, .55))
            layers.append(fill_layer(shape, face_color))
            edge = sub(shape, m_chamfer(W, H, inset(box, max(1, px(1.2))), px(7)))
            layers.append(fill_layer(edge, tint, .30 if disabled else (1.0 if state != "normal" else .65)))
    else:   # saas
        r = px(10 if kind in ("plain", "accent") else 9)
        shape = m_rr(W, H, box, r)
        if accent:
            if not disabled and not pressed:
                layers.append(shadow(shape, 0, px(3), px(3), c["face"], .40))
            layers.append(grad_layer(shape, c["hi"], c["face"], "v"))
        else:
            layers.append(fill_layer(shape, c["face"]))
            if kind == "plain":
                layers.append(fill_layer(sub(shape, m_rr(W, H, inset(box, 1), r - 1)), p["border"], .9))
    return layers


def button_image(look, W, H, kind, state, focus, bgc):
    key = ("btn", look.key, W, H, kind, state, focus, bgc)

    def make():
        p = look.pal
        c = kind_colors(p, kind, state, bgc)
        layers = _button_layers(look, W, H, kind, state, c)
        if focus:
            mg = look.btn_margin_for(kind)
            box = inset((mg, mg, W - mg, H - mg), -look.px(2))
            outer = m_shape(look, W, H, box, look.px(12))
            inner = m_shape(look, W, H, inset(box, max(1, look.px(1.6))), look.px(10))
            layers.append(fill_layer(sub(outer, inner), p["accent"], .95))
        return _over(bgc, layers, (W, H))
    return _cached(key, make)


# --------------------------------------------------------------------------- switches
def _switch_layers(look, W, H, on, state):
    p, px, style = look.pal, look.px, look.style
    mg = look.switch_margin
    box = (mg, mg, W - mg, H - mg)
    th = box[3] - box[1]
    knob_r = th / 2 - px(3.5)
    kx = box[2] - th / 2 if on else box[0] + th / 2
    ky = (box[1] + box[3]) / 2
    kbox = (kx - knob_r, ky - knob_r, kx + knob_r, ky + knob_r)
    layers = []
    track_off = mix(p["track"], p["muted"], .35)
    if style == "soft":
        track = m_rr(W, H, box, th / 2)
        d, b = px(3), px(4)
        layers.append(fill_layer(track, p["bg"]))
        if on:
            layers.append(fill_layer(track, p["accent"], .35))
        layers += [inner_shadow(track, d, d, b, p["shadow"], .95), inner_shadow(track, -d, -d, b, p["light"], .95)]
        knob = m_ellipse(W, H, kbox)
        layers += [shadow(knob, px(2), px(2), px(3), p["shadow"], .9), shadow(knob, -px(1), -px(1), px(2), p["light"], 1.0),
                   fill_layer(knob, p["bg"])]
        if on:
            layers.append(fill_layer(m_ellipse(W, H, (kx - px(4), ky - px(4), kx + px(4), ky + px(4))), p["accent"]))
    elif style == "glass":
        track = m_rr(W, H, box, th / 2)
        if on:
            layers += [shadow(track, 0, px(2), px(3), p["accent"], .5), grad_layer(track, p["accent_hi"], p["accent"], "h")]
        else:
            layers.append(fill_layer(track, "#ffffff", .35 if not p["dark"] else .16))
        edge = sub(track, m_rr(W, H, inset(box, max(1, px(1.2))), th / 2 - 1))
        layers.append(fill_layer(edge, "#ffffff", .6 if not p["dark"] else .4))
        knob = m_ellipse(W, H, kbox)
        layers += [shadow(knob, 0, px(2), px(3), "#1b1040", .35), fill_layer(knob, "#ffffff"),
                   gloss(knob, W, H, kbox, .35)]
    elif style == "skeuo":
        track = m_rr(W, H, box, th / 2)
        rim = m_rr(W, H, inset(box, max(1, px(1.2))), th / 2 - 1)
        layers.append(fill_layer(track, p["border"]))
        layers.append(grad_layer(rim, darken(p["track"], .45), darken(p["track"], .12), "v"))
        if on:
            glow = ImageChops.multiply(rim.filter(ImageFilter.GaussianBlur(px(2))), rim)
            layers.append(fill_layer(glow, p["lcd_text"], .55))
            layers.append(fill_layer(m_ellipse(W, H, (box[0] + th * .5, ky - px(2), box[0] + th * .5 + px(4), ky + px(2))),
                                     p["lcd_text"], .9))
        layers.append(inner_shadow(rim, 0, px(2), px(2), "#000000", .6))
        knob = m_ellipse(W, H, kbox)
        layers += [shadow(knob, 0, px(2), px(2), "#000000", .5),
                   fill_layer(knob, "#6b7480" if p["dark"] else "#7d8793"),
                   grad_layer(m_ellipse(W, H, inset(kbox, max(1, px(1.2)))), "#ffffff" if not p["dark"] else "#c9d1da",
                              "#8a94a1" if not p["dark"] else "#4a525c", "v"),
                   gloss(knob, W, H, kbox, .35, .5)]
    elif style == "hud":
        track = m_chamfer(W, H, box, px(5))
        glow = p["accent"]
        if on:
            layers.append(shadow(track, 0, 0, px(4), glow, .5))
        layers.append(fill_layer(track, mix(p["card"], glow, .30 if on else .05)))
        edge = sub(track, m_chamfer(W, H, inset(box, max(1, px(1.2))), px(4)))
        layers.append(fill_layer(edge, glow, 1.0 if on else .45))
        kn = px(3.5)
        kb = (kx - knob_r + kn / 2, ky - knob_r + kn / 2, kx + knob_r - kn / 2, ky + knob_r - kn / 2)
        layers.append(fill_layer(m_chamfer(W, H, kb, px(3)), glow if on else mix(p["muted"], p["card"], .2)))
    else:   # saas
        track = m_rr(W, H, box, th / 2)
        if on:
            layers.append(grad_layer(track, p["accent_hi"], p["accent"], "h"))
        else:
            layers.append(fill_layer(track, track_off))
        knob = m_ellipse(W, H, kbox)
        layers += [shadow(knob, 0, px(1.5), px(2), "#000000", .35), fill_layer(knob, "#ffffff" if not p["dark"] else "#f8fafc")]
    return layers


def switch_image(look, W, H, on, state, focus, bgc):
    key = ("switch", look.key, W, H, on, state, focus, bgc)

    def make():
        layers = _switch_layers(look, W, H, on, state)
        if focus:
            mg = look.switch_margin
            box = inset((mg, mg, W - mg, H - mg), -look.px(2))
            r = (box[3] - box[1]) / 2 if look.style != "hud" else look.px(6)
            outer, inner = m_shape(look, W, H, box, r), m_shape(look, W, H, inset(box, max(1, look.px(1.6))), r - 1)
            layers.append(fill_layer(sub(outer, inner), look.pal["accent"], .95))
        out = _over(bgc, layers, (W, H))
        if state == "disabled":
            out = Image.blend(out, Image.new("RGB", (W, H), hex_rgb(bgc)), .55)
        return out
    return _cached(key, make)


# --------------------------------------------------------------------------- input field
def field_image(look, W, H, focus, bgc):
    key = ("field", look.key, W, H, focus, bgc)

    def make():
        p, px, style = look.pal, look.px, look.style
        mg = look.field_margin
        box = (mg, mg, W - mg, H - mg)
        r = px(10)
        layers = []
        if style == "hud":
            shape = m_chamfer(W, H, box, px(6))
            if focus:
                layers.append(shadow(shape, 0, 0, px(3), p["accent"], .6))
            layers.append(fill_layer(shape, p["field"]))
            edge = sub(shape, m_chamfer(W, H, inset(box, max(1, px(1.2))), px(5)))
            layers.append(fill_layer(edge, p["accent"], 1.0 if focus else .45))
        elif style == "soft":
            shape = m_rr(W, H, box, px(12))
            d, b = px(3), px(4)
            layers += [fill_layer(shape, p["field"]), inner_shadow(shape, d, d, b, p["shadow"], .95),
                       inner_shadow(shape, -d, -d, b, p["light"], .95)]
            if focus:
                layers.append(fill_layer(sub(shape, m_rr(W, H, inset(box, px(1.4)), px(11))), p["accent"], .85))
        elif style == "skeuo":
            shape = m_rr(W, H, box, px(7))
            layers += [fill_layer(shape, p["border"]), fill_layer(m_rr(W, H, inset(box, max(1, px(1.2))), px(6)), p["field"])]
            layers.append(inner_shadow(m_rr(W, H, inset(box, max(1, px(1.2))), px(6)), 0, px(2), px(2), "#000000", .35))
            if focus:
                shape2 = m_rr(W, H, box, px(7))
                layers.append(shadow(sub(shape2, m_rr(W, H, inset(box, px(2)), px(5))), 0, 0, px(3), p["accent"], .9))
        else:
            shape = m_rr(W, H, box, r)
            layers.append(fill_layer(shape, p["field"]))
            border = p["accent"] if focus else (p["border"] if style == "saas" else "#ffffff")
            alpha = 1.0 if focus or style == "saas" else (.55 if not p["dark"] else .35)
            width = px(1.8 if focus else 1.2)
            layers.append(fill_layer(sub(shape, m_rr(W, H, inset(box, max(1, width)), r - 1)), border, alpha))
        return _over(bgc, layers, (W, H))
    return _cached(key, make)


# --------------------------------------------------------------------------- dial and progress bar
def _dial(look, D, f, color_key):
    p, px, style = look.pal, look.px, look.style
    c = D / 2
    accent = p[color_key]
    hi = p["accent_hi"] if color_key == "accent" else lighten(p["warn"], .3)
    start, end = -90, -90 + 360 * f
    has_arc = f > 0.002
    layers = []
    if style == "soft":
        t = px(14)
        groove = t + px(12)
        R = c - px(34) - groove / 2
        ring = m_arc(D, D, c, c, R, groove, 0, 360)
        layers += [fill_layer(ring, p["bg"]), inner_shadow(ring, px(4), px(4), px(5), p["shadow"], .95),
                   inner_shadow(ring, -px(4), -px(4), px(5), p["light"], .95)]
        if has_arc:
            arc = m_arc(D, D, c, c, R, t, start, end)
            layers.append(grad_layer(arc, hi, accent, "d"))
        r_in = R - groove / 2 - px(14)
        disc = m_ellipse(D, D, (c - r_in, c - r_in, c + r_in, c + r_in))
        layers = [shadow(disc, px(7), px(7), px(9), p["shadow"], .85), shadow(disc, -px(7), -px(7), px(9), p["light"], 1.0),
                  fill_layer(disc, p["bg"])] + layers
    elif style == "glass":
        t = px(15)
        R = c - px(24) - t / 2
        ring = m_arc(D, D, c, c, R, t, 0, 360)
        layers.append(fill_layer(ring, "#ffffff", .42 if not p["dark"] else .14))
        layers.append(fill_layer(sub(ring, m_arc(D, D, c, c, R, max(1, t - px(2.4)), 0, 360)), "#ffffff", .5 if not p["dark"] else .30))
        if has_arc:
            arc = m_arc(D, D, c, c, R, t - px(3), start, end)
            layers.append(shadow(arc, 0, 0, px(9), hi, .55))
            layers.append(grad_layer(arc, hi, accent, "d"))
        r_in = R - t / 2 - px(10)
        disc = m_ellipse(D, D, (c - r_in, c - r_in, c + r_in, c + r_in))
        layers.append(fill_layer(disc, "#ffffff", .30 if not p["dark"] else .09))
        layers.append(fill_layer(sub(disc, m_ellipse(D, D, (c - r_in + px(1.2), c - r_in + px(1.2), c + r_in - px(1.2), c + r_in - px(1.2)))),
                                 "#ffffff", .55 if not p["dark"] else .3))
    elif style == "skeuo":
        ro = c - px(8)
        outer = m_ellipse(D, D, (c - ro, c - ro, c + ro, c + ro))
        light, dark_c = ("#f7f9fb", "#8a939f") if not p["dark"] else ("#6a727d", "#14171b")
        layers.append(shadow(outer, 0, px(4), px(6), "#000000", .40))
        layers.append(grad_layer(outer, light, dark_c, "d"))
        ri = ro - px(9)
        ring2 = m_ellipse(D, D, (c - ri, c - ri, c + ri, c + ri))
        layers.append(grad_layer(ring2, dark_c, light, "d"))
        rl = ri - px(7)
        well = m_ellipse(D, D, (c - rl, c - rl, c + rl, c + rl))
        layers.append(fill_layer(well, p["lcd_bg"]))
        layers.append(inner_shadow(well, 0, px(6), px(7), "#000000", .85))
        t = px(10)
        R = rl - px(16)
        layers.append(fill_layer(m_arc(D, D, c, c, R, t, 0, 360), p["lcd_dim"]))
        if has_arc:
            arc = m_arc(D, D, c, c, R, t, start, end, caps=False)
            glow_color = p["lcd_text"] if color_key == "accent" else p["warn"]
            layers.append(shadow(arc, 0, 0, px(7), glow_color, .75))
            layers.append(fill_layer(arc, glow_color))
        layers.append(fill_layer(m_ellipse(D, D, (c - rl, c - rl, c + rl, c + rl)).filter(ImageFilter.GaussianBlur(px(10))).point(lambda v: 0),
                                 "#000000", 0))
        hl = m_ellipse(D, D, (c - rl * .8, c - rl * .96, c + rl * .8, c - rl * .35))
        layers.append(fill_layer(hl, "#ffffff", .05))
    elif style == "hud":
        accent_c = accent
        lit_ticks, dim_ticks = [], []
        for i in range(60):
            angle = math.radians(-90 + i * 6)
            long_tick = i % 5 == 0
            r1, r2 = c - px(8), c - px(8) - (px(14) if long_tick else px(8))
            lit = has_arc and i < round(f * 60)
            x1, y1, x2, y2 = c + r1 * math.cos(angle), c + r1 * math.sin(angle), c + r2 * math.cos(angle), c + r2 * math.sin(angle)
            (lit_ticks if lit else dim_ticks).append(((x1, y1, x2, y2), px(2.4 if long_tick else 1.8)))
        for ticks, alpha in ((dim_ticks, .22), (lit_ticks, 1.0)):    # one mask per brightness: a mask per tick is slow
            def draw(d, s, ticks=ticks):
                for line, width in ticks:
                    d.line([v * s for v in line], fill=255, width=round(width * s))
            if ticks:
                layers.append(fill_layer(_mask(D, D, draw), accent_c, alpha))
        R = c - px(52)
        layers.append(fill_layer(m_arc(D, D, c, c, R, px(2), 0, 360, False), accent_c, .22))
        if has_arc:
            arc = m_arc(D, D, c, c, R, px(5), start, end, caps=False)
            layers.append(shadow(arc, 0, 0, px(6), accent_c, .75))
            layers.append(fill_layer(arc, accent_c))
            a = math.radians(end)
            x, y = c + R * math.cos(a), c + R * math.sin(a)
            dot = m_ellipse(D, D, (x - px(5), y - px(5), x + px(5), y + px(5)))
            layers.append(shadow(dot, 0, 0, px(4), hi, .9))
            layers.append(fill_layer(dot, hi))
        inner = c - px(66)
        layers.append(fill_layer(m_arc(D, D, c, c, inner, max(1, px(1)), 0, 360, False), accent_c, .12))
    else:   # saas
        t = px(14)
        R = c - px(22) - t / 2
        layers.append(fill_layer(m_arc(D, D, c, c, R, t, 0, 360), p["track"]))
        if has_arc:
            arc = m_arc(D, D, c, c, R, t, start, end)
            layers.append(shadow(arc, 0, px(2), px(8), accent, .38))
            layers.append(grad_layer(arc, hi, accent, "d"))
    return _compose((D, D), layers)


def dial_image(look, D, f, color_key, bgc):
    """Not cached: a running timer never shows the same frame twice, and Dial keeps the current one."""
    return _over(bgc, [_dial(look, D, round(f * 3600) / 3600, color_key)], (D, D))


def progress_image(look, W, H, f, bgc):
    q = round(f * 300)
    key = ("progress", look.key, W, H, q, bgc)

    def make():
        p, px, style = look.pal, look.px, look.style
        f2 = q / 300
        mg = px(8)
        box = (mg, mg, W - mg, H - mg)
        th = box[3] - box[1]
        fw = max(th, (box[2] - box[0]) * f2) if f2 > 0 else 0
        fbox = (box[0], box[1], box[0] + fw, box[3])
        layers = []
        if style == "hud":
            n = max(10, round((box[2] - box[0]) / px(12)))
            gap = px(3)
            seg = ((box[2] - box[0]) - gap * (n - 1)) / n
            lit = round(f2 * n)
            for i in range(n):
                x = box[0] + i * (seg + gap)
                bar = m_chamfer(W, H, (x, box[1], x + seg, box[3]), px(2))
                if i < lit:
                    layers += [shadow(bar, 0, 0, px(4), p["accent"], .6), fill_layer(bar, p["accent"])]
                else:
                    layers.append(fill_layer(bar, p["accent"], .16))
        elif style == "soft":
            track = m_rr(W, H, box, th / 2)
            layers += [fill_layer(track, p["bg"]), inner_shadow(track, px(2), px(2), px(3), p["shadow"], .95),
                       inner_shadow(track, -px(2), -px(2), px(3), p["light"], .95)]
            if fw:
                bar = m_rr(W, H, inset(fbox, px(3)), (th - px(6)) / 2)
                layers.append(grad_layer(bar, p["accent_hi"], p["accent"], "h"))
        elif style == "skeuo":
            track = m_rr(W, H, box, th / 2)
            layers += [fill_layer(track, p["border"]), fill_layer(m_rr(W, H, inset(box, max(1, px(1.2))), th / 2 - 1), p["lcd_bg"]),
                       inner_shadow(m_rr(W, H, inset(box, max(1, px(1.2))), th / 2 - 1), 0, px(2), px(2), "#000000", .8)]
            if fw:
                bar = m_rr(W, H, inset(fbox, px(3)), (th - px(6)) / 2)
                layers += [shadow(bar, 0, 0, px(4), p["lcd_text"], .6), fill_layer(bar, p["lcd_text"]), gloss(bar, W, H, inset(fbox, px(3)), .3)]
        elif style == "glass":
            track = m_rr(W, H, box, th / 2)
            layers.append(fill_layer(track, "#ffffff", .38 if not p["dark"] else .14))
            layers.append(fill_layer(sub(track, m_rr(W, H, inset(box, max(1, px(1.2))), th / 2 - 1)), "#ffffff", .55 if not p["dark"] else .3))
            if fw:
                bar = m_rr(W, H, fbox, th / 2)
                layers += [shadow(bar, 0, 0, px(3.5), p["accent_hi"], .55), grad_layer(bar, p["accent_hi"], p["accent"], "h"), gloss(bar, W, H, fbox, .3)]
        else:
            track = m_rr(W, H, box, th / 2)
            layers.append(fill_layer(track, p["track"]))
            if fw:
                bar = m_rr(W, H, fbox, th / 2)
                layers.append(grad_layer(bar, p["accent_hi"], p["accent"], "h"))
        return _over(bgc, layers, (W, H))
    return _cached(key, make)


# --------------------------------------------------------------------------- flat fallback (no Pillow)
def _rrect_points(x1, y1, x2, y2, r):
    r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
    return [x1 + r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y2 - r, x2, y2, x2 - r, y2, x1 + r, y2, x1, y2, x1, y2 - r,
            x1, y1 + r, x1, y1]


def _flat_rr(canvas, box, r, **kw):
    return canvas.create_polygon(_rrect_points(*box, r), smooth=True, **kw)


# --------------------------------------------------------------------------- widgets
class StyledButton(tk.Canvas):
    """Button drawn in the current style. Works like tk.Button for text, state and command."""

    def __init__(self, parent, look, text="", command=None, kind="plain", size=11, bold=None, padx=18, pady=9,
                 bgc=None, state="normal", min_width=0):
        self.look, self.kind, self.command = look, kind, command
        self.bgc = bgc or parent.cget("bg")
        self._text = text
        self._disabled = state == "disabled"
        self._hover = self._pressed = self._focus = False
        if bold is None:
            bold = kind in ("accent", "tab", "tab_on", "header", "danger")
        self.font = look.font(size, bold, mono=look.style == "hud" and kind == "accent")
        self._metrics = tkfont.Font(font=self.font)
        self._padx, self._pady = look.px(padx), look.px(pady)
        self._min_width = min_width
        mg = 0 if kind == "link" else look.btn_margin_for(kind)
        self._mg = mg
        super().__init__(parent, bg=self.bgc, highlightthickness=0, bd=0, takefocus=1 if not self._disabled else 0,
                         cursor="arrow" if self._disabled else "hand2")
        self._fit()
        self._image = None
        self._img_item = self.create_image(0, 0, anchor="nw")
        self._text_item = self.create_text(0, 0, text=text, font=self.font, anchor="center")
        self._cw, self._ch = int(self.cget("width")), int(self.cget("height"))
        self.bind("<Configure>", self._on_configure)
        self.bind("<Enter>", lambda e: self._set(hover=True))
        self.bind("<Leave>", lambda e: self._set(hover=False, pressed=False))
        self.bind("<ButtonPress-1>", lambda e: self._set(pressed=True))
        self.bind("<ButtonRelease-1>", self._release)
        self.bind("<FocusIn>", lambda e: self._set(focus=True))
        self.bind("<FocusOut>", lambda e: self._set(focus=False))
        self.bind("<space>", lambda e: self.invoke())
        self.bind("<Control-space>", lambda e: None)   # the window's shortcut; keeps <space> from firing too
        self.bind("<Return>", lambda e: self.invoke())
        self._redraw()

    # -- tk.Button-like API
    def _fit(self):
        width = max(self._min_width, self._metrics.measure(self._text) + 2 * self._padx) + 2 * self._mg
        height = self._metrics.metrics("linespace") + 2 * self._pady + 2 * self._mg
        super().configure(width=width, height=height)

    def configure(self, cnf=None, **kw):
        refit = False
        if "text" in kw:
            self._text = kw.pop("text")
            refit = True
        if "state" in kw:
            self._disabled = kw.pop("state") == "disabled"
            super().configure(cursor="arrow" if self._disabled else "hand2", takefocus=0 if self._disabled else 1)
        if "command" in kw:
            self.command = kw.pop("command")
        if cnf or kw:
            super().configure(cnf, **kw)
        if refit:
            self._fit()
        self._redraw()

    config = configure

    def state(self, spec=None):
        if spec is None:
            return ("disabled",) if self._disabled else ()
        for item in spec:
            self.configure(state="disabled" if item == "disabled" else "normal")

    def invoke(self):
        if not self._disabled and self.command:
            self.command()

    # -- interaction
    def _set(self, **changes):
        if self._disabled and "focus" not in changes:
            return
        for name, value in changes.items():
            setattr(self, "_" + name, value)
        self._redraw()

    def _release(self, event):
        was_pressed = self._pressed
        self._set(pressed=False)
        if was_pressed and 0 <= event.x < self._cw and 0 <= event.y < self._ch:
            self.invoke()

    def _on_configure(self, event):
        if (event.width, event.height) != (self._cw, self._ch):
            self._cw, self._ch = event.width, event.height
            self._redraw()

    def _state_name(self):
        if self._disabled:
            return "disabled"
        return "pressed" if self._pressed else "hover" if self._hover else "normal"

    def _redraw(self):
        w, h = max(self._cw, 4), max(self._ch, 4)
        state = self._state_name()
        colors = kind_colors(self.look.pal, self.kind, state, self.bgc)
        if self.kind == "link":
            colors["text"] = self.look.pal["accent"] if not self._disabled else self.look.pal["muted"]
            self.itemconfigure(self._text_item, font=self.font if not self._hover else self.font + ("underline",))
        if HAVE_PIL and self.kind != "link":
            self._image = _photo(button_image(self.look, w, h, self.kind, state, self._focus and not self._pressed, self.bgc), self)
            self.itemconfigure(self._img_item, image=self._image)
        elif self.kind != "link":
            self._flat(w, h, colors)
        nudge = 1 if self._pressed and self.look.style in ("skeuo", "soft") else 0
        self.coords(self._text_item, w / 2, h / 2 + nudge)
        self.itemconfigure(self._text_item, text=self._text, fill=colors["text"])

    def _flat(self, w, h, colors):
        self.delete("flat")
        mg = self._mg
        self.tag_lower(_flat_rr(self, (mg, mg, w - mg, h - mg), self.look.px(10), fill=colors["face"],
                                outline=self.look.pal["accent"] if self._focus else "", tags="flat"))


class Switch(tk.Canvas):
    """On/off switch with a text label, bound to a tk.BooleanVar."""

    def __init__(self, parent, look, text, variable, command=None, size=10, bgc=None, state="normal"):
        self.look, self.variable, self.command = look, variable, command
        self.bgc = bgc or parent.cget("bg")
        self._text, self._disabled, self._focus = text, state == "disabled", False
        self.font = look.font(size)
        self._mg = look.switch_margin
        self._tw, self._th = look.px(44), look.px(24)
        sw, sh = self._tw + 2 * self._mg, self._th + 2 * self._mg
        metrics = tkfont.Font(font=self.font)
        self._sw, self._sh = sw, sh
        self._gap = look.px(8)
        width = sw + self._gap + metrics.measure(text) + look.px(4)
        super().__init__(parent, width=width, height=max(sh, metrics.metrics("linespace") + 4), bg=self.bgc,
                         highlightthickness=0, bd=0, takefocus=0 if self._disabled else 1,
                         cursor="arrow" if self._disabled else "hand2")
        self._image = None
        self._img_item = self.create_image(0, int(self.cget("height")) / 2, anchor="w")
        self._text_item = self.create_text(sw + self._gap, int(self.cget("height")) / 2, text=text, font=self.font, anchor="w")
        self._trace = variable.trace_add("write", lambda *a: self._redraw())
        self.bind("<ButtonRelease-1>", lambda e: self.toggle())
        self.bind("<space>", lambda e: self.toggle())
        self.bind("<Control-space>", lambda e: None)   # the window's shortcut; keeps <space> from firing too
        self.bind("<FocusIn>", lambda e: self._set_focus(True))
        self.bind("<FocusOut>", lambda e: self._set_focus(False))
        self._redraw()

    def _set_focus(self, value):
        self._focus = value
        self._redraw()

    def toggle(self):
        if self._disabled:
            return
        self.variable.set(not self.variable.get())
        if self.command:
            self.command()

    def destroy(self):
        try:
            self.variable.trace_remove("write", self._trace)
        except (tk.TclError, ValueError):
            pass
        super().destroy()

    def _redraw(self):
        on = bool(self.variable.get())
        p = self.look.pal
        state = "disabled" if self._disabled else "normal"
        if HAVE_PIL:
            self._image = _photo(switch_image(self.look, self._sw, self._sh, on, state, self._focus, self.bgc), self)
            self.itemconfigure(self._img_item, image=self._image)
        else:
            self.delete("flat")
            mg, th = self._mg, self._th
            self.tag_lower(_flat_rr(self, (mg, mg, mg + self._tw, mg + th), th / 2, fill=p["accent"] if on else p["track"], tags="flat"))
            x = mg + self._tw - th / 2 if on else mg + th / 2
            self.create_oval(x - th / 2 + 3, mg + 3, x + th / 2 - 3, mg + th - 3, fill="#ffffff", outline="", tags="flat")
        self.itemconfigure(self._text_item, fill=p["muted"] if self._disabled else p["text"])


class Dial(tk.Canvas):
    """The round countdown: a ring that empties, with the time and phase written inside."""

    def __init__(self, parent, look, size=300, bgc=None):
        self.look = look
        self.bgc = bgc or parent.cget("bg")
        self.D = look.px(size)
        super().__init__(parent, width=self.D, height=self.D, bg=self.bgc, highlightthickness=0, bd=0)
        self._image = None
        self._last = None
        self._img_item = self.create_image(0, 0, anchor="nw")
        big = look.style in ("hud", "skeuo")
        c = self.D / 2
        self._timer = self.create_text(c, c - look.px(8), text="", fill=look.dial_text(), font=look.font(42 if not big else 38, True, mono=big))
        self._phase = self.create_text(c, c + look.px(38), text="", fill=look.dial_sub(), font=look.font(11, True, mono=look.style == "hud"))

    def update_dial(self, fraction, color_key, time_text, phase_text):
        self.itemconfigure(self._timer, text=time_text)
        self.itemconfigure(self._phase, text=phase_text)
        key = (round(fraction * 3600), color_key)
        if key == self._last:
            return
        self._last = key
        if HAVE_PIL:
            self._image = _photo(dial_image(self.look, self.D, fraction, color_key, self.bgc), self)
            self.itemconfigure(self._img_item, image=self._image)
        else:
            self.delete("flat")
            p, t = self.look.pal, self.look.px(14)
            box = (t, t, self.D - t, self.D - t)
            self.create_oval(*box, outline=p["track"], width=t, tags="flat")
            if fraction > 0.002:
                self.create_arc(*box, start=90, extent=-359.9 * fraction, style="arc", outline=p[color_key], width=t, tags="flat")
            self.tag_lower("flat")


class ProgressBar(tk.Canvas):
    def __init__(self, parent, look, length=340, height=18, bgc=None):
        self.look = look
        self.bgc = bgc or parent.cget("bg")
        self._cw, self._ch = look.px(length), look.px(height) + 2 * look.px(8)
        super().__init__(parent, width=self._cw, height=self._ch, bg=self.bgc, highlightthickness=0, bd=0)
        self._image = None
        self._value = 100
        self._img_item = self.create_image(0, 0, anchor="nw")
        self.bind("<Configure>", self._on_configure)
        self._redraw()

    def _on_configure(self, event):
        if (event.width, event.height) != (self._cw, self._ch) and event.width > 4:
            self._cw, self._ch = event.width, event.height
            self._redraw()

    def set(self, value):
        value = max(0, min(100, value))
        if round(value * 3) != round(self._value * 3):
            self._value = value
            self._redraw()

    def _redraw(self):
        if HAVE_PIL:
            self._image = _photo(progress_image(self.look, self._cw, self._ch, self._value / 100, self.bgc), self)
            self.itemconfigure(self._img_item, image=self._image)
        else:
            self.delete("flat")
            p, m = self.look.pal, self.look.px(4)
            self.create_rectangle(m, m, self._cw - m, self._ch - m, fill=p["track"], outline="", tags="flat")
            self.create_rectangle(m, m, m + (self._cw - 2 * m) * self._value / 100, self._ch - m, fill=p["accent"], outline="", tags="flat")


class Field(tk.Canvas):
    """A frame around an Entry or Combobox in the current style. The inner widget is `.widget`."""

    def __init__(self, parent, look, make_widget, bgc=None, padx=10, pady=2):
        self.look = look
        self.bgc = bgc or parent.cget("bg")
        super().__init__(parent, bg=self.bgc, highlightthickness=0, bd=0)
        self.widget = make_widget(self)
        self._focus = False
        self._mg = look.field_margin
        self._padx, self._pady = look.px(padx), look.px(pady)
        self.update_idletasks()
        w = self.widget.winfo_reqwidth() + 2 * (self._padx + self._mg)
        h = self.widget.winfo_reqheight() + 2 * (self._pady + self._mg)
        super().configure(width=w, height=h)
        self._cw, self._ch = w, h
        self._image = None
        self._img_item = self.create_image(0, 0, anchor="nw")
        self._win = self.create_window(w / 2, h / 2, window=self.widget)
        self.bind("<Configure>", self._on_configure)
        self.widget.bind("<FocusIn>", lambda e: self._set_focus(True), add="+")
        self.widget.bind("<FocusOut>", lambda e: self._set_focus(False), add="+")
        self._redraw()

    def _set_focus(self, value):
        self._focus = value
        self._redraw()

    def _on_configure(self, event):
        if (event.width, event.height) != (self._cw, self._ch):
            self._cw, self._ch = event.width, event.height
            self.coords(self._win, self._cw / 2, self._ch / 2)
            self.itemconfigure(self._win, width=max(10, self._cw - 2 * (self._padx + self._mg)))
            self._redraw()

    def _redraw(self):
        if HAVE_PIL:
            self._image = _photo(field_image(self.look, self._cw, self._ch, self._focus, self.bgc), self)
            self.itemconfigure(self._img_item, image=self._image)
        else:
            self.delete("flat")
            p = self.look.pal
            self.tag_lower(_flat_rr(self, (2, 2, self._cw - 2, self._ch - 2), self.look.px(8), fill=p["field"],
                                    outline=p["accent"] if self._focus else p["border"], tags="flat"))


class Stage(tk.Canvas):
    """The page behind the cards. Each card is an image with a frame on top that holds its widgets."""

    def __init__(self, parent, look, columns=2, margin=None):
        super().__init__(parent, bg=look.pal["bg"], highlightthickness=0, bd=0)
        self.look = look
        self.margin = look.px(20) if margin is None else margin
        self.gap = look.px(14)
        self.pad = look.card_pad
        self.frames, self._cards, self._wins = [], [], []
        self._backdrop = self.create_image(0, 0, anchor="nw")
        self._backdrop_img = None
        for _ in range(columns):
            card = self.create_image(0, 0, anchor="nw")
            frame = tk.Frame(self, bg=look.pal["card"])
            win = self.create_window(0, 0, anchor="nw", window=frame)
            self.frames.append(frame)
            self._cards.append(card)
            self._wins.append(win)
            frame.bind("<Configure>", self._request_size)
        self._card_imgs = [None] * columns
        self._after = None
        self._size = (0, 0)
        self.bind("<Configure>", self._schedule)

    def column(self, index):
        return self.frames[index]

    def _request_size(self, event=None):
        self.update_idletasks()
        n = len(self.frames)
        cw = max(f.winfo_reqwidth() for f in self.frames) + 2 * self.pad
        ch = max(f.winfo_reqheight() for f in self.frames) + 2 * self.pad
        want = (n * cw + (n - 1) * self.gap + 2 * self.margin, ch + 2 * self.margin)
        if (int(self.cget("width")), int(self.cget("height"))) != want:
            self.configure(width=want[0], height=want[1])

    def _schedule(self, event=None):
        if self._after:
            self.after_cancel(self._after)
        self._after = self.after(30, self.layout)

    def fit(self):
        """Ask for the size the cards need. Call once the widgets inside are built."""
        self._request_size()

    def destroy(self):
        if self._after:
            try:
                self.after_cancel(self._after)
            except tk.TclError:
                pass
            self._after = None
        super().destroy()

    def layout(self):
        self._after = None
        W, H = self.winfo_width(), self.winfo_height()
        if W < 20 or H < 20:
            return
        look, n = self.look, len(self.frames)
        cw = (W - 2 * self.margin - (n - 1) * self.gap) // n
        ch = H - 2 * self.margin
        if (W, H) != self._size and HAVE_PIL:
            back = backdrop_image(look, W, H)
            if back is not None:
                self._backdrop_img = _photo(back, self)
                self.itemconfigure(self._backdrop, image=self._backdrop_img)
        self._size = (W, H)
        m = look.card_margin if HAVE_PIL else 0
        for i in range(n):
            x, y = self.margin + i * (cw + self.gap), self.margin
            if HAVE_PIL:
                self._card_imgs[i] = _photo(card_image(look, cw, ch), self)
                self.itemconfigure(self._cards[i], image=self._card_imgs[i])
                self.coords(self._cards[i], x - m, y - m)
            else:
                self.delete("flat%d" % i)
                item = _flat_rr(self, (x, y, x + cw, y + ch), look.card_radius, fill=look.pal["card"],
                                outline=look.pal["border"], tags="flat%d" % i)
                self.tag_lower(item)
            self.coords(self._wins[i], x + self.pad, y + self.pad)
            self.itemconfigure(self._wins[i], width=cw - 2 * self.pad, height=ch - 2 * self.pad)


def accent_strip(parent, look, height=3):
    """A thin gradient line under the header (none for the Soft UI style)."""
    if look.style == "soft":
        return None
    canvas = tk.Canvas(parent, height=look.px(height), bg=look.pal["header"], highlightthickness=0, bd=0)
    state = {"image": None}

    def draw(event):
        w, h = event.width, event.height
        if w < 4:
            return
        p = look.pal
        if HAVE_PIL:
            if look.style == "hud":
                img = Image.new("RGB", (w, h), hex_rgb(p["header"]))
                ImageDraw.Draw(img).rectangle([0, 0, w, h], fill=hex_rgb(p["accent"]))
                img = Image.blend(img, Image.new("RGB", (w, h), hex_rgb(p["header"])), .1)
            elif look.style == "skeuo":
                img = _gradient(w, h, darken(p["header"], .5), lighten(p["header"], .15), "v").convert("RGB")
            else:
                img = _gradient(w, h, p["accent_hi"], p["accent"] if look.style != "glass" else "#c084fc", "h").convert("RGB")
            state["image"] = _photo(img, canvas)
            canvas.delete("all")
            canvas.create_image(0, 0, anchor="nw", image=state["image"])
        else:
            canvas.delete("all")
            canvas.create_rectangle(0, 0, w, h, fill=p["accent"], outline="")
    canvas.bind("<Configure>", draw)
    return canvas


def render_preview(style, mode, w, h):
    """A small picture of one style, for the style picker. Needs Pillow and a Tk root."""
    look = Look(style, mode, h * 0.0025)   # shrink the whole look so a 300px dial fits the tile
    p = look.pal
    m = look.card_margin
    base = backdrop_image(look, w, h)
    full = Image.new("RGBA", (w + 2 * m, h + 2 * m), hex_rgb(p["bg"]) + (255,))
    if base is not None:
        full.paste(base.convert("RGBA"), (m, m))
    ox, oy = look.px(16), look.px(14)
    cw, ch = w - 2 * ox, h - 2 * oy
    full.alpha_composite(card_image(look, cw, ch), (ox, oy))
    # a mini dial, a button and a switch on the card
    D = look.px(300)
    full.paste(dial_image(look, D, .68, "accent", p["card"]), (m + ox + look.px(8), m + oy + (ch - D) // 2))
    bw, bh = int(cw * .36), int(ch * .34)
    full.paste(button_image(look, bw, bh, "accent", "normal", False, p["card"]), (m + ox + cw - bw - look.px(6), m + oy + int(ch * .14)))
    sw, sh = look.px(44) + 2 * look.switch_margin, look.px(24) + 2 * look.switch_margin
    full.paste(switch_image(look, sw, sh, True, "normal", False, p["card"]), (m + ox + cw - sw - look.px(14), m + oy + int(ch * .58)))
    return full.crop((m, m, m + w, m + h)).convert("RGB")


def preview_photo(style, mode, w, h, master):
    return _photo(_cached(("preview", style, mode, w, h), lambda: render_preview(style, mode, w, h)), master)
