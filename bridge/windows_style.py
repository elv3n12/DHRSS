"""Preferences for the Windows desktop app. Keep ttk's bindings and focus order."""
from math import hypot
import tkinter as tk
from tkinter import ttk

INK, MUTED, BLUE = "#20232a", "#565d69", "#075fcf"
WHITE, LINE, DIM = "#ffffff", "#c5ccd7", "#e8ebf0"


def _mix(a, b, coverage):
    """Blend a one-pixel edge into the surrounding surface."""
    if coverage <= 0:
        return a
    if coverage >= 1:
        return b
    pairs = ((int(a[i:i+2], 16), int(b[i:i+2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * coverage):02x}" for x, y in pairs)


def _tile(root, size, background, fill, border, radius, *, knob=None, chevron=False):
    """Small antialiased Tk images. Stretch only the center of button and field tiles."""
    width, height = size
    image = tk.PhotoImage(master=root, width=width, height=height)

    def pixel(x, y):
        dx = max(0, abs(x - width / 2) - width / 2 + radius)
        dy = max(0, abs(y - height / 2) - height / 2 + radius)
        depth = radius + 0.5 - hypot(dx, dy)
        color = _mix(background, border, depth)
        color = _mix(color, fill, depth - 1)
        if knob is not None:
            center = width - radius if knob else radius
            distance = hypot(x - center, y - radius)
            color = _mix(color, WHITE, radius * 0.78 + 0.5 - distance)
        if chevron:
            half = width / 5
            x = abs(x - width / 2)
            y = y - height / 2
            distance = abs(x + y - half / 2) / 1.414
            color = _mix(color, MUTED, min(half + 0.5 - x, height / 16 + 0.5 - distance))
        return color

    rows = ["{" + " ".join(pixel(x + 0.5, y + 0.5) for x in range(width)) + "}"
            for y in range(height)]
    image.put(" ".join(rows))
    return image


def apply(window):
    """Called for the Windows preferences after the controls have been created."""
    root = window.root
    style = ttk.Style(root)
    if style.theme_use() != "clam" or hasattr(window, "_style_images"):
        return
    window._style_images = []  # Tk stores image names only. Keep the instances alive.
    scale = root.winfo_fpixels("1i") / 96
    bg = root.cget("background")

    def px(value):
        return max(1, round(value * scale))

    def element(name, default, states, **options):
        window._style_images.extend([default, *(s[-1] for s in states)])
        style.element_create(name, "image", default, *states, **options)

    def surface(name, base, *states):
        radius = px(7)
        side = 2 * radius + 1

        def draw(colors):
            return _tile(root, (side, side), bg, *colors, radius)

        element(name, draw(base), [(state, draw(colors)) for state, colors in states],
                border=radius, padding=(0, 0, px(5), 0) if name.endswith(".field") else 0,
                sticky="nswe")

    body = ("Segoe UI", 10)
    strong = ("Segoe UI Semibold", 10)
    style.configure(".", font=body, background=bg, foreground=INK)
    style.configure("TSeparator", background=LINE)
    # Reuse clam's text, selection, padding and focus elements.
    surface("Dhrss.field", (WHITE, LINE), ("disabled", (DIM, DIM)), ("focus", (WHITE, BLUE)))
    for kind in ("Entry", "Combobox"):
        children = [(kind + ".padding", {"sticky": "nswe", "children": [
            (kind + ".textarea", {"sticky": "nswe"})]})]
        if kind == "Combobox":
            def arrow(color):
                return _tile(root, (px(22), px(14)), color, color, color, 0, chevron=True)

            element("Dhrss.downarrow", arrow(WHITE), [("disabled", arrow(DIM))])
            children.insert(0, ("Dhrss.downarrow", {"side": "right", "sticky": ""}))
        style.layout("T" + kind, [("Dhrss.field", {"sticky": "nswe", "children": children})])
        style.configure("T" + kind, padding=(px(11), px(8)), foreground=INK)
        style.map("T" + kind, foreground=[("disabled", MUTED)])
    for control in window.controls:
        if isinstance(control, ttk.Entry):
            control.configure(font=body)

    surface("Dhrss.secondary", (WHITE, LINE), ("disabled", (DIM, DIM)),
            ("pressed", ("#d5e7ff", BLUE)), ("focus", (WHITE, BLUE)), ("active", ("#eef5ff", BLUE)))
    surface("Dhrss.primary", (BLUE, BLUE), ("disabled", ("#637793", "#637793")),
            ("pressed", ("#003e94", "#003e94")), ("active", ("#004fae", "#004fae")))
    for name, tile in (("TButton", "Dhrss.secondary"), ("Play.TButton", "Dhrss.primary")):
        content = style.layout("TButton")[0][1]["children"]
        style.layout(name, [(tile, {"sticky": "nswe", "children": content})])
    style.configure("TButton", foreground=BLUE, padding=(px(11), px(7)), font=strong)
    style.map("TButton", foreground=[("disabled", MUTED)])
    style.configure("Play.TButton", foreground=WHITE, font=("Segoe UI Semibold", 11),
                    padding=(px(12), px(9)), focuscolor=WHITE)
    style.map("Play.TButton", foreground=[("disabled", WHITE)])
    style.layout("More.TButton", style.layout("TButton")[0][1]["children"])
    style.configure("More.TButton", font=strong, foreground=BLUE, padding=(0, px(4)))
    style.map("More.TButton", foreground=[("disabled", MUTED), ("active", "#003e94")],
              background=[("active", bg), ("pressed", bg)])

    def switch(color, on):
        radius = px(10)
        return _tile(root, (px(36), 2 * radius), bg, color, color, radius, knob=on)

    element("Dhrss.indicator", switch("#738196", False), [
        ("disabled", "selected", switch("#87a9dc", True)), ("disabled", switch("#aab1bd", False)),
        ("active", "selected", switch("#004fae", True)), ("selected", switch(BLUE, True)),
        ("active", switch("#515f72", False))])
    layout = style.layout("TCheckbutton")
    children = layout[0][1]["children"]
    children[0] = ("Dhrss.indicator", children[0][1])
    element("Dhrss.gap", tk.PhotoImage(master=root, width=px(8), height=1), [])
    children.insert(1, ("Dhrss.gap", {"side": "left", "sticky": ""}))
    style.layout("TCheckbutton", layout)
    style.configure("TCheckbutton", font=body, padding=(0, px(4)), focuscolor=BLUE)
    style.map("TCheckbutton", background=[("active", bg)], foreground=[("disabled", MUTED)])
    for button in (window.autoplay_btn, window.covers_btn):
        button.configure(cursor="hand2")

    box = window.picker.master
    box.columnconfigure(0, minsize=px(316))
    for group in (box, window.autoplay_btn.master, window.extra):
        for label in group.winfo_children():
            if isinstance(label, tk.Label):
                font = strong if label.cget("foreground") in (INK, "#18191c") else body
                label.configure(font=font)
                if label.cget("textvariable"):
                    label.configure(wraplength=px(418))
