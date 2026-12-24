"""The Smart Break hourglass, drawn with Pillow (Python 3.9+).

One drawing function makes the app icon (tools/make_icon.py) and the live frames shown in the tray and on
the taskbar: the sand in the top bulb is the time left, the sand in the bottom bulb is the time gone.
Teal sand is work, amber sand is a break.
"""
import ctypes
import math
import sys

try:
    from PIL import Image, ImageChops, ImageDraw
    HAVE_PIL = True
    LANCZOS = getattr(Image, "Resampling", Image).LANCZOS
except Exception:   # Pillow missing or broken: the app keeps its static icon
    HAVE_PIL = False

DESIGN = 1024                     # all shapes are drawn on a 1024 x 1024 design grid
NAVY_TOP, NAVY_BOTTOM = "#24496f", "#14304d"
GLASS, FRAME = "#ffffff", "#e8f1f8"
WORK, BREAK = "#0f9d8a", "#ffb84c"
DIM = (120, 135, 150)             # paused icons fade towards this grey
_CACHE = {}


def _rgb(color):
    color = color.lstrip("#")
    return tuple(int(color[i:i + 2], 16) for i in (0, 2, 4))


def _background(size):
    mask = Image.linear_gradient("L").resize((size, size))
    return Image.composite(Image.new("RGBA", (size, size), _rgb(NAVY_BOTTOM) + (255,)),
                           Image.new("RGBA", (size, size), _rgb(NAVY_TOP) + (255,)), mask)


def _draw(size, fill, mound, grain, flow, on_break):
    ss = 4 if size <= 64 else 2
    W = size * ss
    k = W / DESIGN
    cx = W / 2
    top_y, bottom_y, bar_h, max_w, neck = 215 * k, 809 * k, 64 * k, 190 * k, 30 * k
    mid = (top_y + bottom_y) / 2

    def half_width(y, inset=0):
        u = abs((y - mid) / (mid - top_y))
        f = math.sin(math.pi / 2 * u / .6) ** .7 if u < .6 else 1 - .14 * ((u - .6) / .4) ** 1.6   # full, round bulbs
        return neck + (max_w - neck) * f - inset

    ys = [top_y + (bottom_y - top_y) * i / 120 for i in range(121)]

    def glass_outline(inset=0):
        return [(cx - half_width(y, inset), y) for y in ys] + [(cx + half_width(y, inset), y) for y in reversed(ys)]

    # rounded-square background
    img = _background(W)
    corner = Image.new("L", (W, W), 0)
    ImageDraw.Draw(corner).rounded_rectangle((40 * k, 40 * k, W - 40 * k, W - 40 * k), radius=220 * k, fill=255)
    img.putalpha(corner)

    layer = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.polygon(glass_outline(), fill=_rgb(GLASS) + (255,))

    # sand, clipped to the inside of the glass
    wall = max(1, round(22 * k * .9))
    inside = Image.new("L", (W, W), 0)
    ImageDraw.Draw(inside).polygon(glass_outline(wall), fill=255)
    sand = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    s = ImageDraw.Draw(sand)
    top_color = _rgb(BREAK if on_break else WORK) + (255,)
    low_color = _rgb(BREAK) + (255,)
    apex = bottom_y - (22 + 128 * min(1, mound * 1.05)) * k
    if fill > 0.02:
        y_top = top_y + (mid - top_y) * (1 - fill)
        s.rectangle((0, y_top, W, mid + 14 * k), fill=top_color)
    if mound > 0.02:
        s.polygon([(cx - 400 * k, bottom_y), (cx + 400 * k, bottom_y), (cx + 22 * k, apex + 4 * k),
                   (cx - 22 * k, apex + 4 * k)], fill=low_color)
    if flow and fill > 0.02:
        s.rectangle((cx - 7 * k, mid - 10 * k, cx + 7 * k, apex + 6 * k), fill=low_color)
        if grain is not None:
            y = mid + (apex - mid) * grain
            s.ellipse((cx - 11 * k, y - 11 * k, cx + 11 * k, y + 11 * k), fill=low_color)
    sand.putalpha(ImageChops.multiply(sand.getchannel("A"), inside))
    layer.alpha_composite(sand)

    d.polygon(glass_outline(), outline=_rgb(FRAME) + (255,), width=max(1, round(22 * k)))
    for y0 in (top_y - bar_h / 2, bottom_y - bar_h / 2):
        d.rounded_rectangle((cx - (max_w + 40 * k), y0, cx + (max_w + 40 * k), y0 + bar_h), radius=26 * k,
                            fill=_rgb(FRAME) + (255,))
    img.alpha_composite(layer)
    return img.resize((size, size), LANCZOS)


def render(size, fill=0.6, mound=None, grain=None, paused=False, on_break=False, flow=False):
    """The icon at `size` pixels.

    fill   share of the sand still in the top bulb, 0 to 1 (the time left)
    mound  share in the bottom bulb; defaults to what is missing from the top
    grain  0 to 1: where a falling grain is drawn along the stream (None for no grain)
    paused fade the whole icon and stop the stream
    flow   draw the thin stream of sand (only while time is running)
    """
    fill = max(0.0, min(1.0, fill))
    mound = 1 - fill if mound is None else max(0.0, min(1.0, mound))
    key = (size, round(fill * 96), round(mound * 96), None if grain is None else round(grain * 100),
           paused, on_break, flow and not paused)
    image = _CACHE.get(key)
    if image is None:
        if len(_CACHE) > 600:
            _CACHE.clear()
        image = _draw(size, fill, mound, grain, flow and not paused, on_break)
        if paused:
            r, g, b, a = image.split()
            faded = Image.blend(Image.merge("RGB", (r, g, b)), Image.new("RGB", image.size, DIM), .45)
            image = Image.merge("RGBA", (*faded.split(), a))
        _CACHE[key] = image
    return image.copy()


def hourglass_state(state, phase, remaining, total):
    """What the hourglass should show: (fill, on_break, paused, running).

    The top bulb holds the time left. During a break the same sand is amber and runs down again.
    """
    if state == "idle" or total <= 0:
        return 1.0, False, False, False
    fill = max(0.0, min(1.0, remaining / total))
    if state == "paused":
        return fill, phase == "break", True, False
    return fill, state == "break", False, True


def tk_photo(image, master):
    from PIL import ImageTk
    return ImageTk.PhotoImage(image, master=master)


# ---- Windows: give a window and its taskbar button a new icon -------------------------------------------
# Tk's iconphoto only changes the little title-bar icon. The Windows 11 taskbar also reads the window
# class icon, so both have to be replaced. Private library handles keep our argument types to ourselves.
if sys.platform == "win32":
    class _IconInfo(ctypes.Structure):
        _fields_ = [("fIcon", ctypes.c_int), ("xHotspot", ctypes.c_uint), ("yHotspot", ctypes.c_uint),
                    ("hbmMask", ctypes.c_void_p), ("hbmColor", ctypes.c_void_p)]

    _user32, _gdi32 = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    _gdi32.CreateBitmap.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]
    _gdi32.CreateBitmap.restype = ctypes.c_void_p
    _gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
    _user32.CreateIconIndirect.argtypes = [ctypes.c_void_p]
    _user32.CreateIconIndirect.restype = ctypes.c_void_p
    _user32.DestroyIcon.argtypes = [ctypes.c_void_p]
    _user32.GetParent.argtypes = [ctypes.c_void_p]
    _user32.GetParent.restype = ctypes.c_void_p
    _user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_void_p]
    _user32.SendMessageW.restype = ctypes.c_void_p

    def _class_long_setter(user32):
        """SetClassLongPtrW only exists in 64-bit Windows processes; 32-bit ones use SetClassLongW."""
        name = "SetClassLongPtrW" if hasattr(user32, "SetClassLongPtrW") else "SetClassLongW"
        return getattr(user32, name)

    _set_class_long = _class_long_setter(_user32)
    _set_class_long.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p]
    _set_class_long.restype = ctypes.c_void_p


def _hicon(image):
    width, height = image.size
    color = _gdi32.CreateBitmap(width, height, 1, 32, image.tobytes("raw", "BGRA"))
    mask = _gdi32.CreateBitmap(width, height, 1, 1, None)
    handle = _user32.CreateIconIndirect(ctypes.byref(_IconInfo(True, 0, 0, mask, color)))
    _gdi32.DeleteObject(color)
    _gdi32.DeleteObject(mask)
    return handle


def set_window_icons(window_id, big, small, previous=()):
    """Replace the icons of a Tk window (`winfo_id()`) and its taskbar button, Windows only.

    big and small are PIL images (about 32 and 16 px). Returns the new icon handles; pass them back as
    `previous` next time so the old ones are freed.
    """
    hwnd = _user32.GetParent(window_id) or window_id
    new_big, new_small = _hicon(big), _hicon(small)
    _user32.SendMessageW(hwnd, 0x80, 1, new_big)       # WM_SETICON, ICON_BIG
    _user32.SendMessageW(hwnd, 0x80, 0, new_small)     # WM_SETICON, ICON_SMALL
    _set_class_long(hwnd, -14, new_big)       # GCLP_HICON
    _set_class_long(hwnd, -34, new_small)     # GCLP_HICONSM
    for old in previous:
        if old:
            _user32.DestroyIcon(old)
    return new_big, new_small


def window_icon_handle(window_id, big=True):
    """The icon handle Windows currently has for a Tk window (for tests)."""
    hwnd = _user32.GetParent(window_id) or window_id
    return _user32.SendMessageW(hwnd, 0x7F, 1 if big else 0, None)    # WM_GETICON


def save_app_icons(ico_path, png_path):
    """The fixed icon used by the .exe, shortcuts and the installer: an hourglass about half run."""
    png = render(256, fill=.62)
    png.save(png_path)
    png.save(ico_path, format="ICO", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
