"""Rounded surfaces, indicators and themed scrollbars for the Tk interface."""

from functools import lru_cache
import math
import tkinter as tk

from tb_ui_icons import encode_rgba_png


def paint_edge(base, color, distance):
    if distance >= 0.5:
        return base
    if distance <= -0.5:
        return color
    coverage = 0.5 - distance
    return tuple(round(a + (b - a) * coverage) for a, b in zip(base, color))


@lru_cache(maxsize=128)
def render_round_rect(width, height, radius, fill, outline, border_width, background=None):
    radius = min(radius, width / 2, height / 2)
    core_x, core_y = width / 2 - radius, height / 2 - radius
    edge = outline if border_width else fill
    corner_width = min(width // 2, math.ceil(radius + border_width + 1))
    rows = bytearray()
    for y in range(height):
        dy = abs(y + 0.5 - height / 2) - core_y
        corner = []
        for x in range(corner_width):
            dx = width / 2 - x - 0.5 - core_x
            distance = math.hypot(max(0, dx), max(0, dy)) + min(0, max(dx, dy)) - radius
            color = paint_edge(edge, fill, distance + border_width)
            if background is None:
                alpha = round(255 * min(1, max(0, 0.5 - distance)))
            else:
                color = paint_edge(background, color, distance)
                alpha = 255
            corner.append(bytes((*color, alpha)))
        center = bytes((*paint_edge(edge, fill, dy - radius + border_width), 255))
        rows.extend(b"\0" + b"".join(corner) + center * (width - 2 * corner_width) + b"".join(reversed(corner)))
    return encode_rgba_png(width, height, rows)


def _rgb(widget, color):
    return tuple(channel // 257 for channel in widget.winfo_rgb(color))


def _pill(widget, width, height, color, background=None):
    data = render_round_rect(width, height, min(width, height) / 2, color, None, 0, background)
    return tk.PhotoImage(master=widget, data=data, format="PNG")


class RoundedPanel(tk.Frame):
    def __init__(self, parent, fill, outline="", *, radius=14, **options):
        super().__init__(parent, bg=parent.cget("bg"), **options)
        self.radius = radius
        self.fill = fill
        self.outline = outline
        self.backdrop = tk.Canvas(self, bg=self.cget("bg"), bd=0, highlightthickness=0)
        self.backdrop.place(relwidth=1, relheight=1)
        self._fills = [self.backdrop.create_rectangle(0, 0, 0, 0, outline="") for _ in range(2)]
        self._edges = [self.backdrop.create_line(0, 0, 0, 0) for _ in range(4)]
        self._corners = [self.backdrop.create_image(0, 0, anchor="nw") for _ in range(4)]
        self.body = tk.Frame(self, bg=fill)
        inset = math.ceil(radius * (1 - math.sqrt(0.5))) + 1
        self.body.pack(fill="both", expand=True, padx=inset, pady=inset)
        self.backdrop.bind("<Configure>", self._redraw)

    def set_colors(self, fill, outline):
        if (self.fill, self.outline) == (fill, outline):
            return
        self.fill, self.outline = fill, outline
        self.body.configure(bg=fill)
        self._redraw()

    def _redraw(self, _event=None):
        width, height = self.backdrop.winfo_width(), self.backdrop.winfo_height()
        if min(width, height) <= 1:
            return
        radius = min(self.radius, width // 2, height // 2)
        right, bottom = width - radius, height - radius
        for item, bounds in zip(self._fills, ((radius, 0, right, height), (0, radius, width, bottom))):
            self.backdrop.coords(item, *bounds)
            self.backdrop.itemconfigure(item, fill=self.fill)
        for item, bounds in zip(self._edges, (
            (radius, 0, right, 0), (radius, height - 1, right, height - 1),
            (0, radius, 0, bottom), (width - 1, radius, width - 1, bottom),
        )):
            self.backdrop.coords(item, *bounds)
            self.backdrop.itemconfigure(item, fill=self.outline, state="normal" if self.outline else "hidden")
        self._corner_images = self._load_corners(radius)
        for item, point, photo in zip(self._corners, ((0, 0), (right, 0), (0, bottom), (right, bottom)),
                                      self._corner_images):
            self.backdrop.coords(item, *point)
            self.backdrop.itemconfigure(item, image=photo)

    def _load_corners(self, radius):
        cache = self._root().__dict__.setdefault("_panel_corners", {})
        key = (radius, self.fill, self.outline)
        if key not in cache:
            fill = _rgb(self, self.fill)
            outline = _rgb(self, self.outline) if self.outline else None
            size = 2 * radius
            data = render_round_rect(size, size, radius, fill, outline, int(outline is not None))
            source = tk.PhotoImage(master=self, data=data, format="PNG")
            corners = []
            for x, y in ((0, 0), (radius, 0), (0, radius), (radius, radius)):
                tile = tk.PhotoImage(master=self, width=radius, height=radius)
                self.tk.call(str(tile), "copy", str(source), "-from", x, y, x + radius, y + radius)
                corners.append(tile)
            if len(cache) >= 96:
                del cache[next(iter(cache))]
            cache[key] = tuple(corners)
        return cache[key]


class RoundedProgress(tk.Canvas):
    def __init__(self, parent, track, fill, *, length=180, thickness=12):
        scale = max(1, parent.winfo_fpixels("1i") / 96)
        self._thickness = round(thickness * scale)
        super().__init__(parent, bg=parent.cget("bg"), width=length, height=self._thickness,
                         bd=0, highlightthickness=0, takefocus=False)
        self._track_color = _rgb(self, track)
        self._fill_color = _rgb(self, fill)
        self._track_item = self.create_image(0, 0, anchor="nw")
        self._fill_item = self.create_image(0, 0, anchor="nw")
        self._bar_width = 0
        self._fill_width = None
        self._value = 0.0
        self.bind("<Configure>", self._resize)

    @property
    def value(self):
        return self._value

    @value.setter
    def value(self, percent):
        self._value = max(0.0, min(100.0, float(percent)))
        self._draw_fill()

    def _resize(self, event):
        if event.width == self._bar_width or event.width < 1:
            return
        self._bar_width = event.width
        self._track_photo = _pill(self, self._bar_width, self._thickness, self._track_color)
        self.itemconfigure(self._track_item, image=self._track_photo)
        self._draw_fill()

    def _draw_fill(self):
        width = round(self._bar_width * self._value / 100)
        if width == self._fill_width:
            return
        self._fill_width = width
        self._fill_photo = _pill(self, width, self._thickness, self._fill_color) if width else None
        self.itemconfigure(self._fill_item, image=self._fill_photo or "")


def configure_scrollbars(root, style, theme, palette):
    images = root.__dict__.setdefault("_scrollbar_assets", {})
    width = 2 * round(6 * max(1, root.winfo_fpixels("1i") / 96))
    radius = width // 2
    # ttk stretches only the pixels between the fixed caps.
    length = width + 2
    for orient, sticky, size, border in (
        ("Vertical", "ns", (width, length), (0, radius, 0, radius)),
        ("Horizontal", "ew", (length, width), (radius, 0, radius, 0)),
    ):
        prefix = f"TB{theme}{width}.{orient}.Scrollbar"
        trough, thumb = f"{prefix}.trough", f"{prefix}.thumb"
        if prefix not in images:
            track_image = _pill(root, *size, _rgb(root, palette["PANEL_2"]), _rgb(root, palette["PANEL"]))
            thumb_image = _pill(root, *size, _rgb(root, palette["ACCENT_2"]))
            active_image = _pill(root, *size, _rgb(root, palette["ACCENT"]))
            style.element_create(trough, "image", track_image, border=border, sticky="nsew")
            style.element_create(thumb, "image", thumb_image, ("active", active_image),
                                 border=border, sticky="nsew")
            images[prefix] = (track_image, thumb_image, active_image)
        style.layout(f"{orient}.TScrollbar", [
            (trough, {"sticky": sticky, "children": [(thumb, {"sticky": "nsew"})]}),
        ])
